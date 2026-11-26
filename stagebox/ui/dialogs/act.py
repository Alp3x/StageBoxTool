"""TODO"""
from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import QTime
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QTimeEdit,
    QVBoxLayout,
)

from stagebox.core.constants import ACT_STATUSES
from stagebox.core.timeutil import parse_hm

if TYPE_CHECKING:
    from stagebox.core.event import Act
    from stagebox.ui.main_window import MainWindow


class ActDialog(QDialog):
    """Add or edit one act: schedule slot, contact, notes and (when adding) where its patch comes from."""

    def __init__(self, win: "MainWindow", act: "Act | None", defaults: dict | None = None) -> None:
        super().__init__(win)
        self.win, self.editing = win, act is not None
        doc = win.doc
        self.setWindowTitle("Edit act" if act else "Add act")
        self.setMinimumWidth(520)
        d = defaults or {}
        lay = QVBoxLayout(self)
        form = QFormLayout()
        self.name = QLineEdit(act.name if act else d.get("name", ""))
        self.name.setPlaceholderText("Band / act name")
        form.addRow("Act name", self.name)
        self.day = QComboBox()
        for i in range(len(doc.days)):
            self.day.addItem(doc.day_label(i), i)
        self.day.setCurrentIndex(act.day if act else d.get("day", 0))
        form.addRow("Day", self.day)
        self.stage = QComboBox()
        self.stage.setEditable(True)
        stages = list(doc.ev["stages"]) + [a.stage for a in doc.acts if a.stage not in doc.ev["stages"]]
        self.stage.addItems(list(dict.fromkeys(stages)))
        self.stage.setCurrentText(act.stage if act else d.get("stage", stages[0]))
        form.addRow("Stage", self.stage)
        tl = QHBoxLayout()
        self.start, self.end = QTimeEdit(), QTimeEdit()
        for w in (self.start, self.end):
            w.setDisplayFormat("HH:mm")
        s0 = parse_hm(act.start if act else d.get("start", "18:00"))
        e0 = parse_hm(act.end if act else d.get("end", "19:00"))
        self.start.setTime(QTime(s0 // 60 % 24, s0 % 60))
        self.end.setTime(QTime(e0 // 60 % 24, e0 % 60))
        self.dur = QLabel("")
        self.dur.setObjectName("Dim")
        tl.addWidget(self.start)
        tl.addWidget(QLabel("to"))
        tl.addWidget(self.end)
        tl.addWidget(self.dur, 1)
        form.addRow("Time", tl)
        self.start.timeChanged.connect(self._dur)
        self.end.timeChanged.connect(self._dur)
        self._dur()
        self.status = QComboBox()
        self.status.addItems(ACT_STATUSES)
        self.status.setCurrentText(act.status if act else "Planned")
        form.addRow("Status", self.status)
        self.contact = QLineEdit(act.contact if act else "")
        self.contact.setPlaceholderText("Band contact / tour manager (phone, e-mail)")
        form.addRow("Contact", self.contact)
        lay.addLayout(form)
        lay.addWidget(QLabel("Notes (shown to clients)"))
        self.notes = QPlainTextEdit(act.notes if act else "")
        self.notes.setFixedHeight(64)
        lay.addWidget(self.notes)
        lay.addWidget(QLabel("Technical notes (internal only)"))
        self.tech = QPlainTextEdit(act.tech if act else "")
        self.tech.setFixedHeight(64)
        lay.addWidget(self.tech)
        self.base = QComboBox()
        if not self.editing:
            self.base.addItem("Empty patch, same size as the current act", "blank")
            self.base.addItem("Copy of the current act's patch", "current")
            for a in doc.sorted_acts():
                self.base.addItem(f"Copy of “{a.name}”", a.id)
            lay.addWidget(QLabel("Start the new act's patch from"))
            lay.addWidget(self.base)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def _dur(self) -> None:
        s = self.start.time().hour() * 60 + self.start.time().minute()
        e = self.end.time().hour() * 60 + self.end.time().minute()
        m = e - s if e > s else e + 1440 - s
        self.dur.setText(f"{m // 60} h {m % 60:02d} min" + ("  (ends after midnight)" if e <= s else ""))

    def _ok(self) -> None:
        if not self.name.text().strip():
            self.name.setFocus()
            return
        self.accept()

    def fields(self) -> dict:
        return {"name": self.name.text().strip(), "day": self.day.currentData(), "stage": self.stage.currentText().strip() or "Main Stage",
                "start": self.start.time().toString("HH:mm"), "end": self.end.time().toString("HH:mm"),
                "status": self.status.currentText(), "contact": self.contact.text().strip(),
                "notes": self.notes.toPlainText().strip(), "tech": self.tech.toPlainText().strip()}

    def base_choice(self):
        return self.base.currentData() if not self.editing else None
