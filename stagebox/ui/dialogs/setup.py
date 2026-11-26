"""TODO"""
from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QSpinBox,
    QVBoxLayout,
)

from stagebox.core.constants import LIMITS
from stagebox.ui.theme import T

if TYPE_CHECKING:
    from stagebox.ui.main_window import MainWindow


class SetupDialog(QDialog):
    """Change how many channels, stage boxes and sockets the show has."""

    def __init__(self, win: "MainWindow") -> None:
        super().__init__(win)
        self.win = win
        self.setWindowTitle("Show setup")
        self.setMinimumWidth(420)
        cfg = win.doc.state.cfg
        lay = QVBoxLayout(self)
        lay.setSpacing(10)
        intro = QLabel("Choose the size of this show. Channels you remove are deleted; sockets that "
                       "disappear are unpatched. You can undo the change afterwards.")
        intro.setWordWrap(True)
        intro.setObjectName("Dim")
        lay.addWidget(intro)
        form = QFormLayout()
        self.spins = {}
        for key, label in (("inputs", "Input channels"), ("outputs", "Output channels"),
                           ("boxes", "Stage boxes"), ("sockets", "Sockets per stage box"),
                           ("fixed", "Fixed input sockets per box")):
            sp = QSpinBox()
            sp.setRange(*LIMITS[key])
            sp.setValue(cfg[key])
            sp.valueChanged.connect(self._changed)
            self.spins[key] = sp
            form.addRow(label, sp)
        lay.addLayout(form)
        note = QLabel("This changes the size of EVERY act's patch. Sockets after the fixed ones can be switched "
                      "between IN and OUT. Event and act details live on the Event and Schedule pages.")
        note.setWordWrap(True)
        note.setObjectName("Dim")
        lay.addWidget(note)
        self.impact = QLabel("")
        self.impact.setWordWrap(True)
        lay.addWidget(self.impact)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self._changed()

    def cfg(self) -> dict:
        return {k: sp.value() for k, sp in self.spins.items()}

    def _changed(self) -> None:
        self.spins["fixed"].setMaximum(self.spins["sockets"].value())
        lost, unpatched = self.win.doc.state.resize_impact(self.cfg())
        if lost or unpatched:
            parts = []
            if lost:
                parts.append(f"{lost} channel(s) with data will be removed")
            if unpatched:
                parts.append(f"{unpatched} patched channel(s) will be unpatched")
            self.impact.setText("⚠  " + " and ".join(parts) + ".")
            self.impact.setStyleSheet(f"color:{T['yellow']};")
        else:
            self.impact.setText("No existing data is affected.")
            self.impact.setStyleSheet(f"color:{T['green']};")
