"""TODO"""
from __future__ import annotations

import time
from copy import deepcopy
from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush, QColor, QFontDatabase
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QUndoView,
    QVBoxLayout,
)

from stagebox.core.diff import diff_states
from stagebox.core.state import State
from stagebox.ui.theme import T

if TYPE_CHECKING:
    from stagebox.ui.main_window import MainWindow


class DiffDialog(QDialog):
    def __init__(self, parent, title: str, lines: list) -> None:
        super().__init__(parent)
        self.setWindowTitle("Compare")
        self.resize(640, 460)
        lay = QVBoxLayout(self)
        head = QLabel(title + ("" if lines else "\n\nNo differences."))
        head.setWordWrap(True)
        lay.addWidget(head)
        if lines:
            box = QPlainTextEdit("\n".join(lines))
            box.setReadOnly(True)
            box.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
            lay.addWidget(box, 1)
        close = QPushButton("Close")
        close.clicked.connect(self.accept)
        lay.addWidget(close, 0, Qt.AlignmentFlag.AlignRight)


class RevisionsDialog(QDialog):
    """Festival-wide revision history — save/compare/restore the whole show file."""

    def __init__(self, win: "MainWindow") -> None:
        super().__init__(win)
        self.win = win
        self.setWindowTitle("Festival revisions")
        self.resize(560, 420)
        lay = QVBoxLayout(self)
        info = QLabel("A revision is a saved copy of the entire festival (all acts, schedule and event info). "
                      "Use it to keep “v1.0 sent to client”, then restore or compare later.")
        info.setWordWrap(True)
        info.setObjectName("Dim")
        lay.addWidget(info)
        self.lst = QListWidget()
        lay.addWidget(self.lst, 1)
        row = QHBoxLayout()
        self.b_save = QPushButton("Save revision…")
        self.b_save.setObjectName("Primary")
        self.b_rest = QPushButton("Restore")
        self.b_del = QPushButton("Delete")
        for b in (self.b_save, self.b_rest, self.b_del):
            row.addWidget(b)
        lay.addLayout(row)
        self.b_save.clicked.connect(self.save)
        self.b_rest.clicked.connect(self.restore)
        self.b_del.clicked.connect(self.delete)
        self.refresh()

    def refresh(self) -> None:
        self.lst.clear()
        for r in self.win.doc.revisions:
            acts = len((r.get("data") or {}).get("acts") or [])
            self.lst.addItem(f"{r['name']}   ·   {r['time']}   ·   {acts} act(s)")
        if self.lst.count():
            self.lst.setCurrentRow(0)

    def save(self) -> None:
        name, ok = QInputDialog.getText(self, "Save revision", "Name this revision:",
                                        text=f"Rev {self.win.doc.ev.get('revision', '1.0')}")
        if ok and name.strip():
            self.win.doc.add_revision(name.strip()[:60])
            self.refresh()

    def restore(self) -> None:
        i = self.lst.currentRow()
        if i < 0 or not self.win._unlocked():
            return
        name = self.win.doc.revisions[i]["name"]
        if QMessageBox.question(self, "Restore revision",
                                f"Replace the whole festival with “{name}”?\nThe current state is saved as a "
                                "revision first.") == QMessageBox.StandardButton.Yes:
            self.win.doc.restore_revision(i)
            self.refresh()
            self.win.toast(f"Restored “{name}”")

    def delete(self) -> None:
        i = self.lst.currentRow()
        if i >= 0 and QMessageBox.question(self, "Delete revision", "Delete this revision?") \
                == QMessageBox.StandardButton.Yes:
            self.win.doc.delete_revision(i)
            self.refresh()


