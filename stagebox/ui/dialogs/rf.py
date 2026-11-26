"""RF list: the wireless channels of an act with their frequencies, and clashes across the event."""
from __future__ import annotations

import csv
import io
from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QListWidget,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from stagebox.core.project import atomic_write
from stagebox.core.rf import rf_clashes, rf_rows
from stagebox.core.state import tag_of

if TYPE_CHECKING:
    from stagebox.ui.main_window import MainWindow

COLS = [("ch", "Ch"), ("name", "Name"), ("gear", "System"), ("freq", "Frequency (MHz)"), ("rfgroup", "Group / channel"),
        ("batt", "Batteries")]
EDITABLE = {"freq", "rfgroup", "batt"}


class RFDialog(QDialog):
    def __init__(self, win: MainWindow) -> None:
        super().__init__(win)
        self.win = win
        self._loading = False
        self.setWindowTitle("RF list")
        self.resize(820, 620)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 16, 20, 14)
        lay.setSpacing(10)
        head = QLabel("RF list")
        head.setObjectName("PageTitle")
        sub = QLabel("Radio mics and in-ear transmitters, found from the channel names and the Mic / DI column. "
                     "Type each frequency in MHz; clashes are checked across acts that are on at the same time.")
        sub.setObjectName("Dim")
        sub.setWordWrap(True)
        row = QHBoxLayout()
        self.act = QComboBox()
        for a in win.doc.sorted_acts():
            self.act.addItem(f"{a.name}  ·  {win.doc.day_label(a.day)} {a.start}  ·  {a.stage}", a.id)
        self.act.setCurrentIndex(max(0, self.act.findData(win.doc.act.id)))
        self.act.currentIndexChanged.connect(lambda _i: self.refresh())
        row.addWidget(self.act, 1)
        self.table = QTableWidget(0, len(COLS))
        self.table.setHorizontalHeaderLabels([c[1] for c in COLS])
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.AllEditTriggers)
        self.table.itemChanged.connect(self._edited)
        self.clash_lbl = QLabel("")
        self.clash_lbl.setObjectName("SectionLabel")
        self.clashes = QListWidget()
        self.clashes.setMaximumHeight(110)
        btns = QHBoxLayout()
        b_csv = QPushButton("Save CSV…")
        b_csv.clicked.connect(self.save_csv)
        close = QPushButton("Close")
        close.setObjectName("Primary")
        close.clicked.connect(self.accept)
        btns.addWidget(b_csv)
        btns.addStretch(1)
        btns.addWidget(close)
        for w in (head, sub):
            lay.addWidget(w)
        lay.addLayout(row)
        lay.addWidget(self.table, 1)
        lay.addWidget(self.clash_lbl)
        lay.addWidget(self.clashes)
        lay.addLayout(btns)
        win.doc.changed.connect(self.refresh)
        self.refresh()

    def _act(self):
        return self.win.doc.act_by_id(self.act.currentData()) or self.win.doc.act

    def refresh(self) -> None:
        a = self._act()
        st = a.state
        self.rows = rf_rows(st)
        self._loading = True
        self.table.setRowCount(len(self.rows))
        for n, (k, i) in enumerate(self.rows):
            r = st.rows(k)[i]
            for c, (key, _t) in enumerate(COLS):
                val = f"{tag_of(k)}{i + 1:02d}" if key == "ch" else str(r.get(key, "") or "")
                it = QTableWidgetItem(val)
                if key not in EDITABLE:
                    it.setFlags(it.flags() & ~Qt.ItemFlag.ItemIsEditable)
                self.table.setItem(n, c, it)
        self.table.resizeColumnsToContents()
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self._loading = False
        cl = rf_clashes(self.win.doc)
        self.clashes.clear()
        self.clashes.addItems([t for t, _aid in cl] or ["No clashes found."])
        self.clash_lbl.setText(f"Clashes ({len(cl)})" if cl else "Clashes")

    def _edited(self, it: QTableWidgetItem) -> None:
        if self._loading:
            return
        key = COLS[it.column()][0]
        if key not in EDITABLE:
            return
        k, i = self.rows[it.row()]
        text = it.text().strip()[:40]
        self.win.doc.edit(f"set {key} of {tag_of(k)}{i + 1:02d}",
                          lambda s: s.rows(k)[i].__setitem__(key, text) if text else s.rows(k)[i].pop(key, None),
                          act_id=self._act().id)

    def as_csv(self) -> str:
        buf = io.StringIO()
        wr = csv.writer(buf)
        wr.writerow(["Act"] + [c[1] for c in COLS])
        for a in self.win.doc.sorted_acts():
            for k, i in rf_rows(a.state):
                r = a.state.rows(k)[i]
                wr.writerow([a.name] + [f"{tag_of(k)}{i + 1:02d}" if key == "ch" else r.get(key, "") for key, _t in COLS])
        return buf.getvalue()

    def save_csv(self) -> None:
        path, _f = QFileDialog.getSaveFileName(self, "Save RF list (all acts)", self.win._default_name("_rf.csv"), "CSV (*.csv)")
        if path:
            atomic_write(path, self.as_csv())
            self.win.toast("RF list saved")
