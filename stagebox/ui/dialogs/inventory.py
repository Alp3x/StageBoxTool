"""Gear inventory: what the event owns, and what is short at the busiest moment."""
from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from stagebox.core.gear import parse_inventory, peak_need, shortages
from stagebox.ui.theme import T

if TYPE_CHECKING:
    from stagebox.ui.main_window import MainWindow


class InventoryDialog(QDialog):
    def __init__(self, win: MainWindow) -> None:
        super().__init__(win)
        self.win = win
        self.setWindowTitle("Inventory and shortages")
        self.resize(900, 600)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 16, 20, 14)
        lay.setSpacing(10)
        head = QLabel("Inventory and shortages")
        head.setObjectName("PageTitle")
        sub = QLabel("List what you own, one item per line (“SM58 = 12” or “12 x SM58”). Need is the most used at "
                     "once: the biggest act on each stage, added up across stages playing the same day.")
        sub.setObjectName("Dim")
        sub.setWordWrap(True)
        split = QSplitter()
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 8, 0)
        ll.addWidget(QLabel("You own"))
        self.text = QPlainTextEdit(win.doc.ev.get("inventory", ""))
        self.text.setPlaceholderText("SM58 = 12\nSM57 = 10\nBeta 91 = 2\nRadial DI = 8")
        ll.addWidget(self.text, 1)
        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(8, 0, 0, 0)
        self.sum_lbl = QLabel("")
        rl.addWidget(self.sum_lbl)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Item", "Need", "Own", "When"])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        rl.addWidget(self.table, 1)
        split.addWidget(left)
        split.addWidget(right)
        split.setSizes([300, 600])
        btns = QHBoxLayout()
        btns.addStretch(1)
        close = QPushButton("Close")
        close.setObjectName("Primary")
        close.clicked.connect(self.accept)
        btns.addWidget(close)
        for w in (head, sub):
            lay.addWidget(w)
        lay.addWidget(split, 1)
        lay.addLayout(btns)
        self.text.textChanged.connect(self._text_changed)
        self.refresh()

    def _text_changed(self) -> None:
        v = self.text.toPlainText()[:20000]
        self.win.doc.edit_project("edit inventory", lambda d: d.ev.__setitem__("inventory", v), merge=("ev", "inventory"),
                                  log=False)
        self.refresh()

    def refresh(self) -> None:
        inv = parse_inventory(self.win.doc.ev.get("inventory", ""))
        need = peak_need(self.win.doc)
        short = {s[0] for s in shortages(self.win.doc, inv)}
        rows = sorted(need.items(), key=lambda kv: (kv[0] not in short, kv[0] not in inv, kv[0].lower()))
        self.table.setRowCount(len(rows))
        for n, (item, (cnt, where)) in enumerate(rows):
            own = inv.get(item)
            vals = [item, str(cnt), "—" if own is None else str(own), where]
            for c, v in enumerate(vals):
                it = QTableWidgetItem(v)
                if item in short:
                    it.setForeground(QColor(T["red"]))
                self.table.setItem(n, c, it)
        self.table.resizeColumnsToContents()
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        missing = sum(1 for item in need if item not in inv)
        self.sum_lbl.setText(f"{len(short)} item(s) short" + (f" · {missing} item(s) not in your list" if missing else "")
                             if inv else "Add your inventory on the left to check for shortages.")
