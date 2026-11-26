"""TODO"""
from __future__ import annotations

import csv
import io
import os
from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QComboBox,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from stagebox.core.constants import CAT_ORDER
from stagebox.core.gear import equipment_for
from stagebox.core.project import atomic_write

if TYPE_CHECKING:
    from stagebox.ui.main_window import MainWindow


class EquipmentDialog(QDialog):
    def __init__(self, win: "MainWindow") -> None:
        super().__init__(win)
        self.win = win
        self.setWindowTitle("Equipment list")
        self.resize(720, 620)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 14, 18, 12)
        head = QLabel("Equipment list")
        head.setObjectName("PageTitle")
        sub = QLabel("Counted from the Mic / DI, Note and output columns. For a day or the whole event, "
                     "<b>Need</b> is the most any single act uses (acts don't play at once); "
                     "<b>Total</b> adds every act up.")
        sub.setObjectName("Dim")
        sub.setWordWrap(True)
        row = QHBoxLayout()
        self.scope = QComboBox()
        self.scope.addItem(f"This act — {win.doc.act.name}", "act")
        for i in range(len(win.doc.days)):
            self.scope.addItem(f"Day: {win.doc.day_label(i)}", f"day:{i}")
        self.scope.addItem("Whole event", "all")
        self.scope.currentIndexChanged.connect(lambda _i: self.refresh())
        row.addWidget(QLabel("Scope"))
        row.addWidget(self.scope, 1)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Category", "Item", "Need", "Total"])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        btns = QHBoxLayout()
        b_copy = QPushButton("Copy")
        b_copy.setToolTip("Copy as text (paste into an email or a message to the rental company)")
        b_copy.clicked.connect(self.copy)
        b_csv = QPushButton("Save CSV…")
        b_csv.clicked.connect(self.save_csv)
        close = QPushButton("Close")
        close.setObjectName("Primary")
        close.clicked.connect(self.accept)
        btns.addWidget(b_copy)
        btns.addWidget(b_csv)
        btns.addStretch(1)
        btns.addWidget(close)
        for w_ in (head, sub):
            lay.addWidget(w_)
        lay.addLayout(row)
        lay.addWidget(self.table, 1)
        lay.addLayout(btns)
        self.rows: list = []
        self.refresh()

    def _acts(self) -> list:
        key = self.scope.currentData()
        doc = self.win.doc
        if key == "act":
            return [doc.act]
        if key and key.startswith("day:"):
            d = int(key[4:])
            return [a for a in doc.acts if a.day == d]
        return list(doc.acts)

    def refresh(self) -> None:
        per = [equipment_for(a.state) for a in self._acts()]
        keys = {k for e in per for k in e}
        self.rows = sorted(((k[0], k[1], max(e.get(k, 0) for e in per), sum(e.get(k, 0) for e in per)) for k in keys),
                           key=lambda r: (CAT_ORDER.index(r[0]) if r[0] in CAT_ORDER else 99, -r[2], r[1].lower()))
        self.table.setRowCount(len(self.rows))
        last = None
        for i, (cat, item, need, total) in enumerate(self.rows):
            vals = ["" if cat == last else cat, item if item != "count" else "—", str(need), str(total)]
            last = cat
            for c, v in enumerate(vals):
                it = QTableWidgetItem(v)
                if c >= 2:
                    it.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                if c == 0:
                    f = it.font()
                    f.setBold(True)
                    it.setFont(f)
                self.table.setItem(i, c, it)
        multi = len(per) > 1
        self.table.setColumnHidden(3, not multi)
        self.table.resizeColumnToContents(0)

    def as_text(self) -> str:
        multi = not self.table.isColumnHidden(3)
        out, last = [f"Equipment — {self.scope.currentText()}"], None
        for cat, item, need, total in self.rows:
            if cat != last:
                out.append(f"\n{cat}")
                last = cat
            label = "" if item == "count" else f"{item}  "
            out.append(f"  {label}x{need}" + (f"   (total {total})" if multi and total != need else ""))
        return "\n".join(out)

    def copy(self) -> None:
        QApplication.clipboard().setText(self.as_text())
        self.win.toast("Equipment list copied")

    def save_csv(self) -> None:
        path, _f = QFileDialog.getSaveFileName(self, "Save equipment list", self.win._default_name("_equipment.csv"),
                                               "CSV (*.csv)")
        if not path:
            return
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["Category", "Item", "Need", "Total"])
        for r in self.rows:
            w.writerow([r[0], "" if r[1] == "count" else r[1], r[2], r[3]])
        atomic_write(path, buf.getvalue())
        self.win.toast(f"Saved {os.path.basename(path)}")
