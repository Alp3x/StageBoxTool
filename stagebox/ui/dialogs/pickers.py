"""TODO"""
from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (
    QDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
)

from stagebox.ui.theme import T

if TYPE_CHECKING:
    from stagebox.ui.main_window import MainWindow


class ChannelPicker(QDialog):
    def __init__(self, parent, title: str, items: list) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(420, 520)
        lay = QVBoxLayout(self)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Type to filter…")
        self.lst = QListWidget()
        lay.addWidget(self.search)
        lay.addWidget(self.lst, 1)
        for text, payload, dim in items:
            it = QListWidgetItem(text)
            it.setData(Qt.ItemDataRole.UserRole, payload)
            if dim:
                it.setForeground(QBrush(QColor(T["dim"])))
            self.lst.addItem(it)
        self.lst.setCurrentRow(0)
        self.search.textChanged.connect(self._filter)
        self.search.returnPressed.connect(self._accept_current)
        self.lst.itemActivated.connect(lambda _i: self._accept_current())
        self.search.setFocus()

    def _filter(self, text: str) -> None:
        t = text.lower().strip()
        first = None
        for i in range(self.lst.count()):
            it = self.lst.item(i)
            hide = t not in it.text().lower()
            it.setHidden(hide)
            if not hide and first is None:
                first = i
        if first is not None:
            self.lst.setCurrentRow(first)

    def _accept_current(self) -> None:
        if self.lst.currentItem() and not self.lst.currentItem().isHidden():
            self.accept()

    def chosen(self):
        it = self.lst.currentItem()
        return it.data(Qt.ItemDataRole.UserRole) if it else None


class IssuesDialog(QDialog):
    def __init__(self, win: "MainWindow") -> None:
        super().__init__(win)
        self.win = win
        self.setWindowTitle("Patch check")
        self.resize(560, 420)
        lay = QVBoxLayout(self)
        issues = win.doc.issues
        head = QLabel("No problems found. Everything is consistent." if not issues
                      else f"{len(issues)} problem(s). Double-click one to jump to it.")
        lay.addWidget(head)
        self.lst = QListWidget()
        for lvl, kind, i, text in issues:
            it = QListWidgetItem(("✖  " if lvl == "error" else "⚠  ") + text)
            it.setData(Qt.ItemDataRole.UserRole, (kind, i))
            it.setForeground(QBrush(QColor(T["red"] if lvl == "error" else T["yellow"])))
            self.lst.addItem(it)
        lay.addWidget(self.lst, 1)
        self.lst.itemActivated.connect(self._jump)
        close = QPushButton("Close")
        close.clicked.connect(self.accept)
        lay.addWidget(close, 0, Qt.AlignmentFlag.AlignRight)

    def _jump(self, item) -> None:
        kind, i = item.data(Qt.ItemDataRole.UserRole)
        self.accept()
        self.win.goto(kind, i)
