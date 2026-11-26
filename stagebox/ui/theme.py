"""Themes, the live palette T and the Qt stylesheet."""
from __future__ import annotations

import json
import re

from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication, QWidget

from stagebox.core.stage import box_color as _core_box_color

# Keys every theme must provide. "mode" is "dark" or "light" and controls a few
# contrast choices in the tables and the printed-report default.
THEME_KEYS = ("bg", "panel", "surface", "surface2", "border", "text", "dim", "accent",
              "accent2", "green", "yellow", "red", "purple", "ink", "sel", "mode")


THEMES = {
    "Minimal Dark": dict(bg="#141518", panel="#17181b", surface="#1b1c20", surface2="#24262b", border="#2b2d33",
                         text="#e6e7ea", dim="#8b8f98", accent="#6ea8fe", accent2="#e0a46b", green="#5fbf86",
                         yellow="#e5b454", red="#ef6b6b", purple="#b39ddb", ink="#0f1012", sel="#25324a", mode="dark"),
    "Minimal Light": dict(bg="#f6f6f7", panel="#fafafb", surface="#ffffff", surface2="#eff0f2", border="#e2e3e7",
                          text="#1d1f23", dim="#6b6f78", accent="#2f6fde", accent2="#b5652a", green="#2e8b57",
                          yellow="#a87410", red="#c93a3a", purple="#7c5cbf", ink="#ffffff", sel="#e2ebfb", mode="light"),
    "Gruvbox Dark": dict(bg="#1d2021", panel="#282828", surface="#2f2d2c", surface2="#3c3836", border="#504945", text="#ebdbb2", dim="#a89984", accent="#83a598", accent2="#fe8019", green="#b8bb26", yellow="#fabd2f", red="#fb4934", purple="#d3869b", ink="#1d2021", sel="#46403d", mode="dark"),
    "Gruvbox Light": dict(bg="#ebdbb2", panel="#f2e5bc", surface="#fbf1c7", surface2="#e6d5ae", border="#d5c4a1", text="#3c3836", dim="#7c6f64", accent="#076678", accent2="#af3a03", green="#79740e", yellow="#b57614", red="#9d0006", purple="#8f3f71", ink="#fbf1c7", sel="#e8dcae", mode="light"),
    "Catppuccin Mocha": dict(bg="#11111b", panel="#181825", surface="#1e1e2e", surface2="#313244", border="#45475a", text="#cdd6f4", dim="#a6adc8", accent="#89b4fa", accent2="#fab387", green="#a6e3a1", yellow="#f9e2af", red="#f38ba8", purple="#cba6f7", ink="#11111b", sel="#3b3d52", mode="dark"),
    "Catppuccin Latte": dict(bg="#dce0e8", panel="#e6e9ef", surface="#eff1f5", surface2="#ccd0da", border="#bcc0cc", text="#4c4f69", dim="#6c6f85", accent="#1e66f5", accent2="#fe640b", green="#40a02b", yellow="#df8e1d", red="#d20f39", purple="#8839ef", ink="#eff1f5", sel="#ccd0da", mode="light"),
    "Nord": dict(bg="#242933", panel="#2e3440", surface="#3b4252", surface2="#434c5e", border="#4c566a", text="#eceff4", dim="#aab4c5", accent="#88c0d0", accent2="#d08770", green="#a3be8c", yellow="#ebcb8b", red="#bf616a", purple="#b48ead", ink="#2e3440", sel="#4c566a", mode="dark"),
    "Nord Light": dict(bg="#d8dee9", panel="#e5e9f0", surface="#eceff4", surface2="#dfe4ec", border="#c2cad8", text="#2e3440", dim="#4c566a", accent="#5e81ac", accent2="#c0663f", green="#5f7f43", yellow="#a7802a", red="#bf616a", purple="#a0749a", ink="#eceff4", sel="#d8dee9", mode="light"),
    "Solarized Dark": dict(bg="#00212b", panel="#002b36", surface="#073642", surface2="#0d3f4c", border="#1f5260", text="#eee8d5", dim="#93a1a1", accent="#268bd2", accent2="#cb4b16", green="#859900", yellow="#b58900", red="#dc322f", purple="#6c71c4", ink="#fdf6e3", sel="#0f4655", mode="dark"),
    "Solarized Light": dict(bg="#eee8d5", panel="#f5efdc", surface="#fdf6e3", surface2="#e9e2cb", border="#d6cfb7", text="#073642", dim="#657b83", accent="#268bd2", accent2="#cb4b16", green="#859900", yellow="#b58900", red="#dc322f", purple="#6c71c4", ink="#fdf6e3", sel="#e6dfc6", mode="light"),
    "Tokyo Night": dict(bg="#16161e", panel="#1a1b26", surface="#1f2335", surface2="#292e42", border="#3b4261", text="#c0caf5", dim="#7f88b5", accent="#7aa2f7", accent2="#ff9e64", green="#9ece6a", yellow="#e0af68", red="#f7768e", purple="#bb9af7", ink="#16161e", sel="#2e3c64", mode="dark"),
    "Tokyo Night Day": dict(bg="#d0d5e3", panel="#e1e2e7", surface="#eef0f5", surface2="#d6d8e1", border="#c1c6d6", text="#3760bf", dim="#6172b0", accent="#2e7de9", accent2="#b15c00", green="#587539", yellow="#8c6c3e", red="#f52a65", purple="#9854f1", ink="#ffffff", sel="#c8d0e6", mode="light"),
    "One Dark": dict(bg="#1e2127", panel="#21252b", surface="#282c34", surface2="#2f343e", border="#3e4451", text="#dcdfe4", dim="#9da5b4", accent="#61afef", accent2="#d19a66", green="#98c379", yellow="#e5c07b", red="#e06c75", purple="#c678dd", ink="#1e2127", sel="#3e4451", mode="dark"),
    "One Light": dict(bg="#e5e5e6", panel="#f0f0f0", surface="#fafafa", surface2="#e8e8e9", border="#d0d0d2", text="#383a42", dim="#696c77", accent="#4078f2", accent2="#986801", green="#50a14f", yellow="#c18401", red="#e45649", purple="#a626a4", ink="#ffffff", sel="#dbe4fb", mode="light"),
    "Dracula": dict(bg="#191a21", panel="#21222c", surface="#282a36", surface2="#343746", border="#44475a", text="#f8f8f2", dim="#9aa3cf", accent="#bd93f9", accent2="#ffb86c", green="#50fa7b", yellow="#f1fa8c", red="#ff5555", purple="#ff79c6", ink="#191a21", sel="#44475a", mode="dark"),
    "Alucard (Dracula Light)": dict(bg="#efeddc", panel="#f6f3e2", surface="#fffbeb", surface2="#ece8d4", border="#d8d3bd", text="#1f1f1f", dim="#635d97", accent="#644ac9", accent2="#a34d14", green="#14710a", yellow="#846e15", red="#cb3a2a", purple="#a3144d", ink="#fffbeb", sel="#e3dcf5", mode="light"),
    "Rosé Pine": dict(bg="#191724", panel="#1f1d2e", surface="#26233a", surface2="#312e48", border="#403d52", text="#e0def4", dim="#908caa", accent="#c4a7e7", accent2="#ebbcba", green="#9ccfd8", yellow="#f6c177", red="#eb6f92", purple="#c4a7e7", ink="#191724", sel="#403d52", mode="dark"),
    "Rosé Pine Dawn": dict(bg="#f2e9e1", panel="#fffaf3", surface="#faf4ed", surface2="#efe5dc", border="#dfdad9", text="#575279", dim="#797593", accent="#907aa9", accent2="#d7827e", green="#56949f", yellow="#ea9d34", red="#b4637a", purple="#907aa9", ink="#faf4ed", sel="#dfdad9", mode="light"),
    "GitHub Dark": dict(bg="#010409", panel="#0d1117", surface="#161b22", surface2="#21262d", border="#30363d", text="#e6edf3", dim="#8b949e", accent="#2f81f7", accent2="#db6d28", green="#3fb950", yellow="#d29922", red="#f85149", purple="#a371f7", ink="#ffffff", sel="#1f2d44", mode="dark"),
    "GitHub Light": dict(bg="#eaeef2", panel="#f6f8fa", surface="#ffffff", surface2="#f0f3f6", border="#d0d7de", text="#1f2328", dim="#656d76", accent="#0969da", accent2="#bc4c00", green="#1a7f37", yellow="#9a6700", red="#cf222e", purple="#8250df", ink="#ffffff", sel="#ddf4ff", mode="light"),
    "Everforest Dark": dict(bg="#232a2e", panel="#2d353b", surface="#343f44", surface2="#3d484d", border="#475258", text="#d3c6aa", dim="#9da9a0", accent="#7fbbb3", accent2="#e69875", green="#a7c080", yellow="#dbbc7f", red="#e67e80", purple="#d699b6", ink="#232a2e", sel="#4f585e", mode="dark"),
    "Everforest Light": dict(bg="#efebd4", panel="#f4f0d9", surface="#fdf6e3", surface2="#e6e2cc", border="#d8d3ba", text="#5c6a72", dim="#829181", accent="#3a94c5", accent2="#f57d26", green="#8da101", yellow="#dfa000", red="#f85552", purple="#df69ba", ink="#fdf6e3", sel="#e5dfc5", mode="light"),
    "Kanagawa Wave": dict(bg="#16161d", panel="#1f1f28", surface="#2a2a37", surface2="#363646", border="#54546d", text="#dcd7ba", dim="#9b998a", accent="#7e9cd8", accent2="#ffa066", green="#98bb6c", yellow="#e6c384", red="#e46876", purple="#957fb8", ink="#16161d", sel="#2d4f67", mode="dark"),
    "Kanagawa Lotus": dict(bg="#e4d794", panel="#e7dba0", surface="#f2ecbc", surface2="#e5ddb0", border="#d5cea3", text="#545464", dim="#716e61", accent="#4d699b", accent2="#cc6d00", green="#6f894e", yellow="#77713f", red="#c84053", purple="#624c83", ink="#f2ecbc", sel="#c9cbd1", mode="light"),
    "Ayu Dark": dict(bg="#0b0e14", panel="#0d1017", surface="#131721", surface2="#1a1f29", border="#2d3640", text="#bfbdb6", dim="#8a8f98", accent="#e6b450", accent2="#ff8f40", green="#aad94c", yellow="#e6b450", red="#f07178", purple="#d2a6ff", ink="#0b0e14", sel="#273747", mode="dark"),
    "Ayu Light": dict(bg="#e7e8e9", panel="#f3f4f5", surface="#fcfcfc", surface2="#eceef0", border="#d9dbdd", text="#5c6166", dim="#8a9199", accent="#fa8d3e", accent2="#399ee6", green="#6c9200", yellow="#c78900", red="#e65050", purple="#a37acc", ink="#ffffff", sel="#e6eaf0", mode="light"),
}


