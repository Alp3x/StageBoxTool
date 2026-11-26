"""TODO"""
from __future__ import annotations

import html
from typing import TYPE_CHECKING

from PySide6.QtCore import QEvent, Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from stagebox.core.constants import NO_BOX
from stagebox.ui.models import OverviewModel
from stagebox.ui.nav import PAGE_BOXES
from stagebox.ui.pages.base import Page
from stagebox.ui.theme import T, box_color
from stagebox.ui.widgets import CardGrid, OverviewTable

if TYPE_CHECKING:
    from stagebox.core.state import State
    from stagebox.ui.main_window import MainWindow


class OverviewBox(QFrame):
    """Compact, read-only stage box label. Click to open the Stage Boxes page."""

    def __init__(self, win: "MainWindow", box: str) -> None:
        super().__init__()
        self.win, self.box = win, box
        self.setObjectName("Card")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 6)
        lay.setSpacing(0)
        self.head = QLabel()
        self.head.setTextFormat(Qt.TextFormat.RichText)
        self.head.setContentsMargins(10, 8, 10, 4)
        self.body = QLabel()
        self.body.setTextFormat(Qt.TextFormat.RichText)
        self.body.setContentsMargins(6, 4, 6, 0)
        self.body.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        lay.addWidget(self.head)
        lay.addWidget(self.body)

    def mousePressEvent(self, e) -> None:
        self.win.show_page(PAGE_BOXES)

    def refresh(self, st: State, used: dict) -> None:
        esc = html.escape
        name = st.boxes[self.box]["name"]
        head = (f'<span style="color:{box_color(self.box)}">●</span>&nbsp; <b>{esc(name)}</b>'
                + (f' <span style="color:{T["dim"]}">{self.box}</span>' if name != f"Box {self.box}" else ""))
        if self.head.text() != head:
            self.head.setText(head)
        rows = []
        for s in range(1, st.n_sockets + 1):
            out_sock = st.mode(self.box, s) == "OUT"
            o = used.get((self.box, s))
            if o:
                kind, i = o
                r = st.rows(kind)[i]
                tc = T["accent2"] if kind == "out" else T["text"]
                txt = f'<font color="{tc}">{esc(r["name"] or "(unnamed)")}</font>'
                if r["location"]:
                    txt += f' <font color="{T["dim"]}">· {esc(r["location"])}</font>'
            else:
                txt = f'<font color="{T["border"]}">–</font>'
            num = f'<font color="{T["accent2"] if out_sock else T["dim"]}">{s:02d}</font>'
            rows.append(f'<tr><td width="26">{num}</td><td>{txt}</td></tr>')
        body = '<table width="100%" cellspacing="0" cellpadding="3">' + "".join(rows) + "</table>"
        if self.body.text() != body:
            self.body.setText(body)


class OverviewPage(Page):
    def __init__(self, win: "MainWindow") -> None:
        super().__init__()
        self.win = win
        outer = QVBoxLayout(self)
        outer.setContentsMargins(22, 18, 22, 14)
        outer.setSpacing(10)
        top = QHBoxLayout()
        title = QLabel("Overview")
        title.setObjectName("PageTitle")
        self.show_lbl = QLabel("")
        self.show_lbl.setObjectName("Dim")
        self.chips = QLabel("")
        self.chips.setTextFormat(Qt.TextFormat.RichText)
        self.hide_empty = QCheckBox("Hide empty channels")
        self.hide_empty.setChecked(True)
        self.hide_empty.toggled.connect(lambda _c: self.apply_hide())
        top.addWidget(title)
        top.addSpacing(10)
        top.addWidget(self.show_lbl)
        top.addStretch(1)
        top.addWidget(self.chips)
        top.addSpacing(16)
        top.addWidget(self.hide_empty)
        outer.addLayout(top)

        self.in_model = OverviewModel(win.doc, "in")
        self.out_model = OverviewModel(win.doc, "out")
        self.in_table = OverviewTable(self.in_model)
        self.out_table = OverviewTable(self.out_model)
        self.in_table.doubleClicked.connect(lambda ix: win.goto("in", ix.row()))
        self.out_table.doubleClicked.connect(lambda ix: win.goto("out", ix.row()))
        self.cg = CardGrid(self, 250, 3)

        split = QSplitter(Qt.Orientation.Horizontal)
        split.setChildrenCollapsible(False)
        for caption, widget in (("INPUTS", self.in_table), ("STAGE BOX LABELS", self.cg.scroll),
                                ("OUTPUTS", self.out_table)):
            box = QWidget()
            bl = QVBoxLayout(box)
            bl.setContentsMargins(0, 0, 0, 0)
            bl.setSpacing(6)
            cap = QLabel(caption)
            cap.setObjectName("Caption")
            bl.addWidget(cap)
            bl.addWidget(widget, 1)
            split.addWidget(box)
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 4)
        split.setStretchFactor(2, 3)
        split.setSizes([430, 560, 430])
        outer.addWidget(split, 1)
        self._sig = None

    def eventFilter(self, obj, ev) -> bool:
        if obj is self.cg.scroll.viewport() and ev.type() == QEvent.Type.Resize:
            self.cg.on_resize(ev.size().width())
        return super().eventFilter(obj, ev)

    def apply_hide(self) -> None:
        st = self.win.doc.state
        hide = self.hide_empty.isChecked()
        for kind, table in (("in", self.in_table), ("out", self.out_table)):
            for i, r in enumerate(st.rows(kind)):
                empty = not (r["name"] or r["location"] or r["note"] or (r["box"] != NO_BOX and r["socket"] > 0))
                want_hidden = hide and empty
                if table.isRowHidden(i) != want_hidden:
                    table.setRowHidden(i, want_hidden)

    def refresh(self) -> None:
        st = self.win.doc.state
        sig = (tuple(st.box_ids), st.n_sockets, st.fixed_in)
        if sig != self._sig:
            self._sig = sig
            self.cg.set_cards([OverviewBox(self.win, b) for b in st.box_ids])
        used = st.used_map()
        for c in self.cg.cards:
            c.refresh(st, used)
        self.apply_hide()
        fi, fo = st.free_counts()
        pi, po = st.patched_count("in"), st.patched_count("out")
        n_issue = len(self.win.doc.issues)
        bad = any(i[0] == "error" for i in self.win.doc.issues)
        ic = T["dim"] if n_issue == 0 else (T["red"] if bad else T["yellow"])
        self.show_lbl.setText(st.show_name)
        d = T["dim"]
        problems = "No problems" if n_issue == 0 else f"<b>{n_issue}</b> problem" + ("s" if n_issue != 1 else "")
        self.chips.setText(
            f'<b>{pi}</b><span style="color:{d}">/{len(st.inputs)} inputs</span> &nbsp;&nbsp; '
            f'<b>{po}</b><span style="color:{d}">/{len(st.outputs)} outputs</span> &nbsp;&nbsp; '
            f'<b>{fi}</b><span style="color:{d}"> in · </span><b>{fo}</b><span style="color:{d}"> out free</span> &nbsp;&nbsp; '
            f'<span style="color:{ic}">{problems}</span>')
