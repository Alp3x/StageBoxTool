"""TODO"""
from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
)

from stagebox.export.html import _patch
from stagebox.ui.theme import T

if TYPE_CHECKING:
    from stagebox.core.state import State
    from stagebox.ui.main_window import MainWindow


class LineCheckDialog(QDialog):
    """Tick channels off during the line check. Space = OK, X = problem, Del = clear."""
    STATES = {"": ("·", "Not checked"), "ok": ("✓", "OK"), "bad": ("✗", "Problem")}

    def __init__(self, win: "MainWindow") -> None:
        super().__init__(win)
        self.win = win
        self.setWindowTitle("Line check")
        self.resize(760, 680)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 14, 18, 12)
        head = QLabel(f"Line check — {win.doc.act.name}")
        head.setObjectName("PageTitle")
        tip = QLabel("Space marks OK and moves on · X marks a problem · Del clears · the result is saved with the show "
                     "and can be undone.")
        tip.setObjectName("Dim")
        tip.setWordWrap(True)
        self.prog = QProgressBar()
        self.prog.setTextVisible(True)
        self.tabs = QTabWidget()
        self.t_in, self.t_out = self._table(), self._table()
        self.tabs.addTab(self.t_in, "Inputs")
        self.tabs.addTab(self.t_out, "Outputs")
        btns = QHBoxLayout()
        for text, fn in (("Mark OK", lambda: self._mark("ok")), ("Problem", lambda: self._mark("bad")),
                         ("Clear", lambda: self._mark("")), ("Reset all…", self._reset)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            btns.addWidget(b)
        btns.addStretch(1)
        close = QPushButton("Done")
        close.setObjectName("Primary")
        close.clicked.connect(self.accept)
        btns.addWidget(close)
        for w_ in (head, tip, self.prog):
            lay.addWidget(w_)
        lay.addWidget(self.tabs, 1)
        lay.addLayout(btns)
        self.refresh()
        self.t_in.setFocus()
        if self.t_in.rowCount():
            self.t_in.selectRow(0)

    def _table(self) -> QTableWidget:
        t = QTableWidget(0, 6)
        t.setHorizontalHeaderLabels(["", "Ch", "Name", "Mic / DI", "Patch", "Note"])
        t.verticalHeader().setVisible(False)
        t.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        t.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        t.horizontalHeader().setStretchLastSection(True)
        t.installEventFilter(self)
        t.cellDoubleClicked.connect(lambda _r, _c: self._mark("ok"))
        return t

    def _kind(self) -> str:
        return "in" if self.tabs.currentIndex() == 0 else "out"

    def _rows(self, kind: str) -> list:
        return [(i, r) for i, r in enumerate(self.win.doc.state.rows(kind)) if r["name"]]

    def refresh(self) -> None:
        colors = {"ok": T["green"], "bad": T["red"], "": T["dim"]}
        done = total = 0
        for kind, t in (("in", self.t_in), ("out", self.t_out)):
            rows = self._rows(kind)
            sel = t.currentRow()
            t.setRowCount(len(rows))
            for k, (i, r) in enumerate(rows):
                stt = r.get("lc", "")
                sym = QTableWidgetItem(self.STATES.get(stt, self.STATES[""])[0])
                sym.setForeground(QColor(colors.get(stt, T["dim"])))
                sym.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                f = sym.font()
                f.setBold(True)
                sym.setFont(f)
                t.setItem(k, 0, sym)
                patch = _patch(r)
                for c, v in enumerate([f"{i + 1:02d}", r["name"], r.get("gear", ""), patch, r.get("note", "")], 1):
                    it = QTableWidgetItem(v)
                    if stt == "bad":
                        it.setForeground(QColor(T["red"]))
                    t.setItem(k, c, it)
                done += stt in ("ok", "bad")
                total += 1
            t.resizeColumnsToContents()
            t.setColumnWidth(0, 34)
            if 0 <= sel < t.rowCount():
                t.selectRow(sel)
        bad = sum(1 for kind in ("in", "out") for _i, r in self._rows(kind) if r.get("lc") == "bad")
        self.prog.setMaximum(max(total, 1))
        self.prog.setValue(done)
        self.prog.setFormat(f"{done} / {total} checked" + (f" · {bad} problem(s)" if bad else ""))

    def _mark(self, state: str) -> None:
        t = self.t_in if self._kind() == "in" else self.t_out
        rows = self._rows(self._kind())
        sel = sorted({ix.row() for ix in t.selectedIndexes()}) or ([t.currentRow()] if t.currentRow() >= 0 else [])
        idx = [rows[k][0] for k in sel if 0 <= k < len(rows)]
        if not idx or not self.win._unlocked():
            return
        kind = self._kind()

        def mut(s_: State) -> None:
            for i in idx:
                if state:
                    s_.rows(kind)[i]["lc"] = state
                else:
                    s_.rows(kind)[i].pop("lc", None)
        self.win.doc.edit("line check", mut, merge="linecheck")
        self.refresh()
        if len(sel) == 1 and state and sel[0] + 1 < t.rowCount():   # move on to the next channel
            t.selectRow(sel[0] + 1)

    def _reset(self) -> None:
        if QMessageBox.question(self, "Line check", "Clear the line check for every channel of this act?") \
                != QMessageBox.StandardButton.Yes:
            return

        def mut(s_: State) -> None:
            for r in s_.inputs + s_.outputs:
                r.pop("lc", None)
        self.win.doc.edit("reset line check", mut)
        self.refresh()

    def eventFilter(self, obj, e) -> bool:
        if e.type() == QEvent.Type.KeyPress and obj in (self.t_in, self.t_out):
            k = e.key()
            if k == Qt.Key.Key_Space:
                self._mark("ok")
                return True
            if k == Qt.Key.Key_X:
                self._mark("bad")
                return True
            if k in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
                self._mark("")
                return True
        return super().eventFilter(obj, e)