# family -> (dark, light): Ctrl+Shift+T switches between the two of the current family
THEME_FAMILIES = {
    "Minimal": ("Minimal Dark", "Minimal Light"),
    "Gruvbox": ("Gruvbox Dark", "Gruvbox Light"), "Catppuccin": ("Catppuccin Mocha", "Catppuccin Latte"),
    "Nord": ("Nord", "Nord Light"), "Solarized": ("Solarized Dark", "Solarized Light"),
    "Tokyo Night": ("Tokyo Night", "Tokyo Night Day"), "One": ("One Dark", "One Light"),
    "Dracula": ("Dracula", "Alucard (Dracula Light)"), "Rosé Pine": ("Rosé Pine", "Rosé Pine Dawn"),
    "GitHub": ("GitHub Dark", "GitHub Light"), "Everforest": ("Everforest Dark", "Everforest Light"),
    "Kanagawa": ("Kanagawa Wave", "Kanagawa Lotus"), "Ayu": ("Ayu Dark", "Ayu Light"),
}


# themes from earlier versions -> the closest new one (saved settings keep working)
THEME_ALIASES = {"Console (Gruvbox)": "Gruvbox Dark", "Daylight (light)": "Gruvbox Light", "Stage Blue": "Tokyo Night",
                 "Midnight": "Catppuccin Mocha", "Backstage": "Everforest Dark", "Daybreak (light)": "GitHub Light",
                 "Carbon": "Ayu Dark", "dark": "Gruvbox Dark", "light": "Gruvbox Light"}


