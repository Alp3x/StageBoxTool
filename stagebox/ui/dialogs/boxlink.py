"""How one stage box reaches the desks: straight to the desk or into another box, and over which link."""
from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QSpinBox,
    QVBoxLayout,
)

from stagebox.core.state import LINK_TYPES

if TYPE_CHECKING:
    from stagebox.ui.main_window import MainWindow


class BoxLinkDialog(QDialog):
    def __init__(self, win: MainWindow, box: str) -> None:
        super().__init__(win)
        self.win, self.box = win, box
        st = win.doc.state
        self.setWindowTitle(f"Connection · {st.boxes[box]['name']}")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 16, 20, 14)
        head = QLabel(f"{st.boxes[box]['name']} ({box})")
        head.setObjectName("PageTitle")
        sub = QLabel("For a digital box, set the first console port: each socket then shows the console input or "
                     "output it arrives on, and the console exports and labels use it.")
        sub.setObjectName("Dim")
        sub.setWordWrap(True)
        form = QFormLayout()
        self.parent_cb = QComboBox()
        self.parent_cb.addItem("Straight to the desk", "")
        for b in st.box_ids:
            if b != box and box not in st.box_chain(b):          # no loops
                self.parent_cb.addItem(f"Into {st.boxes[b]['name']} ({b})", b)
        self.parent_cb.setCurrentIndex(max(0, self.parent_cb.findData(st.box_parent(box))))
        link = st.box_link(box)
        self.type_cb = QComboBox()
        self.type_cb.addItems(LINK_TYPES)
        self.type_cb.setCurrentText(link["type"])
        self.start = QSpinBox()
        self.start.setRange(0, 512)
        self.start.setSpecialValueText("not numbered")
        self.start.setValue(link["start"])
        form.addRow("Feeds", self.parent_cb)
        form.addRow("Link", self.type_cb)
        form.addRow("First console port", self.start)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        for w in (head, sub):
            lay.addWidget(w)
        lay.addLayout(form)
        lay.addWidget(bb)

    def _ok(self) -> None:
        parent, typ, start = self.parent_cb.currentData(), self.type_cb.currentText(), self.start.value()
        b = self.box

        def mut(s):
            bd = s.boxes[b]
            if parent:
                bd["parent"] = parent
            else:
                bd.pop("parent", None)
            if typ == LINK_TYPES[0] and not start:
                bd.pop("link", None)
            else:
                bd["link"] = {"type": typ, "start": start}
        self.win.doc.edit(f"connection of box {b}", mut)
        self.accept()
