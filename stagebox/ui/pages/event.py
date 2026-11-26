"""TODO"""
from __future__ import annotations

import re
from typing import TYPE_CHECKING

from PySide6.QtCore import QBuffer, QIODevice, Qt
from PySide6.QtGui import QColor, QImage, QPixmap
from PySide6.QtWidgets import (
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from stagebox.core.constants import EVENT_TEXT_FIELDS
from stagebox.core.event import stage_color
from stagebox.ui.pages.base import Page
from stagebox.ui.theme import T

if TYPE_CHECKING:
    from stagebox.ui.main_window import MainWindow


class EventPage(Page):
    def __init__(self, win: "MainWindow") -> None:
        super().__init__()
        self.win = win
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        inner = QWidget()
        inner.setObjectName("Canvas")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)
        scroll.setWidget(inner)
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(22, 18, 22, 18)
        lay.setSpacing(12)
        title = QLabel("Event details")
        title.setObjectName("PageTitle")
        lay.addWidget(title)
        sub = QLabel("This information heads the client documents and the printed patch sheets.")
        sub.setObjectName("Dim")
        lay.addWidget(sub)

        self.edits = {}
        card = QFrame()
        card.setObjectName("Card")
        grid = QGridLayout(card)
        grid.setContentsMargins(16, 14, 16, 14)
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(8)
        for n, (key, label) in enumerate(EVENT_TEXT_FIELDS):
            e = QLineEdit()
            e.setMaxLength(200)
            e.editingFinished.connect(lambda k=key, w=e: self._set(k, w.text()))
            self.edits[key] = e
            grid.addWidget(QLabel(label), n // 2, (n % 2) * 2)
            grid.addWidget(e, n // 2, (n % 2) * 2 + 1)
        lay.addWidget(card)

        card2 = QFrame()
        card2.setObjectName("Card")
        c2 = QVBoxLayout(card2)
        c2.setContentsMargins(16, 14, 16, 14)
        c2.addWidget(QLabel("General notes (printed on the cover page)"))
        self.notes = QPlainTextEdit()
        self.notes.setFixedHeight(80)
        self.notes.textChanged.connect(self._notes_changed)
        c2.addWidget(self.notes)
        row = QHBoxLayout()
        row.addWidget(QLabel("Stages:"))
        self.stages = QLineEdit()
        self.stages.setPlaceholderText("Main Stage, Second Stage, Acoustic Tent")
        self.stages.editingFinished.connect(self._set_stages)
        row.addWidget(self.stages, 1)
        c2.addLayout(row)
        row2 = QHBoxLayout()
        row2.addWidget(QLabel("Changeover estimate:"))
        self.co_base = QSpinBox()
        self.co_base.setRange(0, 240)
        self.co_base.setSuffix(" min base")
        self.co_per = QDoubleSpinBox()
        self.co_per.setRange(0, 30)
        self.co_per.setSingleStep(0.5)
        self.co_per.setSuffix(" min / cable")
        self.co_base.editingFinished.connect(self._set_co)
        self.co_per.editingFinished.connect(self._set_co)
        row2.addWidget(self.co_base)
        row2.addWidget(self.co_per)
        row2.addStretch(1)
        c2.addLayout(row2)
        c2.addWidget(QLabel("Name synonyms — one group per line, comma separated (e.g. “lead singer, frontman, mc”). "
                            "Used to match channels between bands."))
        self.aliases = QPlainTextEdit()
        self.aliases.setFixedHeight(70)
        self.aliases.setPlaceholderText("lead singer, frontman, mc\nsub, subwoofer")
        self.aliases.textChanged.connect(self._aliases_changed)
        c2.addWidget(self.aliases)
        lay.addWidget(card2)

        # logo, stage colours, pins
        card3 = QFrame()
        card3.setObjectName("Card")
        c3 = QVBoxLayout(card3)
        c3.setContentsMargins(16, 14, 16, 14)
        logo_row = QHBoxLayout()
        logo_row.addWidget(QLabel("Logo (on client documents):"))
        self.logo_preview = QLabel("none")
        self.logo_preview.setObjectName("Dim")
        self.logo_preview.setFixedHeight(40)
        load_logo = QPushButton("Load image…")
        load_logo.clicked.connect(self._load_logo)
        clear_logo = QPushButton("Clear")
        clear_logo.clicked.connect(lambda: self._set_logo(""))
        logo_row.addWidget(self.logo_preview, 1)
        logo_row.addWidget(load_logo)
        logo_row.addWidget(clear_logo)
        c3.addLayout(logo_row)
        c3.addWidget(QLabel("Stage colours (used on the schedule):"))
        self.stage_colors_box = QWidget()
        self.stage_colors_lay = QHBoxLayout(self.stage_colors_box)
        self.stage_colors_lay.setContentsMargins(0, 0, 0, 0)
        c3.addWidget(self.stage_colors_box)
        pin_hdr = QHBoxLayout()
        pin_hdr.addWidget(QLabel("Pinned channels (kept on the same socket in every act):"))
        pin_hdr.addStretch(1)
        add_pin = QPushButton("＋ Pin")
        add_pin.clicked.connect(self._add_pin)
        apply_pins = QPushButton("Apply to all acts")
        apply_pins.clicked.connect(self.win.apply_pins_action)
        pin_hdr.addWidget(add_pin)
        pin_hdr.addWidget(apply_pins)
        c3.addLayout(pin_hdr)
        self.pins_list = QListWidget()
        self.pins_list.setMaximumHeight(110)
        self.pins_list.itemDoubleClicked.connect(self._remove_pin)
        self.pins_list.setToolTip("Double-click a pin to remove it")
        c3.addWidget(self.pins_list)
        lay.addWidget(card3)
        lay.addStretch(1)
        self._loading = False

    def _load_logo(self) -> None:
        path, _f = QFileDialog.getOpenFileName(self, "Choose logo", "", "Images (*.png *.jpg *.jpeg *.bmp)")
        if not path:
            return
        img = QImage(path)
        if img.isNull():
            self.win.toast("Couldn't read that image")
            return
        img = img.scaled(360, 160, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        buf = QBuffer()
        buf.open(QIODevice.OpenModeFlag.WriteOnly)
        img.save(buf, "PNG")
        import base64
        data = "data:image/png;base64," + base64.b64encode(bytes(buf.data())).decode()
        self._set_logo(data)

    def _set_logo(self, data: str) -> None:
        self.win.doc.edit_project("set logo", lambda d: d.ev.__setitem__("logo", data))

    def _add_pin(self) -> None:
        st = self.win.doc.state
        name, ok = QInputDialog.getText(self, "Pin a channel", "Channel name (e.g. Talkback, Playback L):")
        if not ok or not name.strip():
            return
        sock, ok = QInputDialog.getText(self, "Pin a channel",
                                        f"Socket for “{name.strip()}” (e.g. H12, or B3):", text="H12")
        if not ok:
            return
        m = re.fullmatch(r"\s*([A-Za-z])\s*[Ss]?(\d{1,2})\s*", sock)
        if not m:
            self.win.toast("Use a socket like H12")
            return
        box, s = m.group(1).upper(), int(m.group(2))
        if box not in st.box_ids or not 1 <= s <= st.n_sockets:
            self.win.toast(f"{box}{s} is outside this show's boxes")
            return
        kind = "in" if st.mode(box, s) == "IN" else "out"
        pin = {"kind": kind, "name": name.strip()[:80], "box": box, "socket": s}
        self.win.doc.edit_project("add pin", lambda d: d.ev["pins"].append(pin))

    def _remove_pin(self, item) -> None:
        idx = self.pins_list.row(item)
        self.win.doc.edit_project("remove pin", lambda d: d.ev["pins"].pop(idx) if idx < len(d.ev["pins"]) else None)

    def _stage_color_pick(self, stage: str) -> None:
        from PySide6.QtWidgets import QColorDialog
        cur = stage_color(self.win.doc.ev, stage)
        c = QColorDialog.getColor(QColor(cur), self, f"Colour for {stage}")
        if c.isValid():
            self.win.doc.edit_project("stage colour",
                                      lambda d: d.ev["stage_colors"].__setitem__(stage, c.name()))

    def _set(self, key: str, value: str) -> None:
        if not self._loading and value.strip() != self.win.doc.ev.get(key, ""):
            self.win.doc.edit_project(f"edit {key}", lambda d: d.ev.__setitem__(key, value.strip()[:200]), merge=("ev", key))

    def _notes_changed(self) -> None:
        if self._loading:
            return
        v = self.notes.toPlainText()[:20000]
        self.win.doc.edit_project("edit notes", lambda d: d.ev.__setitem__("notes", v), merge=("ev", "notes"), log=False)

    def _aliases_changed(self) -> None:
        if self._loading:
            return
        v = self.aliases.toPlainText()[:20000]
        self.win.doc.edit_project("edit synonyms", lambda d: d.ev.__setitem__("aliases", v), merge=("ev", "aliases"), log=False)

    def _set_stages(self) -> None:
        if self._loading:
            return
        names = [x.strip()[:40] for x in self.stages.text().split(",") if x.strip()][:20] or ["Main Stage"]
        if names != self.win.doc.ev["stages"]:
            self.win.doc.edit_project("edit stages", lambda d: d.ev.__setitem__("stages", names))

    def _set_co(self) -> None:
        if self._loading:
            return
        b, p = self.co_base.value(), self.co_per.value()
        self.win.doc.edit_project("edit changeover estimate",
                                  lambda d: d.ev.update(co_base=b, co_per=p), merge=("ev", "co"), log=False)

    def refresh(self) -> None:
        self._loading = True
        ev = self.win.doc.ev
        for key, e in self.edits.items():
            if not e.hasFocus():
                e.setText(ev.get(key, ""))
        if not self.notes.hasFocus():
            self.notes.setPlainText(ev.get("notes", ""))
        if not self.stages.hasFocus():
            self.stages.setText(", ".join(ev["stages"]))
        if not self.aliases.hasFocus():
            self.aliases.setPlainText(ev.get("aliases", ""))
        self.co_base.setValue(int(ev.get("co_base", 10)))
        self.co_per.setValue(float(ev.get("co_per", 1.0)))
        # logo preview
        if ev.get("logo", "").startswith("data:image"):
            self.logo_preview.setText("")
            try:
                import base64
                raw = base64.b64decode(ev["logo"].split(",", 1)[1])
                pm = QPixmap()
                pm.loadFromData(raw)
                self.logo_preview.setPixmap(pm.scaledToHeight(36, Qt.TransformationMode.SmoothTransformation))
            except (ValueError, IndexError):                    # not a valid data: URL
                self.logo_preview.setText("logo set")
        else:
            self.logo_preview.setPixmap(QPixmap())
            self.logo_preview.setText("none")
        # stage colour swatches
        while self.stage_colors_lay.count():
            it = self.stage_colors_lay.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        for stage in ev["stages"]:
            btn = QPushButton(stage)
            col = stage_color(ev, stage)
            btn.setStyleSheet(f"background:{col};color:{T['ink']};border:none;border-radius:6px;padding:4px 10px;font-weight:600;")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _c=False, sge=stage: self._stage_color_pick(sge))
            self.stage_colors_lay.addWidget(btn)
        self.stage_colors_lay.addStretch(1)
        # pins
        self.pins_list.clear()
        for pin in ev.get("pins", []):
            self.pins_list.addItem(f"{'IN' if pin['kind']=='in' else 'OUT'}  {pin['name']}  →  {pin['box']} S{pin['socket']:02d}")
        self._loading = False