def theme_name(name: str) -> str:
    name = THEME_ALIASES.get(name, name)
    return name if name in THEMES or name == "Custom" else DEFAULT_THEME


def theme_counterpart(name: str) -> str:
    """The light version of a dark theme and vice versa."""
    for dark, light in THEME_FAMILIES.values():
        if name == dark:
            return light
        if name == light:
            return dark
    return "Gruvbox Light" if T.get("mode") == "dark" else "Gruvbox Dark"


DEFAULT_THEME = "Minimal Dark"


FONT_SCALES = {"Compact": 9, "Normal": 10, "Large": 11, "Extra large": 12}


DEFAULT_FONT_SCALE = "Normal"


def clean_theme(raw: dict, base: str = DEFAULT_THEME) -> dict:
    """A full, valid theme dict from possibly-partial saved data."""
    out = dict(THEMES[base])
    if isinstance(raw, dict):
        for k in THEME_KEYS:
            v = raw.get(k)
            if k == "mode":
                if v in ("dark", "light"):
                    out[k] = v
            elif isinstance(v, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", v.strip()):
                out[k] = v.strip().lower()
    return out


T: dict = dict(THEMES[DEFAULT_THEME])     # live palette (mutated in place on theme change)


_FONT_PT = [FONT_SCALES[DEFAULT_FONT_SCALE]]


def load_custom_theme(settings) -> dict | None:
    raw = settings.value("custom_theme")
    if isinstance(raw, str) and raw:
        try:
            raw = json.loads(raw)
        except ValueError:
            raw = None
    return clean_theme(raw) if isinstance(raw, dict) else None


def resolve_theme(name: str, custom: dict | None) -> dict:
    if name == "Custom" and custom:
        return clean_theme(custom)
    return dict(THEMES[theme_name(name)]) if theme_name(name) in THEMES else dict(THEMES[DEFAULT_THEME])


def apply_theme(app: QApplication, name: str, custom: dict | None = None, font_pt: int | None = None) -> None:
    T.clear()
    T.update(resolve_theme(name, custom))
    if font_pt:
        _FONT_PT[0] = font_pt
    pal = QPalette()
    for role, key in [(QPalette.ColorRole.Window, "bg"), (QPalette.ColorRole.WindowText, "text"),
                      (QPalette.ColorRole.Base, "surface"), (QPalette.ColorRole.AlternateBase, "panel"),
                      (QPalette.ColorRole.Text, "text"), (QPalette.ColorRole.Button, "surface2"),
                      (QPalette.ColorRole.ButtonText, "text"), (QPalette.ColorRole.ToolTipBase, "surface2"),
                      (QPalette.ColorRole.ToolTipText, "text"), (QPalette.ColorRole.Highlight, "accent"),
                      (QPalette.ColorRole.HighlightedText, "ink"), (QPalette.ColorRole.PlaceholderText, "dim")]:
        pal.setColor(role, QColor(T[key]))
    app.setPalette(pal)
    app.setStyleSheet(make_qss(T))


def make_qss(t: dict) -> str:
    """One flat, quiet style for every theme: few borders, colour only where it carries meaning."""
    fs = _FONT_PT[0]
    return f"""
QWidget {{ color: {t['text']}; font-size: {fs}pt; }}
QMainWindow, QDialog {{ background: {t['bg']}; }}
QToolTip {{ background: {t['surface2']}; color: {t['text']}; border: 1px solid {t['border']}; padding: 5px 7px; }}
QMenuBar {{ background: {t['bg']}; border-bottom: 1px solid {t['border']}; padding: 1px 4px; }}
QMenuBar::item {{ padding: 5px 10px; background: transparent; border-radius: 5px; color: {t['dim']}; }}
QMenuBar::item:selected {{ background: {t['surface2']}; color: {t['text']}; }}
QMenu {{ background: {t['panel']}; border: 1px solid {t['border']}; padding: 5px; border-radius: 8px; }}
QMenu::item {{ padding: 6px 26px 6px 12px; border-radius: 5px; }}
QMenu::item:selected {{ background: {t['surface2']}; }}
QMenu::item:disabled {{ color: {t['dim']}; }}
QMenu::separator {{ height: 1px; background: {t['border']}; margin: 5px 6px; }}
#Sidebar {{ background: {t['bg']}; border-right: 1px solid {t['border']}; }}
#AppTitle {{ font-size: 13pt; font-weight: 600; }}
#Caption, #SectionLabel {{ color: {t['dim']}; font-size: 8pt; font-weight: 600; letter-spacing: 0.5px; }}
#Stats {{ color: {t['dim']}; font-size: 9pt; }}
#PageTitle {{ font-size: 14pt; font-weight: 600; }}
#Dim {{ color: {t['dim']}; }}
QPushButton#Nav {{ text-align: left; padding: 8px 12px; border: none; border-radius: 6px;
                   background: transparent; color: {t['dim']}; }}
QPushButton#Nav:hover {{ color: {t['text']}; }}
QPushButton#Nav:checked {{ background: {t['surface2']}; color: {t['text']}; }}
QToolButton#NavHeader {{ text-align: left; padding: 4px 6px; border: none; background: transparent;
                         color: {t['dim']}; font-size: 8pt; font-weight: 600; }}
QToolButton#NavHeader:hover {{ color: {t['text']}; }}
QToolButton#Collapse {{ border: none; background: transparent; color: {t['dim']}; font-size: 14pt; padding: 2px 6px; }}
QToolButton#Collapse:hover {{ color: {t['text']}; }}
QLineEdit, QPlainTextEdit, QSpinBox, QTimeEdit, QDateEdit {{ background: {t['surface']}; border: 1px solid {t['border']};
             border-radius: 6px; padding: 5px 8px; selection-background-color: {t['accent']}; selection-color: {t['ink']}; }}
QLineEdit:focus, QPlainTextEdit:focus, QSpinBox:focus {{ border-color: {t['accent']}; }}
QPushButton {{ background: transparent; border: 1px solid {t['border']}; border-radius: 6px; padding: 5px 12px; }}
QPushButton:hover {{ background: {t['surface2']}; }}
QPushButton:pressed {{ background: {t['sel']}; }}
QPushButton:disabled {{ color: {t['dim']}; }}
QPushButton#Primary {{ background: {t['text']}; color: {t['bg']}; border-color: {t['text']}; font-weight: 600; }}
QPushButton#Primary:hover {{ background: {t['dim']}; border-color: {t['dim']}; }}
QPushButton#Flat {{ background: transparent; border: none; color: {t['dim']}; text-align: left; padding: 6px 8px; }}
QPushButton#Flat:hover {{ color: {t['text']}; background: {t['surface2']}; }}
QToolButton {{ background: transparent; border: none; border-radius: 6px; padding: 4px 8px; }}
QToolButton:hover {{ background: {t['surface2']}; }}
QToolButton::menu-indicator {{ image: none; }}
QCheckBox {{ spacing: 7px; }}
QComboBox {{ background: {t['surface']}; border: 1px solid {t['border']}; border-radius: 6px; padding: 4px 8px; }}
QComboBox:focus {{ border-color: {t['accent']}; }}
QComboBox QAbstractItemView {{ background: {t['panel']}; border: 1px solid {t['border']};
                               selection-background-color: {t['surface2']}; selection-color: {t['text']}; outline: 0; }}
QTableView, QTableWidget {{ background: {t['bg']}; alternate-background-color: {t['bg']};
              border: none; border-top: 1px solid {t['border']}; gridline-color: {t['border']};
              selection-background-color: {t['sel']}; selection-color: {t['text']}; }}
QTableView::item {{ border-bottom: 1px solid {t['border']}; padding: 0 4px; }}
QTableView::indicator, QCheckBox::indicator {{ width: 14px; height: 14px; border: 1px solid {t['dim']};
                                              border-radius: 3px; background: transparent; }}
QTableView::indicator:checked, QCheckBox::indicator:checked {{ background: {t['green']}; border-color: {t['green']}; }}
QTableView QLineEdit {{ border: 1px solid {t['accent']}; border-radius: 0; padding: 0 6px; margin: 0; }}
QTableView QComboBox {{ border: 1px solid {t['accent']}; border-radius: 0; padding: 0 6px; margin: 0; }}
QHeaderView::section {{ background: {t['bg']}; color: {t['dim']}; border: none;
                        border-bottom: 1px solid {t['border']}; padding: 6px 8px; font-weight: 600; font-size: 8.5pt; }}
QTableCornerButton::section {{ background: {t['bg']}; border: none; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {t['border']}; border-radius: 3px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: {t['dim']}; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: {t['border']}; border-radius: 3px; min-width: 30px; }}
QScrollBar::handle:horizontal:hover {{ background: {t['dim']}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QScrollArea {{ border: none; background: transparent; }}
#Canvas {{ background: transparent; }}
QTextBrowser {{ background: {t['surface']}; border: 1px solid {t['border']}; border-radius: 8px; padding: 6px; }}
QListWidget {{ background: transparent; border: 1px solid {t['border']}; border-radius: 8px; padding: 4px; outline: 0; }}
QListWidget::item {{ padding: 6px 8px; border-radius: 5px; }}
QListWidget::item:selected {{ background: {t['surface2']}; color: {t['text']}; }}
QTabWidget::pane {{ border: none; border-top: 1px solid {t['border']}; }}
QTabBar::tab {{ background: transparent; padding: 7px 12px; color: {t['dim']}; border-bottom: 2px solid transparent; }}
QTabBar::tab:selected {{ color: {t['text']}; border-bottom-color: {t['text']}; }}
QProgressBar {{ background: {t['surface2']}; border: none; border-radius: 2px; max-height: 4px; text-align: center; }}
QProgressBar::chunk {{ background: {t['accent']}; border-radius: 2px; }}
QLineEdit#BoxName {{ background: transparent; border: none; border-bottom: 1px solid transparent; border-radius: 0;
                    font-weight: 600; font-size: 10.5pt; padding: 2px 0; }}
QLineEdit#BoxName:focus {{ border-bottom-color: {t['accent']}; }}
#Card {{ background: {t['surface']}; border: 1px solid {t['border']}; border-radius: 8px; }}
#Rail {{ background: {t['bg']}; border-right: 1px solid {t['border']}; min-width: 72px; max-width: 72px; }}
#RailMark {{ background: transparent; color: {t['text']}; font-weight: 700; font-size: 12pt;
            min-height: 40px; max-height: 40px; margin: 0 9px; }}
QToolButton#RailBtn {{ background: transparent; border: none; border-radius: 8px; color: {t['dim']};
                      padding: 9px 2px; font-size: 8pt; min-width: 58px; }}
QToolButton#RailBtn:hover {{ color: {t['text']}; }}
QToolButton#RailBtn:checked {{ background: {t['surface2']}; color: {t['text']}; }}
QToolButton#RailBtnSmall {{ background: transparent; border: none; border-radius: 8px; color: {t['dim']};
                           padding: 6px 2px; font-size: 7.5pt; min-width: 58px; }}
QToolButton#RailBtnSmall:hover {{ color: {t['text']}; }}
#TopBar {{ background: {t['bg']}; }}
#TabBar {{ background: {t['bg']}; border-bottom: 1px solid {t['border']}; }}
QComboBox#ActSwitch {{ font-weight: 600; font-size: 10.5pt; padding: 5px 10px; border-radius: 8px;
                      background: transparent; border: 1px solid {t['border']}; }}
QComboBox#ActSwitch:hover {{ background: {t['surface2']}; }}
QLineEdit#ActName {{ background: {t['surface']}; border: 1px solid {t['border']}; border-radius: 6px; padding: 5px 8px; }}
QLineEdit#ActName:hover, QLineEdit#ActName:focus {{ border-color: {t['accent']}; color: {t['text']}; }}
QPushButton#Tab {{ background: transparent; border: none; border-radius: 0; padding: 8px 2px 6px 2px; margin-right: 18px;
                  color: {t['dim']}; border-bottom: 2px solid transparent; }}
QPushButton#Tab:hover {{ color: {t['text']}; background: transparent; }}
QPushButton#Tab:checked {{ color: {t['text']}; border-bottom: 2px solid {t['text']}; font-weight: 600; }}
QPushButton#SearchBox {{ background: transparent; border: 1px solid {t['border']}; border-radius: 8px;
                        color: {t['dim']}; padding: 5px 12px; text-align: left; min-width: 150px; }}
QPushButton#SearchBox:hover {{ color: {t['text']}; background: {t['surface2']}; }}
#NotifyPanel {{ background: {t['panel']}; border: 1px solid {t['border']}; border-radius: 10px; }}
QPushButton#NotifyItem {{ background: transparent; border: none; text-align: left; padding: 5px 6px; border-radius: 6px; }}
QPushButton#NotifyItem:hover {{ background: {t['surface2']}; }}
QLabel#NotifyNew {{ font-weight: 600; }}
QPushButton#Pill {{ background: transparent; border: 1px solid {t['border']}; border-radius: 8px;
                   padding: 5px 11px; color: {t['dim']}; }}
QPushButton#Pill:hover {{ background: {t['surface2']}; color: {t['text']}; }}
QToolButton#IconBtn {{ background: transparent; border: 1px solid {t['border']}; border-radius: 8px;
                      padding: 4px 8px; color: {t['dim']}; font-size: 11pt; }}
QToolButton#IconBtn:hover {{ background: {t['surface2']}; color: {t['text']}; }}
QToolButton#IconBtn:checked {{ color: {t['text']}; background: {t['surface2']}; }}
#Inspector {{ background: {t['bg']}; border-left: 1px solid {t['border']}; }}
#InspHead {{ font-size: 13pt; font-weight: 600; }}
#InspBody {{ font-size: 9.5pt; }}
QLineEdit#InspField {{ padding: 5px 8px; border-radius: 6px; }}
QPushButton#Chip {{ border-radius: 8px; padding: 4px 10px; font-size: 8.5pt; }}
QPushButton#Chip:checked {{ background: {t['text']}; color: {t['bg']}; border-color: {t['text']}; }}
QSplitter#Body::handle {{ background: {t['border']}; width: 1px; }}
#Status {{ color: {t['dim']}; padding: 0 10px; }}
QToolButton#NavArrow {{ background: transparent; border: none; color: {t['dim']}; font-size: 15pt; padding: 0 4px; }}
QToolButton#NavArrow:hover {{ color: {t['text']}; background: transparent; }}
QToolButton#NavArrow:disabled {{ color: {t['border']}; }}
QToolButton#ActStep {{ background: transparent; border: none; color: {t['dim']}; font-size: 8pt; padding: 4px; }}
QToolButton#ActStep:hover {{ color: {t['text']}; }}
QToolButton#ActStep:disabled {{ color: {t['border']}; }}
QPushButton#VerBtn {{ background: transparent; border: none; color: {t['dim']}; padding: 0 10px; }}
QPushButton#VerBtn:hover {{ color: {t['text']}; background: transparent; }}
QStatusBar {{ background: {t['bg']}; color: {t['dim']}; border-top: 1px solid {t['border']}; }}
QStatusBar::item {{ border: none; }}
#Palette {{ background: {t['panel']}; border: 1px solid {t['border']}; border-radius: 12px; }}
QLineEdit#PaletteInput {{ font-size: 12pt; padding: 10px 12px; border-radius: 8px; }}
QListWidget#PaletteList {{ border: none; background: transparent; font-size: 10pt; }}
QListWidget#PaletteList::item {{ padding: 7px 10px; border-radius: 6px; }}
QListWidget#PaletteList::item:selected {{ background: {t['surface2']}; color: {t['text']}; }}
"""


def set_css(widget: QWidget, css: str) -> None:
    """setStyleSheet only when it actually changed (keeps refreshes cheap)."""
    if widget.property("_css") != css:
        widget.setStyleSheet(css)
        widget.setProperty("_css", css)


def mix(a: str, b: str, t: float = 0.5) -> str:
    """Colour between a and b (t = 0 -> a, 1 -> b), for quiet text that must still be readable."""
    ca, cb = QColor(a), QColor(b)
    return QColor(round(ca.red() + (cb.red() - ca.red()) * t), round(ca.green() + (cb.green() - ca.green()) * t),
                  round(ca.blue() + (cb.blue() - ca.blue()) * t)).name()


def box_color(box: str) -> str:
    return _core_box_color(box, T["dim"])
