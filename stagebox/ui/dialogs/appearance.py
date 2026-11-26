"""TODO"""
from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from stagebox.ui.theme import (
    DEFAULT_FONT_SCALE,
    DEFAULT_THEME,
    FONT_SCALES,
    THEME_FAMILIES,
    THEMES,
    T,
    load_custom_theme,
    theme_counterpart,
    theme_name,
)
from stagebox.ui.widgets import ColorButton

if TYPE_CHECKING:
    from stagebox.ui.main_window import MainWindow


class AppearanceDialog(QDialog):
    """Choose a theme, text size, and build a custom theme."""
    SWATCH_FIELDS = [("accent", "Accent"), ("accent2", "Accent 2"), ("bg", "Background"), ("panel", "Panel"),
                     ("surface", "Surface"), ("surface2", "Surface 2"), ("border", "Border"), ("text", "Text"),
                     ("dim", "Muted text"), ("green", "IN / ok"), ("yellow", "Warning"), ("red", "Error"),
                     ("purple", "Location"), ("sel", "Selection"), ("ink", "On-accent text")]

    def __init__(self, win: "MainWindow") -> None:
        super().__init__(win)
        self.win = win
        self.setWindowTitle("Appearance")
        self.setMinimumWidth(560)
        s = win.settings
        self.cur_theme = theme_name(str(s.value("theme", DEFAULT_THEME)))
        self.cur_scale = str(s.value("font_scale", DEFAULT_FONT_SCALE))
        self.custom = load_custom_theme(s) or dict(THEMES[DEFAULT_THEME])
        lay = QVBoxLayout(self)
        lay.setSpacing(12)

        hdr = QHBoxLayout()
        hdr.addWidget(QLabel("Theme"))
        hdr.addStretch(1)
        swap = QPushButton("◐  Switch light / dark")
        swap.setToolTip("Same theme family, other mode (Ctrl+Shift+T)")
        swap.clicked.connect(lambda: self._choose(theme_counterpart(self.cur_theme)))
        hdr.addWidget(swap)
        lay.addLayout(hdr)
        holder = QWidget()
        grid = QGridLayout(holder)
        grid.setContentsMargins(0, 0, 6, 0)
        grid.setSpacing(8)
        for c, t in ((1, "Dark"), (2, "Light")):
            h = QLabel(t)
            h.setObjectName("Caption")
            grid.addWidget(h, 0, c)
        self.theme_btns = QButtonGroup(self)
        names = list(THEMES.keys()) + ["Custom"]
        for r, (fam, (dk, lt)) in enumerate(THEME_FAMILIES.items(), 1):
            fl = QLabel(fam)
            fl.setObjectName("Dim")
            grid.addWidget(fl, r, 0)
            for c, nm in ((1, dk), (2, lt)):
                card = self._theme_card(nm)
                self.theme_btns.addButton(card, names.index(nm))
                grid.addWidget(card, r, c)
        cl = QLabel("Your own")
        cl.setObjectName("Dim")
        grid.addWidget(cl, len(THEME_FAMILIES) + 1, 0)
        card = self._theme_card("Custom")
        self.theme_btns.addButton(card, names.index("Custom"))
        grid.addWidget(card, len(THEME_FAMILIES) + 1, 1, 1, 2)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(2, 1)
        self.theme_btns.idClicked.connect(lambda i: self._choose(names[i]))
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidget(holder)
        scroll.setMinimumHeight(330)
        lay.addWidget(scroll, 1)

        row = QHBoxLayout()
        row.addWidget(QLabel("Text size"))
        self.scale_combo = QComboBox()
        self.scale_combo.addItems(list(FONT_SCALES.keys()))
        self.scale_combo.setCurrentText(self.cur_scale if self.cur_scale in FONT_SCALES else DEFAULT_FONT_SCALE)
        self.scale_combo.currentTextChanged.connect(self._scale_changed)
        row.addWidget(self.scale_combo)
        row.addStretch(1)
        self.edit_btn = QPushButton("Customise colours…")
        self.edit_btn.clicked.connect(self._toggle_editor)
        row.addWidget(self.edit_btn)
        lay.addLayout(row)

        self.editor = QFrame()
        self.editor.setObjectName("Card")
        ev = QVBoxLayout(self.editor)
        top = QHBoxLayout()
        top.addWidget(QLabel("Custom theme — click a colour to change it"))
        top.addStretch(1)
        self.base_combo = QComboBox()
        self.base_combo.addItems(list(THEMES.keys()))
        start = QPushButton("Start from…")
        start.clicked.connect(self._start_from)
        top.addWidget(self.base_combo)
        top.addWidget(start)
        ev.addLayout(top)
        self.mode_row = QHBoxLayout()
        self.mode_row.addWidget(QLabel("Base mode (affects contrast):"))
        self.mode_combo = QComboBox()
        self.mode_combo.addItems(["dark", "light"])
        self.mode_combo.currentTextChanged.connect(self._mode_changed)
        self.mode_row.addWidget(self.mode_combo)
        self.mode_row.addStretch(1)
        ev.addLayout(self.mode_row)
        sw = QGridLayout()
        sw.setSpacing(6)
        self.swatches = {}
        for n, (key, label) in enumerate(self.SWATCH_FIELDS):
            cb = ColorButton(self.custom.get(key, "#888888"))
            cb.changed.connect(lambda k=key, b=cb: self._swatch_changed(k, b))
            self.swatches[key] = cb
            cell = QHBoxLayout()
            cell.addWidget(cb)
            lbl = QLabel(label)
            lbl.setObjectName("Dim")
            cell.addWidget(lbl)
            cell.addStretch(1)
            w = QWidget()
            w.setLayout(cell)
            sw.addWidget(w, n // 3, n % 3)
        ev.addLayout(sw)
        lay.addWidget(self.editor)
        self.editor.setVisible(False)

        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        bb.rejected.connect(self.accept)
        bb.accepted.connect(self.accept)
        lay.addWidget(bb)
        self._sync_selection()

    def _theme_card(self, name: str) -> QPushButton:
        btn = QPushButton()
        btn.setCheckable(True)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setMinimumHeight(46)
        btn.setText(name)
        btn.setStyleSheet(self._card_css(name))
        return btn

    def _card_css(self, name: str) -> str:
        pal = self.custom if name == "Custom" else THEMES[name]
        return (f"QPushButton{{text-align:left;padding:8px 12px;border:1px solid {pal['border']};"
                f"border-left:6px solid {pal['accent']};border-radius:8px;"
                f"background:{pal['surface']};color:{pal['text']};font-weight:600;}}"
                f"QPushButton:hover{{background:{pal['surface2']};}}"
                f"QPushButton:checked{{border:2px solid {T['accent']};border-left:6px solid {pal['accent']};}}")

    def _sync_selection(self) -> None:
        names = list(THEMES.keys()) + ["Custom"]
        idx = names.index(self.cur_theme) if self.cur_theme in names else 0
        btn = self.theme_btns.button(idx)
        if btn:
            btn.setChecked(True)

    def _choose(self, name: str) -> None:
        self.cur_theme = name
        self.win.apply_appearance(name, self.custom if name == "Custom" else None, self.scale_combo.currentText())
        self._restyle_cards()

    def _restyle_cards(self) -> None:
        names = list(THEMES.keys()) + ["Custom"]
        for i, name in enumerate(names):
            b = self.theme_btns.button(i)
            if b is not None:
                b.setStyleSheet(self._card_css(name))

    def _scale_changed(self, scale: str) -> None:
        self.win.apply_appearance(self.cur_theme, self.custom if self.cur_theme == "Custom" else None, scale)

    def _toggle_editor(self) -> None:
        self.editor.setVisible(not self.editor.isVisible())
        self.edit_btn.setText("Hide colours" if self.editor.isVisible() else "Customise colours…")
        if self.editor.isVisible():
            self.mode_combo.setCurrentText(self.custom.get("mode", "dark"))

    def _start_from(self) -> None:
        self.custom = dict(THEMES[self.base_combo.currentText()])
        for k, cb in self.swatches.items():
            cb.set_color(self.custom[k])
        self.mode_combo.setCurrentText(self.custom["mode"])
        self._apply_custom()

    def _swatch_changed(self, key: str, btn: "ColorButton") -> None:
        self.custom[key] = btn.color()
        self._apply_custom()

    def _mode_changed(self, mode: str) -> None:
        self.custom["mode"] = mode
        self._apply_custom()

    def _apply_custom(self) -> None:
        self.cur_theme = "Custom"
        self.win.apply_appearance("Custom", self.custom, self.scale_combo.currentText())
        self._sync_selection()
        self._restyle_cards()
