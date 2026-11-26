"""TODO"""
from __future__ import annotations

import re
from typing import TYPE_CHECKING

from PySide6.QtCore import QItemSelection, QItemSelectionModel, QPoint, QTimer
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMenu,
    QPushButton,
    QVBoxLayout,
)

from stagebox.core.constants import (
    GEAR_HINTS,
    LOC_HINTS,
    NAME_HINTS_IN,
    NAME_HINTS_OUT,
    NO_BOX,
    OUTPUT_TYPES,
    PLOT_GROUPS,
    PRESETS,
)
from stagebox.core.state import tag_of
from stagebox.ui.delegates import ComboDelegate, TextDelegate
from stagebox.ui.models import ChannelModel
from stagebox.ui.pages.base import Page
from stagebox.ui.widgets import PatchTable

if TYPE_CHECKING:
    from stagebox.core.state import State
    from stagebox.ui.main_window import MainWindow


class TablePage(Page):
    def __init__(self, win: "MainWindow", kind: str) -> None:
        super().__init__()
        self.win, self.kind = win, kind
        self.model = ChannelModel(win.doc, kind)
        self.view = PatchTable()
        self.view.setModel(self.model)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 18, 22, 14)
        lay.setSpacing(10)

        top = QHBoxLayout()
        title = QLabel("Inputs" if kind == "in" else "Outputs")
        title.setObjectName("PageTitle")
        self.count = QLabel("")
        self.count.setObjectName("Dim")
        top.addWidget(title)
        top.addSpacing(8)
        top.addWidget(self.count)
        top.addStretch(1)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Filter…   (Ctrl+F)")
        self.search.setClearButtonEnabled(True)
        self.search.setFixedWidth(240)
        self.only_free = QCheckBox("Unpatched only")
        auto = QPushButton("Auto-patch…")
        auto.clicked.connect(self.auto_patch)
        names = QPushButton("Auto-name…")
        names.clicked.connect(self.auto_name)
        for w in (self.search, self.only_free, auto, names):
            top.addWidget(w)
        lay.addLayout(top)
        lay.addWidget(self.view, 1)

        self._filter_timer = QTimer(self)
        self._filter_timer.setSingleShot(True)
        self._filter_timer.setInterval(120)
        self._filter_timer.timeout.connect(self.apply_filter)
        self.search.textChanged.connect(lambda _t: self._filter_timer.start())
        self.only_free.toggled.connect(lambda _c: self.apply_filter())

        # column setup
        h = self.view.horizontalHeader()
        widths = {"ch": 64, "name": 240, "box": 90, "socket": 90, "dir": 60, "type": 130, "gear": 110, "location": 160,
                  "group": 110}
        for c, (key, _t) in enumerate(self.model.cols):
            if key in widths:
                h.setSectionResizeMode(c, QHeaderView.ResizeMode.Interactive)
                self.view.setColumnWidth(c, widths[key])
        h.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)

        for c, (key, _t) in enumerate(self.model.cols):
            if key in ("name", "location", "note", "gear", "group"):
                self.view.setItemDelegateForColumn(c, TextDelegate(self.view, self._suggest))
            elif key == "box":
                self.view.setItemDelegateForColumn(c, ComboDelegate(self.view, self._box_options))
            elif key == "socket":
                self.view.setItemDelegateForColumn(c, ComboDelegate(self.view, self._socket_options))
            elif key == "type":
                self.view.setItemDelegateForColumn(c, ComboDelegate(
                    self.view, lambda _i: [("—" if t == "---" else t, t) for t in OUTPUT_TYPES]))
        self.view.customContextMenuRequested.connect(self._context_menu)

    # ---- delegate data providers ----
    def _suggest(self, index) -> list:
        key = self.model.key(index.column())
        rows = self.model.rows()
        if key == "name":
            base = NAME_HINTS_IN if self.kind == "in" else NAME_HINTS_OUT
        elif key == "location":
            base = LOC_HINTS
        elif key == "gear":
            base = GEAR_HINTS
        elif key == "group":
            base = PLOT_GROUPS
        else:
            base = []
        seen = {r.get(key, "") for r in rows if r.get(key)}
        return sorted(seen | set(base), key=str.lower)

    def _box_options(self, _index) -> list:
        st = self.win.doc.state
        return [("—", NO_BOX)] + [(f"{b} · {st.boxes[b]['name']}", b) for b in st.box_ids]

    def _socket_options(self, index) -> list:
        st = self.win.doc.state
        r = st.rows(self.kind)[index.row()]
        res = [("—", 0)]
        if r["box"] != NO_BOX:
            used = st.used_map()
            for s in range(1, st.n_sockets + 1):
                if st.socket_free(self.kind, r["box"], s, used, (self.kind, index.row())):
                    res.append((f"S{s:02d}", s))
        return res

    # ---- refresh / filter ----
    def refresh(self) -> None:
        self.apply_filter()

    def apply_filter(self) -> None:
        text = self.search.text().strip().lower()
        only = self.only_free.isChecked()
        rows = self.win.doc.state.rows(self.kind)
        shown = patched = 0
        for i, r in enumerate(rows):
            is_patched = r["box"] != NO_BOX and r["socket"] > 0
            patched += is_patched
            hay = " ".join((r["name"], r["location"], r["note"], r["box"], r.get("type", ""),
                            f"{r['box']}{r['socket']}", f"{r['box']} s{r['socket']:02d}",
                            f"{tag_of(self.kind)}{i + 1:02d}", str(i + 1))).lower()
            vis = (not text or text in hay) and (not only or not is_patched)
            shown += vis
            if self.view.isRowHidden(i) == vis:
                self.view.setRowHidden(i, not vis)
        filt = " (filtered)" if shown != len(rows) else ""
        self.count.setText(f"{patched} of {len(rows)} patched{filt}")

    def focus_search(self) -> None:
        self.search.setFocus()
        self.search.selectAll()

    # ---- selection helpers ----
    def sel_cells(self) -> list:
        return sorted({(i.row(), i.column()) for i in self.view.selectedIndexes()
                       if not self.view.isRowHidden(i.row())})

    def sel_rows(self) -> list:
        return sorted({r for r, _c in self.sel_cells()})

    def select_rows(self, rows: list, col: int = 1) -> None:
        if not rows:
            return
        sel = QItemSelection()
        last = self.model.columnCount() - 1
        for r in rows:
            sel.select(self.model.index(r, 0), self.model.index(r, last))
        self.view.selectionModel().select(sel, QItemSelectionModel.SelectionFlag.ClearAndSelect)
        idx = self.model.index(rows[0], max(col, 1))
        self.view.selectionModel().setCurrentIndex(idx, QItemSelectionModel.SelectionFlag.NoUpdate)
        self.view.scrollTo(idx)

    # ---- edit actions ----
    def copy(self) -> None:
        cells = self.sel_cells()
        if not cells:
            return
        cs = set(cells)
        rows = sorted({r for r, _ in cells})
        cols = sorted({c for _, c in cells})
        text = "\n".join("\t".join(self.model.copy_text(r, c) if (r, c) in cs else "" for c in cols)
                         for r in rows)
        QApplication.clipboard().setText(text)
        self.win.toast(f"Copied {len(cells)} cell{'s' if len(cells) != 1 else ''}")

    def paste(self) -> None:
        text = QApplication.clipboard().text().replace("\r\n", "\n").replace("\r", "\n").rstrip("\n")
        if not text:
            return
        matrix = [line.split("\t") for line in text.split("\n")]
        cells = self.sel_cells()
        if not cells:
            cur = self.view.currentIndex()
            if not cur.isValid():
                return
            cells = [(cur.row(), cur.column())]
        if len(matrix) == 1 and len(matrix[0]) == 1 and len(cells) > 1:
            items = [(r, c, matrix[0][0]) for r, c in cells]
        else:
            r0, c0 = min(r for r, _ in cells), min(c for _, c in cells)
            items = [(r0 + dr, c0 + dc, t) for dr, line in enumerate(matrix)
                     for dc, t in enumerate(line) if c0 + dc < len(self.model.cols)]
        bad = self.model.set_texts(items, "paste")
        self.win.toast(f"Pasted {len(items) - bad} cells" + (f" · {bad} rejected (socket busy or invalid)" if bad else ""))

    def clear_cells(self) -> None:
        cells = self.sel_cells()
        if cells:
            self.model.clear_cells(cells)

    def fill_down(self) -> None:
        cells = self.sel_cells()
        if len({r for r, _ in cells}) < 2:
            self.win.toast("Select two or more rows in a column to fill down")
            return
        self.model.fill_down(cells)

    def unpatch(self) -> None:
        rows = self.sel_rows()
        if rows:
            self.win.doc.edit("unpatch", lambda s: [s.unpatch(self.kind, r) for r in rows])

    def auto_patch(self) -> None:
        rows = self.sel_rows()
        if not rows:
            self.win.toast("Select the channels you want to patch first (click their CH number)")
            return
        st = self.win.doc.state
        choices = ["Nearest box by stage position", "Any box (first free socket)"] + \
            [f"{b} · {st.boxes[b]['name']}" for b in st.box_ids]
        item, ok = QInputDialog.getItem(self.win, "Auto-patch",
                                        f"Patch {len(rows)} selected channel(s) to:", choices, 0, False)
        if not ok:
            return
        pos = choices.index(item)
        box = None if pos < 2 else st.box_ids[pos - 2]
        res = {}

        def mut(s: State) -> None:
            res["r"] = s.auto_patch(self.kind, rows, box, by_position=(pos == 0), desk=(pos == 0))
            res["far"] = s.last_far
        self.win.doc.edit("auto-patch", mut)
        done, missing = res.get("r", (0, 0))
        self.win.toast(f"Patched {done} channel(s)" + (f" · {res['far']} to a farther box (⚠ in Note)" if res.get("far") else "")
                       + (f" · {missing} had no free socket" if missing else ""))

    def auto_name(self) -> None:
        prefix, ok = QInputDialog.getText(self.win, "Auto-name",
                                          "Name prefix (the channel number is appended):",
                                          text="Input " if self.kind == "in" else "Output ")
        if not ok:
            return
        rows = self.sel_rows()
        if len(rows) < 2:
            rows = list(range(len(self.model.rows())))

        def mut(s: State) -> None:
            for r in rows:
                if not s.rows(self.kind)[r]["name"]:
                    s.rows(self.kind)[r]["name"] = f"{prefix}{r + 1:02d}"
        self.win.doc.edit("auto-name", mut)

    def insert_row(self) -> None:
        cur = self.view.currentIndex()
        if not cur.isValid():
            return
        r, res = cur.row(), {}
        self.win.doc.edit("insert channel", lambda s: res.update(ok=s.insert_row(self.kind, r)))
        if res.get("ok"):
            self.select_rows([r], cur.column())
        else:
            self.win.toast("Can't insert: the last channel is in use. Clear it first.")

    def delete_rows(self) -> None:
        rows = self.sel_rows()
        if rows:
            self.win.doc.edit("delete channel", lambda s: s.delete_rows(self.kind, rows))
            self.select_rows([min(rows)])

    def move(self, delta: int) -> None:
        rows = self.sel_rows()
        if not rows:
            return
        if self.search.text().strip() or self.only_free.isChecked():
            self.win.toast("Clear the filter before reordering channels")
            return
        res = {}
        col = self.view.currentIndex().column()
        self.win.doc.edit("move channel", lambda s: res.update(r=s.move_rows(self.kind, rows, delta)))
        self.select_rows(res.get("r", rows), col)

    def quick_patch(self) -> None:
        rows = self.sel_rows()
        if not rows:
            self.win.toast("Select the channels first (click their CH numbers), then use Quick patch")
            return
        st = self.win.doc.state
        ff = st.first_free(self.kind)
        text, ok = QInputDialog.getText(
            self.win, "Quick patch",
            f"Patch the {len(rows)} selected channel(s) in order onto consecutive sockets,\n"
            "starting at (box + socket, for example A1 or C5):", text=f"{ff[0]}{ff[1]}" if ff else "A1")
        if not ok:
            return
        m = re.fullmatch(r"\s*([A-Za-z])\s*[Ss]?(\d{1,2})\s*", text)
        box, start = (m.group(1).upper(), int(m.group(2))) if m else (None, 0)
        if not m or box not in st.box_ids or not 1 <= start <= st.n_sockets:
            self.win.toast(f"“{text.strip()}” is not a valid socket. Use a box letter and number, e.g. A3")
            return
        res = {}
        self.win.doc.edit("quick patch", lambda s: res.update(r=s.patch_sequence(self.kind, rows, box, start)))
        done, missing = res.get("r", (0, 0))
        self.win.toast(f"Patched {done} channel(s) starting at {box}{start}" + (f" · {missing} did not fit" if missing else ""))

    def insert_preset(self, name: str) -> None:
        items = PRESETS[self.kind][name]
        start = self.view.currentIndex().row() if self.view.currentIndex().isValid() else 0
        rows = self.model.rows()
        n = min(len(items), len(rows) - start)

        def mut(s: State) -> None:
            for k in range(n):
                row = s.rows(self.kind)[start + k]
                row["name"] = items[k][0]
                if items[k][1]:
                    row["location"] = items[k][1]
                if self.kind == "out" and len(items[k]) > 2:
                    row["type"] = items[k][2]
        self.win.doc.edit(f"insert preset “{name}”", mut)
        self.select_rows(list(range(start, start + n)))
        self.win.toast(f"Filled {n} channel(s) from “{name}”, starting at {tag_of(self.kind)}{start + 1:02d}"
                       + (f" · {len(items) - n} did not fit" if n < len(items) else ""))

    def _context_menu(self, pos: QPoint) -> None:
        w = self.win
        m = QMenu(self)
        for a in (w.act_copy, w.act_paste, w.act_clear, w.act_fill):
            m.addAction(a)
        m.addSeparator()
        for a in (w.act_autopatch, w.act_quickpatch, w.act_unpatch):
            m.addAction(a)
        m.addSeparator()
        for a in (w.act_insert, w.act_delete, w.act_up, w.act_down):
            m.addAction(a)
        m.exec(self.view.viewport().mapToGlobal(pos))
