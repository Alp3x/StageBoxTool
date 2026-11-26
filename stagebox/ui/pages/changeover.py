"""TODO"""
from __future__ import annotations

import html
from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTableView,
    QVBoxLayout,
)

from stagebox.core.changeover import analyse_changeover
from stagebox.core.gear import equipment_delta
from stagebox.ui.models import ChangeModel
from stagebox.ui.pages.base import Page
from stagebox.ui.theme import T

if TYPE_CHECKING:
    from stagebox.core.event import Act
    from stagebox.ui.main_window import MainWindow


class ChangeoverPage(Page):
    def __init__(self, win: "MainWindow") -> None:
        super().__init__()
        self.win = win
        outer = QVBoxLayout(self)
        outer.setContentsMargins(22, 18, 22, 12)
        outer.setSpacing(10)
        top = QHBoxLayout()
        title = QLabel("Changeover")
        title.setObjectName("PageTitle")
        top.addWidget(title)
        top.addSpacing(10)
        top.addStretch(1)
        top.addWidget(QLabel("From"))
        self.from_combo = QComboBox()
        self.from_combo.setMinimumWidth(190)
        top.addWidget(self.from_combo)
        top.addWidget(QLabel("to"))
        self.to_combo = QComboBox()
        self.to_combo.setMinimumWidth(190)
        top.addWidget(self.to_combo)
        self.from_combo.currentIndexChanged.connect(lambda _i: self._combo_changed())
        self.to_combo.currentIndexChanged.connect(lambda _i: self._combo_changed())
        self.align_btn = QPushButton("Auto-align next act")
        self.align_btn.setToolTip("Re-patch the second act so shared sources stay on the same sockets, cutting the changeover")
        self.align_btn.clicked.connect(self._align)
        top.addWidget(self.align_btn)
        outer.addLayout(top)

        self.summary = QLabel("")
        self.summary.setTextFormat(Qt.TextFormat.RichText)
        self.summary.setWordWrap(True)
        self.summary.setObjectName("Card")
        self.summary.setContentsMargins(14, 10, 14, 10)
        outer.addWidget(self.summary)

        bar = QHBoxLayout()
        self.filter = QComboBox()
        self.filter.addItems(["Only what changes", "Everything (incl. kept)"])
        self.filter.currentIndexChanged.connect(lambda _i: self._render())
        bar.addWidget(self.filter)
        bar.addStretch(1)
        self.hint = QLabel("“Change” = unplug one cable and plug another into the same socket.")
        self.hint.setObjectName("Dim")
        bar.addWidget(self.hint)
        outer.addLayout(bar)

        self.table = QTableView()
        self.table.setObjectName("ChangeTable")
        self.cmodel = ChangeModel()
        self.table.setModel(self.cmodel)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(30)
        h = self.table.horizontalHeader()
        h.setStretchLastSection(True)
        outer.addWidget(self.table, 1)
        self.cmodel.on_toggle = self._toggle
        self.gear = QLabel("")
        self.gear.setObjectName("Dim")
        self.gear.setWordWrap(True)
        self.gear.setTextFormat(Qt.TextFormat.RichText)
        outer.addWidget(self.gear)
        self._pair = None

    def set_pair(self, from_id: str, to_id: str) -> None:
        self._pair = (from_id, to_id)
        self.mark_stale()

    def _combo_changed(self) -> None:
        f, t = self.from_combo.currentData(), self.to_combo.currentData()
        if f and t and f != t:
            self._pair = (f, t)
            self._render()

    def refresh(self) -> None:
        doc = self.win.doc
        acts = doc.sorted_acts()
        # default pair: the current act and the act before it on the same stage/day
        if self._pair is None or not all(doc.act_by_id(x) for x in self._pair):
            cur = doc.act
            same = [a for a in acts if a.day == cur.day and a.stage == cur.stage]
            if cur in same and same.index(cur) > 0:
                self._pair = (same[same.index(cur) - 1].id, cur.id)
            elif len(acts) >= 2:
                self._pair = (acts[0].id, acts[1].id)
            else:
                self._pair = (acts[0].id, acts[0].id)
        for combo in (self.from_combo, self.to_combo):
            combo.blockSignals(True)
            combo.clear()
            for a in acts:
                combo.addItem(f"{a.name}  ·  {doc.day_label(a.day).split(' · ')[0]} {a.start}", a.id)
        self.from_combo.setCurrentIndex(next((i for i, a in enumerate(acts) if a.id == self._pair[0]), 0))
        self.to_combo.setCurrentIndex(next((i for i, a in enumerate(acts) if a.id == self._pair[1]), 0))
        for combo in (self.from_combo, self.to_combo):
            combo.blockSignals(False)
        self._render()

    def _render(self) -> None:
        doc = self.win.doc
        fa, ta = doc.act_by_id(self.from_combo.currentData()), doc.act_by_id(self.to_combo.currentData())
        if not fa or not ta or fa is ta:
            self.summary.setText("Pick two different acts to compare." if fa is ta else "")
            self.cmodel.set_rows([])
            self.align_btn.setEnabled(False)
            return
        res = analyse_changeover(fa.state, ta.state, doc.similarity(), 0.75, doc.ev["co_base"], doc.ev["co_per"])
        c = res["counts"]
        gap = ta.span()[0] - fa.span()[1] if fa.day == ta.day else None
        gaptxt = ""
        if gap is not None:
            colour = T["green"] if gap >= res["estimate"] else T["red"]
            gaptxt = (f' &nbsp;·&nbsp; scheduled gap <b style="color:{colour}">{gap} min</b>'
                      if gap >= 0 else f' &nbsp;·&nbsp; <b style="color:{T["red"]}">overlap {-gap} min</b>')
        self.summary.setText(
            f'<b style="font-size:13pt">{html.escape(fa.name)} → {html.escape(ta.name)}</b><br>'
            f'<span style="color:{T["green"]}">{c["keep"]} keep</span> &nbsp; '
            f'<span style="color:{T["red"]}">{c["change"]} change</span> &nbsp; '
            f'<span style="color:{T["accent"]}">{c["plug"]} plug in</span> &nbsp; '
            f'<span style="color:{T["accent2"]}">{c["unplug"]} unplug</span> &nbsp; '
            f'<span style="color:{T["yellow"]}">{c["switch"]} socket switch</span><br>'
            f'<b>{res["needed"]}</b> cables to move &nbsp;·&nbsp; estimated changeover <b>~{res["estimate"]} min</b>{gaptxt}')
        self.align_btn.setEnabled(not doc.locked and self._is_consecutive(fa, ta))
        show_all = self.filter.currentIndex() == 1
        rows = [r for r in res["rows"] if show_all or r["action"] != "keep" or r["switch"]]
        rows.sort(key=lambda r: (r["box"], r["socket"]))
        consecutive = self._is_consecutive(fa, ta)
        self.cmodel.on_toggle = self._toggle if consecutive else None
        done = set(ta.co_done.get(fa.id, [])) if consecutive else set()
        self.cmodel.set_rows(rows, done)
        self.table.setColumnHidden(0, not consecutive)
        self.table.resizeColumnsToContents()
        self.table.setColumnWidth(5, 260)
        moves = [r for r in res["rows"] if r["action"] != "keep" or r["switch"]]
        if consecutive and moves:
            n = sum(1 for r in moves if f"{r['box']}:{r['socket']}" in done)
            self.summary.setText(self.summary.text() + f" &nbsp;·&nbsp; <b>{n}/{len(moves)}</b> done")
        delta = equipment_delta(fa.state, ta.state)
        if delta:
            items = [f"{(cat if item == 'count' else item)} {b_ - a_:+d}" for cat, item, a_, b_ in delta]
            self.gear.setText("<b>Gear to swap</b> &nbsp; " + " &nbsp;·&nbsp; ".join(html.escape(x) for x in items))
        else:
            self.gear.setText("Same gear for both acts.")

    def _is_consecutive(self, fa: "Act", ta: "Act") -> bool:
        same = [a for a in self.win.doc.sorted_acts() if a.day == ta.day and a.stage == ta.stage]
        return fa in same and ta in same and same.index(ta) - same.index(fa) == 1

    def _toggle(self, key: str, done: bool) -> None:
        """Tick a changeover step (shared with phones). Saved with the show, not an undo step."""
        doc = self.win.doc
        fa, ta = doc.act_by_id(self.from_combo.currentData()), doc.act_by_id(self.to_combo.currentData())
        if not fa or not ta:
            return
        cur = set(ta.co_done.get(fa.id, []))
        (cur.add if done else cur.discard)(key)
        ta.co_done[fa.id] = sorted(cur)
        doc.mark_dirty()
        doc.notify()

    def _align(self) -> None:
        ta = self.win.doc.act_by_id(self.to_combo.currentData())
        if ta:
            self.win.align_act(ta.id, self.from_combo.currentData())