class SnapshotsDialog(QDialog):
    """Named checkpoints stored inside the show file. Compare, restore or delete them."""

    def __init__(self, win: "MainWindow") -> None:
        super().__init__(win)
        self.win = win
        self.setWindowTitle("Snapshots")
        self.resize(560, 420)
        lay = QVBoxLayout(self)
        info = QLabel("A snapshot is a saved copy of the whole patch (for example “Soundcheck” or “Before the "
                      "support act”). They are saved inside the show file.")
        info.setWordWrap(True)
        info.setObjectName("Dim")
        lay.addWidget(info)
        self.lst = QListWidget()
        lay.addWidget(self.lst, 1)
        row = QHBoxLayout()
        self.btn_save = QPushButton("Save snapshot…")
        self.btn_save.setObjectName("Primary")
        self.btn_cmp = QPushButton("Compare with now")
        self.btn_rest = QPushButton("Restore")
        self.btn_del = QPushButton("Delete")
        for b in (self.btn_save, self.btn_cmp, self.btn_rest, self.btn_del):
            row.addWidget(b)
        lay.addLayout(row)
        self.btn_save.clicked.connect(self.save)
        self.btn_cmp.clicked.connect(self.compare)
        self.btn_rest.clicked.connect(self.restore)
        self.btn_del.clicked.connect(self.delete)
        self.lst.itemSelectionChanged.connect(self._sync)
        self.lst.itemDoubleClicked.connect(lambda _i: self.compare())
        self.refresh()

    def refresh(self) -> None:
        self.lst.clear()
        for s in self.win.doc.snapshots:
            st = State()
            st.load_json(s["data"])
            n = st.patched_count("in") + st.patched_count("out")
            self.lst.addItem(f"{s['name']}   ·   {s['time']}   ·   {len(st.inputs)} in / {len(st.outputs)} out, {n} patched")
        if self.lst.count():
            self.lst.setCurrentRow(0)
        self._sync()

    def _sync(self) -> None:
        has = self.lst.currentRow() >= 0
        for b in (self.btn_cmp, self.btn_rest, self.btn_del):
            b.setEnabled(has)

    def save(self) -> None:
        name, ok = QInputDialog.getText(self, "Save snapshot", "Name this snapshot:",
                                        text=time.strftime("Snapshot %H:%M"))
        if ok and name.strip():
            self.win.doc.add_snapshot(name.strip()[:60])
            self.refresh()

    def compare(self) -> None:
        i = self.lst.currentRow()
        if i < 0:
            return
        doc = self.win.doc
        lines = diff_states(doc.snapshot_state(i), doc.state)
        DiffDialog(self, f"Changes from snapshot “{doc.snapshots[i]['name']}” to the current patch:", lines).exec()

    def restore(self) -> None:
        i = self.lst.currentRow()
        doc = self.win.doc
        if i < 0 or doc.locked:
            if doc.locked:
                self.win.toast("The patch is locked. Unlock it before restoring a snapshot.")
            return
        name, data = doc.snapshots[i]["name"], deepcopy(doc.snapshots[i]["data"])
        if QMessageBox.question(self, "Restore snapshot",
                                f"Replace the current patch with “{name}”?\n"
                                "The current patch is saved as a new snapshot first, and you can still undo.") \
                != QMessageBox.StandardButton.Yes:
            return
        doc.add_snapshot(f"Before restoring “{name}”")
        doc.edit(f"restore snapshot “{name}”", lambda s: s.load_json(data))
        self.refresh()

    def delete(self) -> None:
        i = self.lst.currentRow()
        if i >= 0 and QMessageBox.question(self, "Delete snapshot", "Delete this snapshot?") \
                == QMessageBox.StandardButton.Yes:
            self.win.doc.delete_snapshot(i)
            self.refresh()


class ActivityDialog(QDialog):
    def __init__(self, win: "MainWindow") -> None:
        super().__init__(win)
        self.win, self._n = win, 0
        self.setWindowTitle("Activity log")
        self.resize(560, 460)
        lay = QVBoxLayout(self)
        info = QLabel("Everything that changed in this session, including edits from people on the live session.")
        info.setWordWrap(True)
        info.setObjectName("Dim")
        lay.addWidget(info)
        self.lst = QListWidget()
        lay.addWidget(self.lst, 1)
        win.doc.activityAdded.connect(self.refresh)
        self.refresh()

    def refresh(self) -> None:
        log = self.win.doc.activity
        if len(log) < self._n or self._n == 0 and self.lst.count():
            self.lst.clear()
            self._n = 0
        stick = self.lst.verticalScrollBar().value() >= self.lst.verticalScrollBar().maximum() - 4
        for ts, who, text in log[self._n:]:
            it = QListWidgetItem(f"{time.strftime('%H:%M:%S', time.localtime(ts))}   {who}   {text}")
            it.setForeground(QBrush(QColor(T["dim"] if who == "Host" else T["accent"])))
            self.lst.addItem(it)
        self._n = len(log)
        if stick:
            self.lst.scrollToBottom()


class HistoryDialog(QDialog):
    def __init__(self, win: "MainWindow") -> None:
        super().__init__(win)
        self.setWindowTitle("Undo history")
        self.resize(380, 460)
        lay = QVBoxLayout(self)
        info = QLabel("Click any step to jump the patch back (or forward) to that point.")
        info.setObjectName("Dim")
        lay.addWidget(info)
        self.view = QUndoView(win.doc.stack)
        self.view.setEmptyLabel("Opened / new show")
        lay.addWidget(self.view, 1)
        self.view.setEnabled(not win.doc.locked)
        win.doc.lockChanged.connect(lambda: self.view.setEnabled(not win.doc.locked))


class CompareActsDialog(QDialog):
    def __init__(self, win: "MainWindow") -> None:
        super().__init__(win)
        self.win = win
        self.setWindowTitle("Compare two acts")
        self.resize(640, 520)
        lay = QVBoxLayout(self)
        row = QHBoxLayout()
        self.a = QComboBox()
        self.b = QComboBox()
        for combo in (self.a, self.b):
            for act in win.doc.sorted_acts():
                combo.addItem(act.name, act.id)
            combo.currentIndexChanged.connect(lambda _i: self._render())
        if self.b.count() > 1:
            self.b.setCurrentIndex(1)
        row.addWidget(QLabel("From"))
        row.addWidget(self.a, 1)
        row.addWidget(QLabel("to"))
        row.addWidget(self.b, 1)
        lay.addLayout(row)
        self.out = QPlainTextEdit()
        self.out.setReadOnly(True)
        self.out.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        lay.addWidget(self.out, 1)
        close = QPushButton("Close")
        close.clicked.connect(self.accept)
        lay.addWidget(close, 0, Qt.AlignmentFlag.AlignRight)
        self._render()

    def _render(self) -> None:
        if not hasattr(self, "out"):
            return
        doc = self.win.doc
        aa, ba = doc.act_by_id(self.a.currentData()), doc.act_by_id(self.b.currentData())
        if not aa or not ba or aa is ba:
            self.out.setPlainText("Pick two different acts.")
            return
        lines = diff_states(aa.state, ba.state)
        self.out.setPlainText(f"{aa.name} → {ba.name}\n" + "=" * 40 + "\n\n"
                              + ("\n".join(lines) if lines else "The two patches are identical."))
