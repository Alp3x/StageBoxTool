#!/usr/bin/env python3
"""
Stage Box Manager
=================
Festival patch manager for live audio. One file holds a whole event: multiple days, a
schedule of bands/acts (each with its own complete patch), stage box labels, and the
changeover plan between consecutive bands. Channel counts, stage box count, sockets per
box and fixed-input sockets are all configurable (File > Show setup) and apply to every act.

Key pages: Schedule (drag acts on a timeline / calendar), Changeover (which cables to move
between two bands, by matching similar channel names), Event (details for client documents),
and the per-act Overview / Inputs / Outputs / Stage Boxes. Documents (PDF/print/TXT/CSV) can
be a full client-ready event document or a single act.

Also: patch lock (Ctrl+Shift+L), activity log (F9), snapshots with compare/restore (F7),
undo history (F6), quick patch from a socket (Ctrl+B), channel presets, templates,
CSV import/export, go-to-channel (Ctrl+G) and full screen (F11).

Share live (Ctrl+L): the app serves a web page on your network. Phones and other
computers open the link, enter the code and see / edit the same show in real time.

Runs on Windows, Linux and macOS.

    pip install PySide6            # required
    pip install segno              # optional: QR code in the share dialog
    python stagebox_manager.py [file.json]

Build a standalone app (optional):

    pip install pyinstaller
    pyinstaller --noconfirm --windowed --name "Stage Box Manager" stagebox_manager.py

Files saved by the previous (Tkinter) version open without conversion.
"""
from __future__ import annotations

from copy import deepcopy
import csv
import hmac
import html
import io
import json
import math
import os
import queue
import re
import secrets
import shutil
import socket
import sys
import tempfile
import threading
import time
import uuid
from datetime import date
from difflib import SequenceMatcher
from functools import wraps
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from PySide6.QtCore import (QAbstractTableModel, QPointF, QBuffer, QEvent, QIODevice, QItemSelection,
                            QItemSelectionModel, QSize, QTime, QUrl,
                            QMarginsF, QModelIndex, QObject, QPoint, QRectF, QSettings,
                            QSizeF, QStandardPaths, Qt, QThread, QTimer, Signal)
from PySide6.QtGui import (QAction, QBrush, QColor, QFont, QFontDatabase, QIcon, QImage, QKeySequence, QPen,
                           QPageLayout, QPageSize, QPainter, QPainterPath, QPalette, QPdfWriter, QPixmap, QTextDocument,
                           QUndoCommand, QUndoStack)
from PySide6.QtWidgets import (QAbstractItemDelegate, QAbstractItemView, QApplication,
                               QButtonGroup, QCheckBox, QComboBox, QCompleter, QDialog,
                               QDialogButtonBox, QFileDialog, QFormLayout, QFrame, QGridLayout, QHBoxLayout, QHeaderView,
                               QInputDialog, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QMainWindow, QMenu, QMessageBox,
                               QDoubleSpinBox, QPlainTextEdit, QProgressBar, QPushButton, QScrollArea, QSizePolicy, QSpinBox, QSplitter, QStackedWidget,
                               QStyledItemDelegate, QTableView, QTableWidget, QTableWidgetItem, QTabWidget, QTextBrowser, QTimeEdit, QToolButton,
                               QUndoView, QVBoxLayout, QWidget)

try:                                    # optional: artist rider PDF importer (rider_import.py + pdfplumber)
    import rider_import as RI
    if RI.pdfplumber is None:
        RI = None
except Exception:                       # noqa: BLE001
    RI = None

APP_NAME = "Stage Box Manager"
APP_VERSION = "3.2.0"          # major.minor.patch — bump on every release, add a CHANGELOG entry
CHANGELOG = [
    ("3.2.0", "Themes", ["24 themes in 12 popular families, each with a dark and a light version: Gruvbox, Catppuccin, Nord, Solarized, Tokyo Night, One, Dracula, Rosé Pine, GitHub, Everforest, Kanagawa, Ayu",
                         "Appearance dialog shows each family as a Dark | Light row",
                         "Ctrl+Shift+T switches between light and dark of the current theme",
                         "Old theme names in saved settings map to the closest new theme"]),
    ("3.1.1", "Notifications and top bar fix", [
        "Problems and messages moved into a notification bell with a badge (red = errors, yellow = warnings)",
        "Click the bell for the problem list (click one to jump to the channel) and recent messages",
        "Page tabs moved to their own row with an Area › Page breadcrumb: the top bar no longer overlaps "
        "on smaller windows",
        "Fixed the Inspector's problem list showing the wrong text"]),
    ("3.1.0", "Navigation and versions", [
        "Back / Forward through pages and acts (Alt+← / Alt+→, the ‹ › buttons)",
        "Previous / next act (Ctrl+PgUp / Ctrl+PgDn, the ◀ ▶ buttons by the act switcher)",
        "Ctrl+Tab jumps back to the last page; Alt+1/2/3 open Festival / Patch / Deliver",
        "Ctrl+1 … 9 follow the order the tabs appear in",
        "App version numbers, this changelog (Help › What's new) and the version on documents and saved files"]),
    ("3.0.0", "New layout", [
        "Workspace rail (Festival · Patch · Deliver) with page tabs in the top bar",
        "Inspector panel: edit the selected channel, or see the act summary and next changeover",
        "Ctrl+K search for channels, acts, pages and commands",
        "Status pills for problems, live sharing and lock; single-line status bar"]),
    ("2.2.0", "Rider import: tables and positions", [
        "Bordered tables with merged cells, SUBBOX patch column, POS column, desk local inputs",
        "Monitor desk position read from the plot; stage left / right follow the performer's view",
        "Better act names, plot labels matched across abbreviations"]),
    ("2.1.0", "Patch by position", [
        "Channels patch to the nearest stage box; boxes placed automatically in channel order",
        "Monitor desk on the plot: IEMs, wireless and nearby line sources go straight into it",
        "⚠ far-patch notes, IN/OUT sockets switched when needed"]),
    ("2.0.0", "Riders and the stage", [
        "Artist rider import (PDF, OCR, stage plots) built into the app",
        "Draggable stage plot, equipment list, line check, Group column, plots in PDFs"]),
    ("1.4.0", "Festival tools", [
        "Stage plot, stage colours, gear column, spare sockets, pinned channels",
        "Auto-schedule, compare acts, logos, festival revisions, collapsible sidebar"]),
    ("1.3.0", "Festivals", [
        "Days, multiple acts, schedule, changeover analysis with name matching, client documents"]),
    ("1.2.0", "Sharing and looks", [
        "Phone hotspot / Wi-Fi live link with QR code, 7 themes and a custom theme editor",
        ".exe / .dmg / Linux builds"]),
    ("1.1.0", "Live and configurable", [
        "Configurable channel and box counts, Overview page, live multi-device editing"]),
    ("1.0.0", "Rebuild", [
        "PySide6 rebuild of the original Tkinter tool: modern UI, undo, quality-of-life features"]),
]
ORG_NAME = "StageBoxManager"
FILE_FORMAT = "stagebox-festival"
FILE_VERSION = 4

# ─────────────────────────────────────────────────────────────────────────────
#  Constants
# ─────────────────────────────────────────────────────────────────────────────
DEFAULT_CFG = {"inputs": 52, "outputs": 24, "boxes": 7, "sockets": 12, "fixed": 8}
LIMITS = {"inputs": (1, 256), "outputs": (0, 256), "boxes": (1, 26), "sockets": (1, 64), "fixed": (0, 64)}
PAGE_SCHEDULE, PAGE_OVERVIEW, PAGE_IN, PAGE_OUT, PAGE_BOXES, PAGE_PLOT, PAGE_CHANGE, PAGE_EVENT, PAGE_LABELS = range(9)
PAGE_NAMES = ["Schedule", "Overview", "Inputs", "Outputs", "Stage Boxes", "Stage Plot", "Changeover", "Event", "Labels & Reports"]
NO_BOX = "---"
OUTPUT_TYPES = ["---", "Aux", "Auto-Tune IN", "Record", "Other"]

BOX_COLORS = ["#83a598", "#b8bb26", "#fabd2f", "#fe8019", "#fb4934", "#d3869b", "#8ec07c",
              "#458588", "#d79921", "#b16286", "#689d6a", "#cc7a3d"]

NAME_HINTS_IN = ["Kick In", "Kick Out", "Snare Top", "Snare Bottom", "Hi-Hat", "Tom 1", "Tom 2",
                 "Floor Tom", "OH L", "OH R", "Bass DI", "Bass Mic", "Guitar L", "Guitar R",
                 "Keys L", "Keys R", "Piano L", "Piano R", "Lead Vox", "Backing Vox 1",
                 "Backing Vox 2", "Acoustic DI", "Playback L", "Playback R", "Click", "Talkback"]
NAME_HINTS_OUT = ["Wedge 1", "Wedge 2", "Wedge 3", "Wedge 4", "IEM 1", "IEM 2", "IEM 3",
                  "Side Fill L", "Side Fill R", "Drum Fill", "Record L", "Record R", "Auto-Tune"]
PRESETS = {
    "in": {
        "Drum kit (8)": [("Kick", "Drums"), ("Snare Top", "Drums"), ("Snare Bottom", "Drums"), ("Hi-Hat", "Drums"),
                         ("Tom 1", "Drums"), ("Floor Tom", "Drums"), ("OH L", "Drums"), ("OH R", "Drums")],
        "Drum kit (12)": [("Kick In", "Drums"), ("Kick Out", "Drums"), ("Snare Top", "Drums"), ("Snare Bottom", "Drums"),
                          ("Hi-Hat", "Drums"), ("Tom 1", "Drums"), ("Tom 2", "Drums"), ("Floor Tom", "Drums"),
                          ("OH L", "Drums"), ("OH R", "Drums"), ("Ride", "Drums"), ("Room", "Drums")],
        "Rock band (8)": [("Bass DI", "Stage L"), ("Gtr L", "Stage L"), ("Gtr R", "Stage R"), ("Keys L", "Stage R"),
                          ("Keys R", "Stage R"), ("Lead Vox", "Center"), ("BV 1", "Center"), ("BV 2", "Center")],
        "Vocal group (6)": [(f"Vox {n}", "Center") for n in range(1, 7)],
        "Acoustic duo (4)": [("Acoustic DI", "Stage L"), ("Acoustic Mic", "Stage L"), ("Vox 1", "Center"), ("Vox 2", "Center")],
        "Playback & talkback (4)": [("Playback L", "FOH"), ("Playback R", "FOH"), ("Click", "FOH"), ("Talkback", "FOH")],
    },
    "out": {
        "Wedges (4)": [(f"Wedge {n}", "Stage", "Aux") for n in range(1, 5)],
        "In-ears (6)": [(f"IEM {n}", "Stage", "Aux") for n in range(1, 7)],
        "Side fills + drum fill (3)": [("Side Fill L", "Stage", "Aux"), ("Side Fill R", "Stage", "Aux"), ("Drum Fill", "Drums", "Aux")],
        "Record & mains (5)": [("Main L", "FOH", "Other"), ("Main R", "FOH", "Other"), ("Sub", "FOH", "Other"),
                               ("Record L", "FOH", "Record"), ("Record R", "FOH", "Record")],
    },
}
BUILTIN_TEMPLATES = {
    "Default · 52 in / 24 out / 7 boxes": dict(inputs=52, outputs=24, boxes=7, sockets=12, fixed=8),
    "Small club · 24 in / 12 out / 3 boxes": dict(inputs=24, outputs=12, boxes=3, sockets=12, fixed=8),
    "Theatre · 48 in / 24 out / 5 boxes": dict(inputs=48, outputs=24, boxes=5, sockets=12, fixed=8),
    "Festival stage · 64 in / 32 out / 8 boxes": dict(inputs=64, outputs=32, boxes=8, sockets=12, fixed=8),
}
MAX_SNAPSHOTS = 40
LOC_HINTS = ["Stage L", "Stage R", "Center", "Drums", "Riser", "Pit", "FOH", "Monitor World"]

IN_COLS = [("ch", "CH"), ("name", "Channel name"), ("box", "Box"), ("socket", "Socket"),
           ("dir", "Dir"), ("gear", "Mic / DI"), ("location", "Location"), ("note", "Note"), ("group", "Group")]
OUT_COLS = [("ch", "OUT"), ("name", "Output name"), ("type", "Type"), ("box", "Box"),
            ("socket", "Socket"), ("gear", "Gear"), ("location", "Location"), ("note", "Note")]
GEAR_HINTS = ["SM57", "SM58", "Beta 52", "Beta 91", "D112", "e604", "e904", "e906", "MD421", "KM184",
              "C414", "SM81", "Beta 98", "DI", "Active DI", "Radial DI", "Stereo DI", "XLR", "Condenser"]

# ─────────────────────────────────────────────────────────────────────────────
#  Themes  (five built-in looks + a user-editable custom theme)
# ─────────────────────────────────────────────────────────────────────────────
# Keys every theme must provide. "mode" is "dark" or "light" and controls a few
# contrast choices in the tables and the printed-report default.
THEME_KEYS = ("bg", "panel", "surface", "surface2", "border", "text", "dim", "accent",
              "accent2", "green", "yellow", "red", "purple", "ink", "sel", "mode")

THEMES = {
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


DEFAULT_THEME = "Gruvbox Dark"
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
    fs = _FONT_PT[0]
    return f"""
QWidget {{ color: {t['text']}; font-size: {fs}pt; }}
QMainWindow, QDialog {{ background: {t['bg']}; }}
QToolTip {{ background: {t['surface2']}; color: {t['text']}; border: 1px solid {t['border']}; padding: 4px; }}
QMenuBar {{ background: {t['panel']}; }}
QMenuBar::item {{ padding: 5px 10px; background: transparent; border-radius: 4px; }}
QMenuBar::item:selected {{ background: {t['surface2']}; }}
QMenu {{ background: {t['panel']}; border: 1px solid {t['border']}; padding: 4px; }}
QMenu::item {{ padding: 6px 24px 6px 14px; border-radius: 4px; }}
QMenu::item:selected {{ background: {t['sel']}; }}
QMenu::item:disabled {{ color: {t['dim']}; }}
QMenu::separator {{ height: 1px; background: {t['border']}; margin: 4px 8px; }}
#Sidebar {{ background: {t['panel']}; border-right: 1px solid {t['border']}; }}
#AppTitle {{ font-size: 14pt; font-weight: 700; color: {t['accent']}; }}
#Caption {{ color: {t['dim']}; font-size: 8pt; font-weight: 700; }}
#Stats {{ color: {t['dim']}; font-size: 9pt; }}
#PageTitle {{ font-size: 15pt; font-weight: 700; }}
#Dim {{ color: {t['dim']}; }}
QPushButton#Nav {{ text-align: left; padding: 9px 12px; border: none; border-radius: 8px;
                   background: transparent; color: {t['dim']}; font-weight: 600; }}
QPushButton#Nav:hover {{ background: {t['surface2']}; color: {t['text']}; }}
QPushButton#Nav:checked {{ background: {t['surface2']}; color: {t['accent']}; }}
QToolButton#NavHeader {{ text-align: left; padding: 4px 6px; border: none; background: transparent;
                         color: {t['dim']}; font-size: 8pt; font-weight: 700; }}
QToolButton#NavHeader:hover {{ color: {t['text']}; }}
QToolButton#Collapse {{ border: none; background: transparent; color: {t['dim']}; font-size: 15pt; padding: 2px 6px; }}
QToolButton#Collapse:hover {{ color: {t['accent']}; }}
QLineEdit {{ background: {t['surface']}; border: 1px solid {t['border']}; border-radius: 6px;
             padding: 5px 8px; selection-background-color: {t['accent']}; selection-color: {t['ink']}; }}
QLineEdit:focus {{ border-color: {t['accent']}; }}
QPushButton {{ background: {t['surface2']}; border: 1px solid {t['border']}; border-radius: 6px; padding: 5px 12px; }}
QPushButton:hover {{ border-color: {t['accent']}; }}
QPushButton:pressed {{ background: {t['sel']}; }}
QPushButton#Primary {{ background: {t['accent']}; color: {t['ink']}; border-color: {t['accent']}; font-weight: 700; }}
QPushButton#Flat {{ background: transparent; border: none; color: {t['dim']}; text-align: left; padding: 6px 8px; }}
QPushButton#Flat:hover {{ color: {t['text']}; background: {t['surface2']}; }}
QToolButton {{ background: transparent; border: none; border-radius: 6px; padding: 4px 8px; }}
QToolButton:hover {{ background: rgba(0,0,0,40); }}
QToolButton::menu-indicator {{ image: none; }}
QCheckBox {{ spacing: 7px; }}
QComboBox {{ background: {t['surface']}; border: 1px solid {t['border']}; border-radius: 6px; padding: 4px 8px; }}
QComboBox:focus {{ border-color: {t['accent']}; }}
QComboBox QAbstractItemView {{ background: {t['panel']}; border: 1px solid {t['border']};
                               selection-background-color: {t['sel']}; selection-color: {t['text']}; outline: 0; }}
QTableView {{ background: {t['surface']}; alternate-background-color: {t['panel']};
              border: 1px solid {t['border']}; border-radius: 8px; gridline-color: {t['border']};
              selection-background-color: {t['sel']}; selection-color: {t['text']}; }}
QTableView QLineEdit {{ border: 2px solid {t['accent']}; border-radius: 0; padding: 0 6px; margin: 0; }}
QTableView QComboBox {{ border: 2px solid {t['accent']}; border-radius: 0; padding: 0 6px; margin: 0; }}
QHeaderView::section {{ background: {t['panel']}; color: {t['dim']}; border: none;
                        border-bottom: 1px solid {t['border']}; padding: 7px 8px; font-weight: 700; }}
QTableCornerButton::section {{ background: {t['panel']}; border: none; }}
QScrollBar:vertical {{ background: transparent; width: 12px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {t['border']}; border-radius: 4px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: {t['dim']}; }}
QScrollBar:horizontal {{ background: transparent; height: 12px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: {t['border']}; border-radius: 4px; min-width: 30px; }}
QScrollBar::handle:horizontal:hover {{ background: {t['dim']}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QStatusBar {{ background: {t['panel']}; color: {t['dim']}; }}
QStatusBar::item {{ border: none; }}
QScrollArea {{ border: none; background: transparent; }}
#Canvas {{ background: transparent; }}
QTextBrowser {{ background: {t['surface']}; border: 1px solid {t['border']}; border-radius: 8px; padding: 6px; }}
QListWidget {{ background: {t['surface']}; border: 1px solid {t['border']}; border-radius: 8px; padding: 4px; outline: 0; }}
QListWidget::item {{ padding: 6px 8px; border-radius: 5px; }}
QListWidget::item:selected {{ background: {t['sel']}; color: {t['text']}; }}
#Card {{ background: {t['surface']}; border: 1px solid {t['border']}; border-radius: 10px; }}
#Rail {{ background: {t['bg']}; border-right: 1px solid {t['border']}; min-width: 78px; max-width: 78px; }}
#RailMark {{ background: {t['accent']}; color: {t['ink']}; font-weight: 800; font-size: 13pt;
            border-radius: 12px; min-height: 44px; max-height: 44px; margin: 0 9px; }}
QToolButton#RailBtn {{ background: transparent; border: none; border-radius: 12px; color: {t['dim']};
                      padding: 10px 2px; font-size: 8.5pt; font-weight: 600; min-width: 60px; }}
QToolButton#RailBtn:hover {{ background: {t['surface2']}; color: {t['text']}; }}
QToolButton#RailBtn:checked {{ background: {t['surface2']}; color: {t['accent']}; }}
QToolButton#RailBtnSmall {{ background: transparent; border: none; border-radius: 10px; color: {t['dim']};
                           padding: 6px 2px; font-size: 7.5pt; min-width: 60px; }}
QToolButton#RailBtnSmall:hover {{ background: {t['surface2']}; color: {t['text']}; }}
#TopBar {{ background: {t['panel']}; }}
#TabBar {{ background: {t['panel']}; border-bottom: 1px solid {t['border']}; }}
QComboBox#ActSwitch {{ font-weight: 700; font-size: 10.5pt; padding: 6px 12px; border-radius: 10px;
                      background: {t['surface2']}; border: 1px solid {t['border']}; }}
QLineEdit#ActName {{ background: {t['surface']}; border: 1px solid {t['border']}; border-radius: 8px; padding: 5px 8px; }}
QLineEdit#ActName:hover, QLineEdit#ActName:focus {{ border-color: {t['border']}; color: {t['text']};
                                                   background: {t['surface']}; }}
QPushButton#Tab {{ background: transparent; border: none; border-radius: 0; padding: 8px 12px 6px 12px;
                  color: {t['dim']}; font-weight: 600; border-bottom: 2px solid transparent; }}
QPushButton#Tab:hover {{ color: {t['text']}; }}
QPushButton#Tab:checked {{ color: {t['text']}; border-bottom: 2px solid {t['accent']}; }}
QPushButton#SearchBox {{ background: {t['surface']}; border: 1px solid {t['border']}; border-radius: 10px;
                        color: {t['dim']}; padding: 6px 14px; text-align: left; min-width: 150px; }}
#NotifyPanel {{ background: {t['panel']}; border: 1px solid {t['border']}; border-radius: 12px; }}
QPushButton#NotifyItem {{ background: transparent; border: none; text-align: left; padding: 5px 6px; border-radius: 6px; }}
QPushButton#NotifyItem:hover {{ background: {t['surface2']}; }}
QLabel#NotifyNew {{ font-weight: 700; }}
QPushButton#SearchBox:hover {{ border-color: {t['accent']}; color: {t['text']}; }}
QPushButton#Pill {{ background: transparent; border: 1px solid {t['border']}; border-radius: 13px;
                   padding: 4px 11px; color: {t['dim']}; font-weight: 600; }}
QPushButton#Pill:hover {{ background: {t['surface2']}; color: {t['text']}; }}
QToolButton#IconBtn {{ background: transparent; border: 1px solid {t['border']}; border-radius: 8px;
                      padding: 4px 8px; color: {t['dim']}; font-size: 11pt; }}
QToolButton#IconBtn:checked {{ color: {t['accent']}; border-color: {t['accent']}; }}
#Inspector {{ background: {t['panel']}; border-left: 1px solid {t['border']}; }}
#InspHead {{ font-size: 13pt; font-weight: 700; }}
#InspBody {{ font-size: 9.5pt; }}
QLineEdit#InspField {{ padding: 5px 8px; border-radius: 7px; }}
QPushButton#Chip {{ border-radius: 12px; padding: 4px 10px; font-size: 8.5pt; }}
QPushButton#Chip:checked {{ background: {t['accent']}; color: {t['ink']}; border-color: {t['accent']}; }}
QSplitter#Body::handle {{ background: {t['border']}; width: 1px; }}
#Status {{ color: {t['dim']}; padding: 0 10px; }}
QToolButton#NavArrow {{ background: transparent; border: none; color: {t['dim']}; font-size: 16pt; padding: 0 4px; }}
QToolButton#NavArrow:hover {{ color: {t['text']}; }}
QToolButton#NavArrow:disabled {{ color: {t['surface2']}; }}
QToolButton#ActStep {{ background: transparent; border: none; color: {t['dim']}; font-size: 8pt; padding: 4px; }}
QToolButton#ActStep:hover {{ color: {t['accent']}; }}
QToolButton#ActStep:disabled {{ color: {t['surface2']}; }}
QPushButton#VerBtn {{ background: transparent; border: none; color: {t['dim']}; padding: 0 10px; }}
QPushButton#VerBtn:hover {{ color: {t['accent']}; }}
QStatusBar {{ background: {t['bg']}; border-top: 1px solid {t['border']}; }}
#Palette {{ background: {t['panel']}; border: 1px solid {t['accent']}; border-radius: 14px; }}
QLineEdit#PaletteInput {{ font-size: 12pt; padding: 10px 12px; border-radius: 10px; }}
QListWidget#PaletteList {{ border: none; background: transparent; font-size: 10pt; }}
QListWidget#PaletteList::item {{ padding: 7px 10px; border-radius: 8px; }}
QListWidget#PaletteList::item:selected {{ background: {t['sel']}; color: {t['text']}; }}
"""


def set_css(widget: QWidget, css: str) -> None:
    """setStyleSheet only when it actually changed (keeps refreshes cheap)."""
    if widget.property("_css") != css:
        widget.setStyleSheet(css)
        widget.setProperty("_css", css)


def box_color(box: str) -> str:
    return BOX_COLORS[(ord(box) - 65) % len(BOX_COLORS)] if len(box) == 1 and "A" <= box <= "Z" else T["dim"]


def tag_of(kind: str) -> str:
    return "I" if kind == "in" else "O"


# ─────────────────────────────────────────────────────────────────────────────
#  Data model
# ─────────────────────────────────────────────────────────────────────────────
def blank_input() -> dict:
    return {"name": "", "box": NO_BOX, "socket": 0, "location": "", "gear": "", "note": ""}


def blank_output() -> dict:
    return {"name": "", "type": "---", "box": NO_BOX, "socket": 0, "location": "", "gear": "", "note": ""}


def default_box(letter: str, sockets: int) -> dict:
    return {"name": f"Box {letter}", "socket_mode": ["IN"] * sockets, "spare": []}


# Monitor desk ("monitor world") on the side of the stage. Channels closer to it than to any stage box
# can go straight into its local inputs; FOH talkback goes into the FOH desk.
DEFAULT_DESK = {"on": True, "pos": [0.0, 0.5], "iem": True, "rf": True}


def norm_desk(d) -> dict:
    out = dict(DEFAULT_DESK)
    if isinstance(d, dict):
        out["on"] = bool(d.get("on", True))
        out["iem"] = bool(d.get("iem", True))
        out["rf"] = bool(d.get("rf", True))
        p = d.get("pos")
        if isinstance(p, (list, tuple)) and len(p) == 2 and all(isinstance(v, (int, float)) for v in p):
            out["pos"] = [min(1.0, max(0.0, float(v))) for v in p]
    out["pos"] = list(out["pos"])
    return out


def copy_box(v: dict) -> dict:
    b = {"name": v["name"], "socket_mode": list(v["socket_mode"]), "spare": list(v.get("spare", []))}
    if v.get("pos"):
        b["pos"] = list(v["pos"])
    return b


# Where boxes sit on stage until you drag them (x across, y back -> front, 0..1):
# back centre (drum riser), back corners, mid sides, downstage, then fill-ins.
BOX_SPOTS = [(0.5, 0.08), (0.18, 0.2), (0.82, 0.2), (0.08, 0.55), (0.92, 0.55), (0.32, 0.9), (0.68, 0.9),
             (0.5, 0.5), (0.3, 0.45), (0.7, 0.45), (0.5, 0.95), (0.05, 0.92), (0.95, 0.92)]


def default_box_pos(index: int) -> list:
    if index < len(BOX_SPOTS):
        return list(BOX_SPOTS[index])
    k = index - len(BOX_SPOTS)
    return [round(0.1 + (k * 0.17) % 0.8, 3), round(0.3 + (k // 5) * 0.2 % 0.6, 3)]


def box_letters(n: int) -> list:
    return [chr(65 + i) for i in range(n)]


def clamp_cfg(cfg: dict) -> dict:
    out = {}
    for k, (lo, hi) in LIMITS.items():
        try:
            v = int(cfg.get(k, DEFAULT_CFG[k]))
        except (TypeError, ValueError):
            v = DEFAULT_CFG[k]
        out[k] = max(lo, min(hi, v))
    out["fixed"] = min(out["fixed"], out["sockets"])
    return out


def mutates(fn):
    """Marks a State method that changes patch data, so the used-socket cache is dropped."""
    @wraps(fn)
    def wrapper(self, *a, **k):
        self._used = None
        try:
            return fn(self, *a, **k)
        finally:
            self._used = None
    return wrapper


class State:
    """Pure data + patch logic. Whether a socket is used is always *derived* from the
    channel lists, so there is no second copy of that information to keep in sync."""

    def __init__(self, cfg: dict | None = None) -> None:
        self._used: dict | None = None
        self.cfg = clamp_cfg(cfg or DEFAULT_CFG)
        self.show_name = "Untitled Show"
        self.info = {"venue": "", "date": "", "engineer": ""}
        self.inputs = [blank_input() for _ in range(self.cfg["inputs"])]
        self.outputs = [blank_output() for _ in range(self.cfg["outputs"])]
        self.boxes = {b: default_box(b, self.cfg["sockets"]) for b in self.box_ids}
        self.desk = norm_desk(None)

    # ---- configuration ----
    @property
    def box_ids(self) -> list:
        return box_letters(self.cfg["boxes"])

    @property
    def n_sockets(self) -> int:
        return self.cfg["sockets"]

    @property
    def fixed_in(self) -> int:
        return self.cfg["fixed"]

    # ---- snapshots (used by undo/redo, autosave and the live view) ----
    def snapshot(self) -> dict:
        return {"show": self.show_name, "cfg": dict(self.cfg), "info": dict(self.info),
                "inputs": [dict(r) for r in self.inputs],
                "outputs": [dict(r) for r in self.outputs],
                "boxes": {k: copy_box(v) for k, v in self.boxes.items()}, "desk": norm_desk(self.desk)}

    @mutates
    def restore(self, snap: dict) -> None:
        self.show_name = snap["show"]
        self.cfg = dict(snap["cfg"])
        self.info = dict(snap.get("info") or {"venue": "", "date": "", "engineer": ""})
        self.inputs = [dict(r) for r in snap["inputs"]]
        self.outputs = [dict(r) for r in snap["outputs"]]
        self.boxes = {k: copy_box(v) for k, v in snap["boxes"].items()}
        self.desk = norm_desk(snap.get("desk"))

    # ---- file format (reads v1/v2 files from earlier versions as well) ----
    def to_json(self) -> dict:
        return {"format": FILE_FORMAT, "version": FILE_VERSION, "show_name": self.show_name,
                "config": self.cfg, "info": self.info, "inputs": self.inputs, "outputs": self.outputs, "boxes": self.boxes,
                "desk": self.desk}

    def load_json(self, d: dict) -> None:
        if not isinstance(d, dict):
            raise ValueError("Not a patch file")
        raw_boxes = d.get("boxes") if isinstance(d.get("boxes"), dict) else {}
        guess = {}
        if isinstance(d.get("inputs"), list) and d["inputs"]:
            guess["inputs"] = len(d["inputs"])
        if isinstance(d.get("outputs"), list):
            guess["outputs"] = len(d["outputs"])
        letters = [k for k in raw_boxes if isinstance(k, str) and len(k) == 1 and "A" <= k <= "Z"]
        if letters:
            guess["boxes"] = ord(max(letters)) - 64
            first = raw_boxes[max(letters)]
            if isinstance(first, dict) and isinstance(first.get("socket_mode"), list) and first["socket_mode"]:
                guess["sockets"] = len(first["socket_mode"])
        raw_cfg = d.get("config") if isinstance(d.get("config"), dict) else {}
        fresh = State({**DEFAULT_CFG, **guess, **raw_cfg})
        cfg = fresh.cfg
        fresh.show_name = str(d.get("show_name") or "Untitled Show")
        raw_info = d.get("info") if isinstance(d.get("info"), dict) else {}
        fresh.info = {k: str(raw_info.get(k, "") or "")[:80] for k in ("venue", "date", "engineer")}
        ids = fresh.box_ids

        def norm(raw, n, blank):
            out = []
            for i in range(n):
                row = blank()
                src = raw[i] if isinstance(raw, list) and i < len(raw) and isinstance(raw[i], dict) else {}
                for k in ("name", "location", "note", "gear"):
                    row[k] = str(src.get(k, "") or "")[:80]
                for k in ("group", "player"):            # optional, filled by the rider importer
                    if src.get(k):
                        row[k] = str(src[k])[:40]
                if src.get("lc") in ("ok", "bad"):           # line check result
                    row["lc"] = src["lc"]
                if src.get("direct") in ("MON", "FOH"):       # plugged straight into a desk, no stage box
                    row["direct"] = src["direct"]
                pos = src.get("pos")
                if isinstance(pos, (list, tuple)) and len(pos) == 2 and all(isinstance(v, (int, float)) for v in pos):
                    row["pos"] = [min(1.0, max(0.0, float(v))) for v in pos]
                if "type" in row:
                    row["type"] = src.get("type") if src.get("type") in OUTPUT_TYPES else "---"
                box = src.get("box", NO_BOX)
                try:
                    sock = int(src.get("socket", 0) or 0)
                except (TypeError, ValueError):
                    sock = 0
                if box not in ids:
                    box, sock = NO_BOX, 0
                elif not 1 <= sock <= cfg["sockets"]:
                    sock = 0
                row["box"], row["socket"] = box, sock
                out.append(row)
            return out

        fresh.inputs = norm(d.get("inputs"), cfg["inputs"], blank_input)
        fresh.outputs = norm(d.get("outputs"), cfg["outputs"], blank_output)
        S, F = cfg["sockets"], cfg["fixed"]
        for b in ids:
            rb = raw_boxes.get(b) if isinstance(raw_boxes.get(b), dict) else {}
            modes = list(rb.get("socket_mode") or [])
            modes = (modes + ["IN"] * S)[:S]
            modes = ["OUT" if m == "OUT" else "IN" for m in modes]
            modes[:F] = ["IN"] * F
            spare = [int(x) for x in (rb.get("spare") or []) if isinstance(x, (int, float)) and 1 <= int(x) <= S]
            fresh.boxes[b] = {"name": str(rb.get("name") or f"Box {b}"), "socket_mode": modes, "spare": sorted(set(spare))}
            bp = rb.get("pos")
            if isinstance(bp, (list, tuple)) and len(bp) == 2 and all(isinstance(v, (int, float)) for v in bp):
                fresh.boxes[b]["pos"] = [min(1.0, max(0.0, float(v))) for v in bp]
        fresh.desk = norm_desk(d.get("desk"))
        self.restore(fresh.snapshot())

    # ---- queries ----
    def rows(self, kind: str) -> list:
        return self.inputs if kind == "in" else self.outputs

    def mode(self, box: str, s: int) -> str:
        if box not in self.boxes or not 1 <= s <= self.n_sockets:
            return "IN"
        return self.boxes[box]["socket_mode"][s - 1]

    def invalidate(self) -> None:
        self._used = None

    def clone(self) -> "State":
        st = State()
        st.restore(self.snapshot())
        return st

    def used_map(self) -> dict:
        """(box, socket) -> (kind, index). Cached; treat the result as read-only (copy it to modify)."""
        if self._used is None:
            used: dict = {}
            for kind in ("in", "out"):
                for i, r in enumerate(self.rows(kind)):
                    if r["box"] != NO_BOX and r["socket"] > 0:
                        used.setdefault((r["box"], r["socket"]), (kind, i))
            self._used = used
        return self._used

    def is_spare(self, box: str, s: int) -> bool:
        return box in self.boxes and s in self.boxes[box].get("spare", [])

    @mutates
    def toggle_spare(self, box: str, s: int) -> None:
        if box not in self.boxes or not 1 <= s <= self.n_sockets:
            return
        sp = self.boxes[box].setdefault("spare", [])
        if s in sp:
            sp.remove(s)
        else:
            sp.append(s)
            sp.sort()

    def socket_free(self, kind: str, box: str, s: int, used: dict | None = None, me=None,
                    respect_spare: bool = True) -> bool:
        if box not in self.boxes or not 1 <= s <= self.n_sockets:
            return False
        if self.mode(box, s) != ("IN" if kind == "in" else "OUT"):
            return False
        if respect_spare and self.is_spare(box, s):
            return False
        owner = (used if used is not None else self.used_map()).get((box, s))
        return owner is None or owner == me

    def free_counts(self) -> tuple[int, int]:
        used = self.used_map()
        fi = fo = 0
        for b in self.box_ids:
            for s in range(1, self.n_sockets + 1):
                if (b, s) not in used:
                    if self.mode(b, s) == "IN":
                        fi += 1
                    else:
                        fo += 1
        return fi, fo

    def patched_count(self, kind: str) -> int:
        return sum(1 for r in self.rows(kind) if r["box"] != NO_BOX and r["socket"] > 0)

    def is_blank(self, kind: str, i: int) -> bool:
        blank = blank_input() if kind == "in" else blank_output()
        row = self.rows(kind)[i]
        return all(row.get(k) == v for k, v in blank.items())

    def issues(self) -> list:
        """[(level, kind, index, text)] with level 'error' or 'warn'."""
        res, seen = [], {}
        for kind in ("in", "out"):
            want = "IN" if kind == "in" else "OUT"
            names: dict = {}
            for i, r in enumerate(self.rows(kind)):
                label = f"{tag_of(kind)}{i + 1:02d} {r['name'] or '(unnamed)'}"
                nm = r["name"].strip().lower()
                if nm:
                    if nm in names:
                        res.append(("warn", kind, i, f"{label}: same name as {names[nm]}"))
                    else:
                        names[nm] = f"{tag_of(kind)}{i + 1:02d}"
                if r["box"] != NO_BOX and r["socket"] == 0:
                    res.append(("warn", kind, i, f"{label}: box {r['box']} selected but no socket"))
                if r["box"] != NO_BOX and r["socket"] > 0:
                    key = (r["box"], r["socket"])
                    if key in seen:
                        res.append(("error", kind, i,
                                    f"{label}: {key[0]} S{key[1]:02d} is already used by {seen[key]}"))
                    else:
                        seen[key] = label
                    if self.mode(*key) != want:
                        res.append(("error", kind, i,
                                    f"{label}: {key[0]} S{key[1]:02d} is set to {self.mode(*key)}"))
                    if not r["name"]:
                        res.append(("warn", kind, i, f"{label}: patched but has no name"))
        return res

    # ---- mutations (always called inside Doc.edit) ----
    @mutates
    def resize(self, cfg: dict) -> None:
        """Change channel / box / socket counts. Anything that no longer fits is dropped
        (channels) or unpatched (sockets that disappeared or changed direction)."""
        new = clamp_cfg(cfg)
        for key, n, blank in (("inputs", new["inputs"], blank_input), ("outputs", new["outputs"], blank_output)):
            lst = getattr(self, key)
            if len(lst) > n:
                del lst[n:]
            else:
                lst.extend(blank() for _ in range(n - len(lst)))
        ids = box_letters(new["boxes"])
        S, F = new["sockets"], new["fixed"]
        boxes = {}
        for b in ids:
            bd = self.boxes.get(b) or default_box(b, S)
            modes = (list(bd["socket_mode"]) + ["IN"] * S)[:S]
            modes[:F] = ["IN"] * F
            spare = [x for x in bd.get("spare", []) if x <= S]
            boxes[b] = {"name": bd["name"], "socket_mode": modes, "spare": sorted(set(spare))}
        self.boxes, self.cfg = boxes, new
        for kind in ("in", "out"):
            want = "IN" if kind == "in" else "OUT"
            for i, r in enumerate(self.rows(kind)):
                if r["box"] != NO_BOX and (r["box"] not in ids or r["socket"] > S
                                           or (r["socket"] > 0 and self.mode(r["box"], r["socket"]) != want)):
                    self.unpatch(kind, i)

    def resize_impact(self, cfg: dict) -> tuple[int, int]:
        """(channels with data that would be removed, patched channels that would be unpatched)."""
        new = clamp_cfg(cfg)
        lost = removed_patched = 0
        for kind, key in (("in", "inputs"), ("out", "outputs")):
            for i in range(new[key], len(self.rows(kind))):
                r = self.rows(kind)[i]
                if not self.is_blank(kind, i):
                    lost += 1
                if r["box"] != NO_BOX and r["socket"] > 0:
                    removed_patched += 1
        tmp = self.clone()
        before = tmp.patched_count("in") + tmp.patched_count("out")
        tmp.resize(new)
        after = tmp.patched_count("in") + tmp.patched_count("out")
        return lost, max(0, before - removed_patched - after)

    @mutates
    def set_field(self, kind: str, i: int, key: str, value) -> bool:
        row = self.rows(kind)[i]
        if key == "name" and not str(value).strip():
            for k in ("group", "player", "pos", "lc"):   # extras belong to the channel that was there
                row.pop(k, None)
        if key == "box":
            if value != NO_BOX and value not in self.boxes:
                return False
            row.pop("direct", None)
            row["box"] = value
            if value == NO_BOX:
                row["socket"] = 0
            elif row["socket"] and not self.socket_free(kind, value, row["socket"], me=(kind, i)):
                row["socket"] = 0
            return True
        if key == "socket":
            s = int(value)
            if s == 0:
                row["socket"] = 0
                return True
            if row["box"] == NO_BOX or not self.socket_free(kind, row["box"], s, me=(kind, i)):
                return False
            row["socket"] = s
            return True
        if key == "type":
            if value not in OUTPUT_TYPES:
                return False
            row["type"] = value
            return True
        row[key] = str(value)
        return True

    @mutates
    def patch(self, kind: str, i: int, box: str, s: int) -> None:
        row = self.rows(kind)[i]
        row.pop("direct", None)
        row["box"], row["socket"] = box, s

    @mutates
    def unpatch(self, kind: str, i: int) -> None:
        row = self.rows(kind)[i]
        row.pop("direct", None)
        row["box"], row["socket"] = NO_BOX, 0

    @mutates
    def patch_direct(self, kind: str, i: int, desk: str) -> None:
        row = self.rows(kind)[i]
        row["box"], row["socket"] = NO_BOX, 0
        row["direct"] = desk

    # ---- stage positions (for patching by where things are) ----
    FAR = 0.42                      # beyond this (in stage widths) a box counts as "far" from a source
    FAR_NOTE = re.compile(r"\s*(?:·\s*)?⚠ far patch[^·]*")
    DESK_NOTE = re.compile(r"\s*(?:·\s*)?↳ direct to [^·]*")
    DESK_REACH = 0.32               # a channel this close to the monitor desk may go straight into it
    FOH_RE = re.compile(r"\b(foh|front\s+of\s+house|frente|régie|regie)\b", re.I)
    MON_TB_RE = re.compile(r"\b(tb|talk\s?back)\b.*\b(mon|monitor\w*)\b|\b(mon|monitor\w*)\b.*\b(tb|talk\s?back)\b", re.I)
    IEM_RE = re.compile(r"\b(iem\d*|in[\s-]?ears?|psm\d*)\b", re.I)
    IEM_GEAR = re.compile(r"\b(g[234]|ew\s?\d*|psm\s?\d*|p\d+t|sr\s?\d{4}|beltpacks?)\b", re.I)

    def _desk_choice(self, kind: str, i: int, p, order: list, used: dict) -> str:
        """'FOH', 'MON' or '' — whether this channel should skip the stage boxes."""
        r = self.rows(kind)[i]
        text = f"{r['name']} {r.get('location', '')}"
        if kind == "in" and self.FOH_RE.search(text):
            return "FOH"                              # FOH talkback, FOH ambience feeds, playback at FOH…
        if not self.desk.get("on"):
            return ""
        if kind == "in" and self.MON_TB_RE.search(r["name"]):
            return "MON"
        if kind == "out" and self.desk.get("iem") and (self.IEM_RE.search(r["name"]) or
                                                        self.IEM_RE.search(r.get("gear", "")) or
                                                        self.IEM_GEAR.search(r.get("gear", ""))):
            return "MON"                              # IEM transmitters live in the racks at monitor world
        if kind == "in" and self.desk.get("rf") and (_WIRELESS.search(r.get("gear", "")) or _WIRELESS.search(r["name"])):
            return "MON"                              # so do wireless mic receivers, wherever the singer stands
        if p is None:
            return ""
        # only sources that really live at monitor world: playback rigs, talkback, wireless receivers,
        # line-level things — never a drum or amp mic
        gear = r.get("gear", "")
        movable = (r.get("group") in ("Playback", "Talkback")
                   or _WIRELESS.search(gear) or _WIRELESS.search(r["name"])
                   or (kind == "in" and re.fullmatch(r"\s*(xlr|line|jack|di)?\s*", gear, re.I) and r.get("group") in ("Other", "", None))
                   or kind == "out")
        if not movable:
            return ""
        d_desk = math.sqrt(self.stage_dist(p, self.desk["pos"]))
        if d_desk > self.DESK_REACH:
            return ""
        want = "IN" if kind == "in" else "OUT"
        best = None
        for b in order:                               # the box the channel would otherwise land in
            if any(self.socket_free(kind, b, x, used) for x in range(1, self.n_sockets + 1)) or \
                    any(self.mode(b, x) != want and (b, x) not in used for x in range(self.fixed_in + 1, self.n_sockets + 1)):
                best = b
                break
        d_box = math.sqrt(self.stage_dist(p, self.box_pos(best))) if best else 9
        return "MON" if d_desk + 0.06 < d_box else ""

    def box_pos(self, b: str) -> list:
        p = self.boxes[b].get("pos")
        if p:
            return list(p)
        auto = self.auto_box_positions()
        return list(auto.get(b) or default_box_pos(self.box_ids.index(b)))

    def box_is_auto(self, b: str) -> bool:
        return not self.boxes[b].get("pos")

    def auto_box_positions(self) -> dict:
        """Where unplaced boxes should go: at the centres of where the channels actually are.
        Channels are clustered (weighted k-means on their stage positions, k = boxes the act needs);
        a big group like a drum kit gets more than one box. Boxes you placed by hand stay put and
        their sockets count against the channels near them."""
        pts, orders = [], []
        for kind in ("in", "out"):
            for i, r in enumerate(self.rows(kind)):
                if r["name"]:
                    p = self.row_pos(kind, i)
                    if p:
                        pts.append(tuple(p))
                        orders.append(i if kind == "in" else 10000 + i)     # inputs first, in channel order
        free = [b for b in self.box_ids if not self.boxes[b].get("pos")]
        held: dict = {}                                 # channels already patched into a box (e.g. the rider's own patch)
        for kind in ("in", "out"):
            for i, r in enumerate(self.rows(kind)):
                if r["name"] and r["box"] in free and r["socket"] > 0 and not r.get("direct"):
                    p = self.row_pos(kind, i)
                    if p:
                        held.setdefault(r["box"], []).append(tuple(p))
        sig = (tuple(pts), tuple(free), tuple(tuple(self.boxes[b].get("pos") or ()) for b in self.box_ids),
               self.n_sockets, tuple(sorted((b, tuple(v)) for b, v in held.items())))
        cache = getattr(self, "_autobox", None)
        if cache and cache[0] == sig:
            return cache[1]
        out: dict = {}
        for b, ps in held.items():                       # a box that already holds channels sits among them
            out[b] = [round(sum(q[0] for q in ps) / len(ps), 3), round(sum(q[1] for q in ps) / len(ps), 3)]
        free = [b for b in free if b not in out]
        if pts and free:
            cap = max(1, int(self.n_sockets * 0.85))             # leave a little room in every box
            # channels already covered by hand-placed boxes
            fixed = [self.boxes[b]["pos"] for b in self.box_ids if self.boxes[b].get("pos")] + list(out.values())
            remaining = list(range(len(pts)))
            if fixed:
                load = {k: 0 for k in range(len(fixed))}
                rest = []
                for j in sorted(remaining, key=lambda j: min(self.stage_dist(pts[j], f) for f in fixed)):
                    k = min(range(len(fixed)), key=lambda k: self.stage_dist(pts[j], fixed[k]))
                    if load[k] < cap and math.sqrt(self.stage_dist(pts[j], fixed[k])) < self.FAR:
                        load[k] += 1
                    else:
                        rest.append(j)
                remaining = rest
            k = min(len(free), -(-len(remaining) // cap)) if remaining else 0
            clusters = self._kmeans([pts[j] for j in remaining], k) if k else []
            # letters follow channel order: the cluster holding the first channels (often the drums,
            # ch 1…) gets the first free letter, the next cluster by channel number the next one…
            clusters.sort(key=lambda c: min(orders[remaining[m]] for m in c[1]) if c[1] else 1e9)
            for b, (c, _members) in zip(free, clusters):
                out[b] = [round(c[0], 3), round(c[1], 3)]
            spare = [b for b in free if b not in out]
            taken = [tuple(v) for v in out.values()] + [tuple(f) for f in fixed]
            spots = [sp for sp in BOX_SPOTS if all(self.stage_dist(sp, t) > 0.02 for t in taken)]
            for b, sp in zip(spare, spots + [tuple(default_box_pos(len(BOX_SPOTS) + n)) for n in range(len(spare))]):
                out[b] = list(sp)
        self._autobox = (sig, out)
        return out

    def _kmeans(self, pts: list, k: int) -> list:
        """Deterministic capacity-aware k-means. -> [(centre, [member indices])]. Coincident centres
        (a 16-channel kit at one spot) are nudged apart so the boxes don't sit on top of each other."""
        uniq = sorted(set(pts))
        centres = [max(uniq, key=lambda u: pts.count(u))]
        while len(centres) < k:                                 # farthest-first, weighted by how busy a spot is
            cand = max(uniq, key=lambda u: min(self.stage_dist(u, c) for c in centres) * (1 + 0.15 * pts.count(u))
                       + (1e-9 if u not in centres else -1))
            centres.append(cand if cand not in centres else (cand[0] + 0.06, cand[1]))
        cap = max(1, -(-len(pts) // k))
        groups: list = [[] for _ in centres]
        for _ in range(12):
            groups = [[] for _ in centres]
            # capacity-aware assignment: nearest centre that still has room
            for j in sorted(range(len(pts)), key=lambda j: min(self.stage_dist(pts[j], c) for c in centres)):
                for c in sorted(range(len(centres)), key=lambda c: self.stage_dist(pts[j], centres[c])):
                    if len(groups[c]) < cap:
                        groups[c].append(j)
                        break
            new = [(sum(pts[j][0] for j in g) / len(g), sum(pts[j][1] for j in g) / len(g)) if g else c
                   for g, c in zip(groups, centres)]
            if new == centres:
                break
            centres = new
        placed: list = []
        out = []
        for c, g in zip(centres, groups):
            x, y = c
            n = 0
            while any(abs(x - px) < 0.05 and abs(y - py) < 0.05 for px, py in placed) and n < 8:
                x, y = x + (0.07 if n % 2 == 0 else -0.14), y + 0.03 * (n // 2)        # side by side
                n += 1
            x, y = min(0.97, max(0.03, x)), min(0.97, max(0.03, y))
            placed.append((x, y))
            out.append(((x, y), g))
        return out

    def row_pos(self, kind: str, i: int):
        """Where this channel's source is on stage: dragged/imported position, then Location, then group."""
        r = self.rows(kind)[i]
        if r.get("pos"):
            return list(r["pos"])
        if r.get("location"):
            x, y, label = zone_for(r["location"])
            if label != "Unplaced":
                return [x, y]
        g = r.get("group")
        if g:
            return list(GROUP_SPOTS.get(g, GROUP_SPOTS["Other"]))
        return None

    @staticmethod
    def stage_dist(a, b) -> float:
        return ((a[0] - b[0]) * 1.4) ** 2 + (a[1] - b[1]) ** 2           # stages are wider than deep

    NEAR_TIE = 0.08                 # boxes this much farther than the nearest still count as "equally close"
    NEAR_ABS = 0.25                 # …as long as they are this near the source at all

    def box_order(self, p) -> list:
        """Boxes to try for a source at p: every box about as close as the nearest one, in letter order
        (so A beats a G that is equally near), then the rest by distance."""
        d = {b: math.sqrt(self.stage_dist(p, self.box_pos(b))) for b in self.box_ids}
        best = min(d.values())
        close = [b for b in self.box_ids if d[b] <= best + self.NEAR_TIE and (d[b] <= self.NEAR_ABS or d[b] == best)]
        return close + sorted((b for b in self.box_ids if b not in close), key=d.get)

    def _switch_free_socket(self, kind: str, b: str, used: dict) -> int:
        """Turn the last free switchable socket of box b around (IN<->OUT) for this kind. -> socket or 0."""
        want = "IN" if kind == "in" else "OUT"
        for s_ in range(self.n_sockets, self.fixed_in, -1):
            if (b, s_) in used or self.is_spare(b, s_) or self.mode(b, s_) == want:
                continue
            self.boxes[b]["socket_mode"][s_ - 1] = want
            self.last_switched += 1
            return s_
        return 0

    @mutates
    def auto_patch(self, kind: str, rows: list, box: str | None = None, by_position: bool = True,
                   switch_sockets: bool = False, desk: bool = False) -> tuple[int, int]:
        """Patch rows to free sockets. With stage positions known, each channel goes to the nearest box
        that still has room; if it had to go to a box that is really farther away, the channel gets a
        "⚠ far patch" note. switch_sockets: a free switchable socket may be turned to OUT (or IN) when
        no box nearby has the right kind of socket left."""
        used = dict(self.used_map())
        done = missing = 0
        self.last_far = 0
        self.last_switched = 0
        self.last_direct = 0
        for i in sorted(rows):
            r = self.rows(kind)[i]
            if (r["box"] != NO_BOX and r["socket"] > 0) or r.get("direct"):
                continue
            p = self.row_pos(kind, i) if (by_position and not box) else None
            order = [box] if box else (self.box_order(p) if p else self.box_ids)
            r["note"] = self.DESK_NOTE.sub("", r.get("note", "")).strip(" ·")
            if desk and not box:
                dk = self._desk_choice(kind, i, p, order, used)
                if dk:
                    self.patch_direct(kind, i, dk)
                    label = "FOH desk" if dk == "FOH" else "monitor desk"
                    r["note"] = (self.FAR_NOTE.sub("", r["note"]).strip(" ·") + " · " if r["note"] else "") + \
                        f"↳ direct to {label} (local input)"
                    r["note"] = r["note"].strip(" ·")[:120]
                    self.last_direct += 1
                    done += 1
                    continue
            placed = None
            for b in order:
                for s_ in range(1, self.n_sockets + 1):
                    if self.socket_free(kind, b, s_, used):
                        self.patch(kind, i, b, s_)
                        used[(b, s_)] = (kind, i)
                        placed = b
                        break
                if placed:
                    break
                if switch_sockets and p and math.sqrt(self.stage_dist(p, self.box_pos(b))) <= self.FAR:
                    s_ = self._switch_free_socket(kind, b, used)    # nearby box, wrong socket type: flip one
                    if s_:
                        self.patch(kind, i, b, s_)
                        used[(b, s_)] = (kind, i)
                        placed = b
                        break
            if not placed and switch_sockets:                       # nothing near: any box with a free switchable socket
                for b in order:
                    s_ = self._switch_free_socket(kind, b, used)
                    if s_:
                        self.patch(kind, i, b, s_)
                        used[(b, s_)] = (kind, i)
                        placed = b
                        break
            note = self.FAR_NOTE.sub("", r.get("note", "")).strip(" ·")
            if placed and p:
                nearest = min(order, key=lambda b: self.stage_dist(p, self.box_pos(b)))
                d_placed = math.sqrt(self.stage_dist(p, self.box_pos(placed)))
                d_near = math.sqrt(self.stage_dist(p, self.box_pos(nearest)))
                # only flag a box that is really farther: overflowing into a box right beside it is fine
                if d_placed > self.FAR or (placed != nearest and d_placed - d_near > 0.15):
                    nearest_full = not any(self.socket_free(kind, nearest, x, used) for x in range(1, self.n_sockets + 1))
                    why = (f"nearest box {nearest} full" if placed != nearest and nearest_full else
                           f"nearest box {nearest}" if placed != nearest else "no box near this position")
                    note = (note + " · " if note else "") + f"⚠ far patch: box {placed}, {why}"
                    self.last_far += 1
            r["note"] = note[:120]
            done, missing = done + bool(placed), missing + (not placed)
        return done, missing

    def first_free(self, kind: str):
        used = self.used_map()
        for b in self.box_ids:
            for s in range(1, self.n_sockets + 1):
                if self.socket_free(kind, b, s, used):
                    return b, s
        return None

    @mutates
    def patch_sequence(self, kind: str, rows: list, box: str, start: int) -> tuple[int, int]:
        """Patch rows in order onto consecutive matching sockets starting at box/start,
        flowing on into the next box when one is full. Selected rows are re-patched."""
        for i in rows:
            self.unpatch(kind, i)
        ids, used = self.box_ids, dict(self.used_map())
        bi, s, done, missing = ids.index(box), start, 0, 0
        for i in rows:
            placed = False
            while bi < len(ids):
                if s > self.n_sockets:
                    bi, s = bi + 1, 1
                    continue
                if self.socket_free(kind, ids[bi], s, used):
                    self.patch(kind, i, ids[bi], s)
                    used[(ids[bi], s)] = (kind, i)
                    s += 1
                    placed = True
                    break
                s += 1
            done, missing = done + placed, missing + (not placed)
        return done, missing

    @mutates
    def move_rows(self, kind: str, rows: list, delta: int) -> list:
        lst, cur = self.rows(kind), set(rows)
        for r in (sorted(cur) if delta < 0 else sorted(cur, reverse=True)):
            t = r + delta
            if 0 <= t < len(lst) and t not in cur:
                lst[r], lst[t] = lst[t], lst[r]
                cur.discard(r)
                cur.add(t)
        return sorted(cur)

    @mutates
    def insert_row(self, kind: str, at: int) -> bool:
        if not self.is_blank(kind, len(self.rows(kind)) - 1):
            return False
        lst = self.rows(kind)
        lst.insert(at, blank_input() if kind == "in" else blank_output())
        lst.pop()
        return True

    @mutates
    def delete_rows(self, kind: str, rows: list) -> None:
        lst = self.rows(kind)
        for r in sorted(rows, reverse=True):
            lst.pop(r)
            lst.append(blank_input() if kind == "in" else blank_output())

    @mutates
    def toggle_mode(self, box: str, s: int) -> None:
        if s <= self.fixed_in or s > self.n_sockets or box not in self.boxes:
            return
        modes = self.boxes[box]["socket_mode"]
        modes[s - 1] = "OUT" if modes[s - 1] == "IN" else "IN"
        for kind in ("in", "out"):                       # a flipped socket can't keep its old channel
            for i, r in enumerate(self.rows(kind)):
                if r["box"] == box and r["socket"] == s and self.mode(box, s) != ("IN" if kind == "in" else "OUT"):
                    self.unpatch(kind, i)


# ─────────────────────────────────────────────────────────────────────────────
#  Document (state + undo stack + file path + validation cache)
# ─────────────────────────────────────────────────────────────────────────────
# ─────────────────────────────────────────────────────────────────────────────
#  Project model: event → days → acts (each act owns a complete patch)
# ─────────────────────────────────────────────────────────────────────────────
ACT_STATUSES = ["Planned", "Confirmed", "Tentative", "Cancelled"]
MAX_ACTS = 500
MAX_OPEN_MB = 50


def today_iso() -> str:
    return date.today().isoformat()


def valid_iso(s) -> bool:
    try:
        date.fromisoformat(str(s))
        return True
    except ValueError:
        return False


def fmt_date(iso: str, long: bool = False) -> str:
    try:
        d = date.fromisoformat(iso)
    except ValueError:
        return iso
    return d.strftime("%A %d %B %Y") if long else d.strftime("%a %d %b")


def parse_hm(s, default: int = 0) -> int:
    m = re.fullmatch(r"\s*(\d{1,2}):?(\d{2})\s*", str(s or ""))
    if not m:
        return default
    h, mi = int(m.group(1)), int(m.group(2))
    return h * 60 + mi if h < 48 and mi < 60 else default


def fmt_hm(minutes: int) -> str:
    minutes %= 1440
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def default_event() -> dict:
    return {"name": "Untitled event", "client": "", "venue": "", "address": "", "producer": "", "contact": "",
            "foh": "", "monitors": "", "loadin": "", "curfew": "", "prepared_by": "", "revision": "1.0",
            "notes": "", "stages": ["Main Stage"], "aliases": "", "co_base": 10, "co_per": 1.0, "logo": "",
            "stage_colors": {}, "pins": []}


STAGE_PALETTE = ["#83a598", "#fe8019", "#b8bb26", "#d3869b", "#8ec07c", "#fabd2f", "#458588", "#fb4934"]


def stage_color(ev: dict, stage: str) -> str:
    sc = ev.get("stage_colors") or {}
    if stage in sc:
        return sc[stage]
    stages = ev.get("stages") or ["Main Stage"]
    idx = stages.index(stage) if stage in stages else abs(hash(stage)) % len(STAGE_PALETTE)
    return STAGE_PALETTE[idx % len(STAGE_PALETTE)]


EVENT_TEXT_FIELDS = [("name", "Event name"), ("client", "Client"), ("venue", "Venue"), ("address", "Address"),
                     ("producer", "Production manager"), ("contact", "Contact (phone / e-mail)"),
                     ("foh", "FOH engineer"), ("monitors", "Monitor engineer"), ("loadin", "Load-in / soundcheck"),
                     ("curfew", "Curfew"), ("prepared_by", "Prepared by"), ("revision", "Revision")]


def normalize_event(raw) -> dict:
    ev = default_event()
    if isinstance(raw, dict):
        for k in ev:
            if k in raw and k not in ("stages", "co_base", "co_per"):
                ev[k] = str(raw[k] or "")[:20000 if k in ("logo", "notes", "aliases") else 200]
        stages = [str(x).strip()[:40] for x in (raw.get("stages") or []) if str(x).strip()]
        ev["stages"] = stages[:20] or ["Main Stage"]
        try:
            ev["co_base"] = max(0, min(240, int(float(raw.get("co_base", 10)))))
            ev["co_per"] = max(0.0, min(30.0, float(raw.get("co_per", 1.0))))
        except (TypeError, ValueError):
            pass
        sc = raw.get("stage_colors") if isinstance(raw.get("stage_colors"), dict) else {}
        ev["stage_colors"] = {str(k)[:40]: str(v).strip().lower() for k, v in sc.items()
                              if isinstance(v, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", str(v).strip())}
        pins = []
        for pin in (raw.get("pins") or []) if isinstance(raw.get("pins"), list) else []:
            if not isinstance(pin, dict):
                continue
            kind = "out" if str(pin.get("kind")) == "out" else "in"
            box = str(pin.get("box", ""))[:1]
            try:
                sock = int(pin.get("socket", 0))
            except (TypeError, ValueError):
                sock = 0
            name = str(pin.get("name", "") or "")[:80]
            if name and "A" <= box <= "Z" and sock > 0:
                pins.append({"kind": kind, "name": name, "box": box, "socket": sock})
        ev["pins"] = pins[:64]
    return ev


def normalize_days(raw) -> list:
    days = []
    for d in (raw or []) if isinstance(raw, list) else []:
        if isinstance(d, dict):
            days.append({"date": d["date"] if valid_iso(d.get("date")) else today_iso(),
                         "label": str(d.get("label", "") or "")[:60]})
    return days[:60] or [{"date": today_iso(), "label": ""}]


class Act:
    """One band / performance: schedule slot + its own complete patch (a State)."""
    FIELDS = ("name", "day", "stage", "start", "end", "status", "contact", "notes", "tech")

    def __init__(self, state: "State | None" = None, **kw) -> None:
        self.id = uuid.uuid4().hex[:8]
        self.state = state or State()
        self.day, self.stage, self.start, self.end = 0, "Main Stage", "18:00", "19:00"
        self.status, self.contact, self.notes, self.tech = "Planned", "", "", ""
        self.snapshots: list = []
        for k, v in kw.items():
            setattr(self, k, v)

    @property
    def name(self) -> str:
        return self.state.show_name

    @name.setter
    def name(self, v: str) -> None:
        self.state.show_name = v

    def meta(self) -> dict:
        return {k: getattr(self, k) for k in self.FIELDS}

    def set_meta(self, m: dict) -> None:
        for k, v in m.items():
            setattr(self, k, v)

    def span(self) -> tuple[int, int]:
        s = parse_hm(self.start, 18 * 60)
        e = parse_hm(self.end, s + 60)
        return s, (e if e > s else e + 1440)

    def to_json(self) -> dict:
        d = {k: getattr(self, k) for k in self.FIELDS if k != "name"}
        d["id"], d["snapshots"], d["patch"] = self.id, self.snapshots, self.state.to_json()
        return d

    @staticmethod
    def from_json(d: dict) -> "Act":
        st = State()
        st.load_json(d.get("patch") if isinstance(d.get("patch"), dict) else {})
        a = Act(state=st)
        if re.fullmatch(r"[0-9a-f]{4,16}", str(d.get("id", ""))):
            a.id = str(d["id"])
        try:
            a.day = max(0, int(d.get("day", 0)))
        except (TypeError, ValueError):
            a.day = 0
        a.stage = str(d.get("stage") or "Main Stage")[:40]
        a.start = fmt_hm(parse_hm(d.get("start"), 18 * 60))
        a.end = fmt_hm(parse_hm(d.get("end"), parse_hm(a.start) + 60))
        a.status = d.get("status") if d.get("status") in ACT_STATUSES else "Planned"
        a.contact, a.notes, a.tech = (str(d.get(k, "") or "")[:5000] for k in ("contact", "notes", "tech"))
        raw = d.get("snapshots")
        a.snapshots = [x for x in (raw or []) if isinstance(x, dict) and isinstance(x.get("data"), dict)][:MAX_SNAPSHOTS]
        return a


def parse_project(data) -> tuple:
    """-> (event, days, acts, current_act_id). Accepts festival files and old single-patch files."""
    if not isinstance(data, dict):
        raise ValueError("Not a patch file")
    if isinstance(data.get("acts"), list) and data["acts"]:
        ev, days = normalize_event(data.get("event")), normalize_days(data.get("days"))
        acts = [Act.from_json(a) for a in data["acts"][:MAX_ACTS] if isinstance(a, dict)] or [Act()]
        seen: set = set()
        for a in acts:
            while a.id in seen:
                a.id = uuid.uuid4().hex[:8]
            seen.add(a.id)
            a.day = min(a.day, len(days) - 1)
        return ev, days, acts, str(data.get("current") or "")
    st = State()
    st.load_json(data)
    ev = default_event()
    ev["name"] = st.show_name
    legacy_info = data.get("info") if isinstance(data.get("info"), dict) else {}
    ev["venue"] = str(legacy_info.get("venue", "") or "")[:200]
    ev["prepared_by"] = str(legacy_info.get("engineer", "") or "")[:200]
    act = Act(state=st)
    raw = data.get("snapshots")
    act.snapshots = [x for x in (raw or []) if isinstance(x, dict) and isinstance(x.get("data"), dict)][:MAX_SNAPSHOTS]
    iso = str(legacy_info.get("date", "") or "")
    return ev, [{"date": iso if valid_iso(iso) else today_iso(), "label": ""}], [act], act.id


class StateCommand(QUndoCommand):
    """Undo step for a change inside one act's patch."""

    def __init__(self, doc: "Doc", act_id: str, before: dict, after: dict, text: str, merge_id: int) -> None:
        super().__init__(text)
        self.doc, self.act_id, self.before, self.after, self._id = doc, act_id, before, after, merge_id
        self._first = True

    def id(self) -> int:
        return self._id

    def mergeWith(self, other: QUndoCommand) -> bool:
        if self._id == -1 or other.id() != self._id:
            return False
        self.after = other.after
        return True

    def undo(self) -> None:
        self.doc.restore_act(self.act_id, self.before)

    def redo(self) -> None:
        if self._first:            # change was already applied by Doc.edit
            self._first = False
            return
        self.doc.restore_act(self.act_id, self.after)


class MetaCommand(QUndoCommand):
    """Undo step for event info / days / schedule / adding or removing acts."""

    def __init__(self, doc: "Doc", before: dict, after: dict, text: str, merge_id: int) -> None:
        super().__init__(text)
        self.doc, self.before, self.after, self._id = doc, before, after, merge_id
        self._first = True

    def id(self) -> int:
        return self._id

    def mergeWith(self, other: QUndoCommand) -> bool:
        if self._id == -1 or other.id() != self._id:
            return False
        self.after = other.after
        return True

    def undo(self) -> None:
        self.doc.restore_meta(self.before)

    def redo(self) -> None:
        if self._first:
            self._first = False
            return
        self.doc.restore_meta(self.after)


def patch_str(r: dict) -> str:
    return f"{r['box']} S{r['socket']:02d}" if r["box"] != NO_BOX and r["socket"] > 0 else "—"


def diff_states(old: State, new: State, limit: int = 400) -> list:
    """Human-readable list of what differs between two shows."""
    out: list = []
    if old.show_name != new.show_name:
        out.append(f"Show name: “{old.show_name}” → “{new.show_name}”")
    if old.cfg != new.cfg:
        out.append("Setup: " + ", ".join(f"{k} {old.cfg[k]} → {new.cfg[k]}" for k in new.cfg if old.cfg.get(k) != new.cfg[k]))
    for b in sorted(set(old.boxes) | set(new.boxes)):
        ob, nb = old.boxes.get(b), new.boxes.get(b)
        if ob is None or nb is None:
            out.append(f"Box {b} {'added' if ob is None else 'removed'}")
            continue
        if ob["name"] != nb["name"]:
            out.append(f"Box {b} renamed: “{ob['name']}” → “{nb['name']}”")
        for s, (a, c) in enumerate(zip(ob["socket_mode"], nb["socket_mode"]), start=1):
            if a != c:
                out.append(f"Box {b} S{s:02d} switched {a} → {c}")
    for kind, label in (("in", "Input"), ("out", "Output")):
        o, n = old.rows(kind), new.rows(kind)
        for i in range(max(len(o), len(n))):
            tag = f"{tag_of(kind)}{i + 1:02d}"
            if i >= len(o):
                out.append(f"{tag} added ({n[i]['name'] or 'unnamed'})")
                continue
            if i >= len(n):
                out.append(f"{tag} removed ({o[i]['name'] or 'unnamed'})")
                continue
            a, c = o[i], n[i]
            parts = [f"{k} “{a.get(k, '')}” → “{c.get(k, '')}”" for k in ("name", "type", "location", "note")
                     if a.get(k, "") != c.get(k, "")]
            if patch_str(a) != patch_str(c):
                parts.append(f"patch {patch_str(a)} → {patch_str(c)}")
            if parts:
                out.append(f"{tag} {c['name'] or a['name'] or ''}: " + "; ".join(parts))
    if len(out) > limit:
        out = out[:limit] + [f"… and {len(out) - limit} more"]
    return out


# ─────────────────────────────────────────────────────────────────────────────
#  Name matching + changeover analysis
# ─────────────────────────────────────────────────────────────────────────────
# Each group lists words that mean the same source; the first entry is the canonical form.
ALIAS_GROUPS = [
    ["kick", "bd", "bass drum", "bassdrum", "kick drum", "kickdrum", "kik", "bombo"],
    ["snare", "snr", "sn", "caixa", "tarola"],
    ["hihat", "hi hat", "high hat", "hh", "hat", "hats", "choques", "pratos de choque"],
    ["floortom", "floor tom", "ftom", "fl tom", "floor", "timbalao de chao", "surdo"],
    ["tom", "toms", "timbalao", "timbal"],
    ["overhead", "oh", "over head", "overheads", "ohs"],
    ["ride", "ride cymbal"],
    ["bass", "bass guitar", "bass gtr", "bass git", "bs", "bgtr", "baixo", "bx", "bajo"],
    ["gtr", "guitar", "git", "guit", "gt", "electric guitar", "e gtr", "eg", "guitarra", "guit elect", "guitarra eletrica"],
    ["acgtr", "acoustic guitar", "acoustic gtr", "acoustic git", "ac gtr", "acoustic", "acou", "ac", "gac", "guit acust", "guitarra acustica"],
    ["keys", "keyboard", "keyboards", "kbd", "kb", "piano", "synth", "synthesizer", "keybd", "key", "teclas", "teclado", "sintetizador", "synt"],
    ["bv", "bvox", "bvx", "bgv", "backing vocal", "backing vocals", "backing vox", "back vocal", "back vocals",
     "backing", "harmony", "harmonies", "coro", "coros"],
    ["playback", "pb", "backing track", "backing tracks", "track", "tracks", "stems", "laptop", "bkt", "backtrack", "backtracks"],
    ["vox", "vocal", "vocals", "voc", "vx", "singer", "vocalist", "lead vocal", "lead vocals", "voz", "vozes"],
    ["click", "metronome", "clk", "metronomo"],
    ["talkback", "talk back", "tb"],
    ["di", "d i", "direct", "direct box"],
    ["bottom", "bot", "bttm"],
    ["sax", "saxophone"], ["trumpet", "trpt", "tpt"], ["trombone", "tbn"], ["violin", "vln"],
    ["perc", "percussion", "congas", "conga"],
    ["wedge", "monitor", "mon", "foldback"],
    ["iem", "in ear", "inear", "in ears", "ear"],
    ["fx", "effects"],
    ["l", "left", "esq", "esquerda"], ["r", "right", "dir", "direita"],
]
SIM_STOP = {"mic", "microphone", "channel", "ch", "input", "the", "a", "and", "feed", "line"}
SIM_VARIANTS = {"in", "out", "top", "bottom", "di", "amp", "lead", "low", "high", "mid", "inside", "outside"}
SIM_SIDES = {"l", "r"}


class Similarity:
    """Decides whether two channel names describe the same source ("Kick" ≈ "BD" ≈ "Bass Drum",
    "Gtr L" ≈ "Guitar Left"), tolerating typos. Extra equivalent words can be supplied as text,
    one comma-separated group per line."""

    def __init__(self, alias_text: str = "") -> None:
        self.key = alias_text
        self._tok: dict = {}
        self._score: dict = {}
        groups = [list(g) for g in ALIAS_GROUPS]
        for line in (alias_text or "").splitlines():
            items = [x.strip() for x in line.split(",") if x.strip()]
            if len(items) >= 2:
                groups.append(items)
        words: dict = {}
        phrases: dict = {}
        for g in groups:
            canon = self._basic(g[0]).replace(" ", "")
            if not canon:
                continue
            for item in g:
                b = self._basic(item)
                if b:
                    (phrases if " " in b else words)[b] = canon
            words.setdefault(canon, canon)
        self._words = words
        self._phrases = sorted(phrases.items(), key=lambda kv: -len(kv[0]))

    @staticmethod
    def _basic(text: str) -> str:
        t = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", str(text))
        t = t.lower()
        t = re.sub(r"(?<=[a-z])(?=[0-9])|(?<=[0-9])(?=[a-z])", " ", t)
        return re.sub(r"[^a-z0-9]+", " ", t).strip()

    def tokens(self, name: str) -> tuple:
        got = self._tok.get(name)
        if got is not None:
            return got
        t = " " + self._basic(name) + " "
        for phrase, canon in self._phrases:
            t = re.sub(rf"(?<!\S){re.escape(phrase)}(?!\S)", canon, t)
        out = []
        for w in t.split():
            w = self._words.get(w, w)
            if w.isdigit():
                w = str(int(w))
            if w not in SIM_STOP:
                out.append(w)
        res = tuple(out)
        self._tok[name] = res
        return res

    @staticmethod
    def _teq(x: str, y: str) -> bool:
        return x == y or (min(len(x), len(y)) >= 4 and SequenceMatcher(None, x, y).ratio() >= 0.82)

    def score(self, a: str, b: str) -> float:
        """0..1: 1 = same source, ~0.9 = same source with extra detail ("Kick" / "Kick In"),
        0.5 = same instrument but different detail ("Kick In" / "Kick Out"), 0 = unrelated."""
        ta, tb = self.tokens(a), self.tokens(b)
        if not ta or not tb:
            return 0.0
        if ta == tb:
            return 1.0
        key = (ta, tb) if ta <= tb else (tb, ta)
        got = self._score.get(key)
        if got is not None:
            return got
        sa, sb = set(ta), set(tb)

        def cats(s: set) -> tuple:
            nums = {t for t in s if t.isdigit()}
            sides = s & SIM_SIDES
            var = s & SIM_VARIANTS
            return nums, sides, var, s - nums - sides - var

        ca, cb = cats(sa), cats(sb)
        left, inter = list(cb[3]), 0
        for t in ca[3]:
            for j, u in enumerate(left):
                if self._teq(t, u):
                    inter += 1
                    del left[j]
                    break
        union = len(ca[3]) + len(cb[3]) - inter
        base = inter / union if union else 0.0
        conflict, extra = False, False
        for x, y in zip(ca[:3], cb[:3]):
            if x and y and x != y:
                conflict = True
            elif bool(x) != bool(y):
                extra = True
        if base >= 0.999:
            score = 0.9 if extra else 1.0
        else:
            seq = SequenceMatcher(None, " ".join(ta), " ".join(tb)).ratio()
            score = max(base * 0.8, seq * 0.85)
        if conflict:
            score = min(score, 0.5)
        self._score[key] = score
        return score


def _lbl(st: "State", owner) -> str:
    kind, i = owner
    return f"{tag_of(kind)}{i + 1:02d} {st.rows(kind)[i]['name'] or '(unnamed)'}"


def analyse_changeover(a: "State", b: "State", sim: Similarity, thr: float = 0.75,
                       co_base: float = 10, co_per: float = 1.0) -> dict:
    """What has to happen at the stage boxes to go from patch `a` to patch `b`."""
    ua, ub = a.used_map(), b.used_map()
    ids = sorted(set(a.boxes) | set(b.boxes))
    nsock = max(a.n_sockets, b.n_sockets)
    a_items = [(k, o, a.rows(o[0])[o[1]]["name"]) for k, o in ua.items()]
    b_items = [(k, o, b.rows(o[0])[o[1]]["name"]) for k, o in ub.items()]

    def best(name: str, kind: str, items: list, skip_key):
        top = None
        for k, o, nm in items:
            if k == skip_key or o[0] != kind:
                continue
            sc = sim.score(name, nm)
            if sc >= thr and (top is None or sc > top[0]):
                top = (sc, k)
        return top

    rows, counts = [], {"keep": 0, "change": 0, "plug": 0, "unplug": 0, "switch": 0}
    for bx in ids:
        for s in range(1, nsock + 1):
            key = (bx, s)
            oa, ob = ua.get(key), ub.get(key)
            ma = a.mode(bx, s) if bx in a.boxes and s <= a.n_sockets else None
            mb = b.mode(bx, s) if bx in b.boxes and s <= b.n_sockets else None
            sw = f"{ma} → {mb}" if (ma and mb and ma != mb and (oa or ob)) else ""
            if not oa and not ob:
                continue
            ra = a.rows(oa[0])[oa[1]] if oa else None
            rb = b.rows(ob[0])[ob[1]] if ob else None
            score, note = 0.0, ""
            if oa and ob:
                score = sim.score(ra["name"], rb["name"]) if oa[0] == ob[0] else 0.0
                if score >= thr:
                    action = "keep"
                    if ra["name"].strip().lower() != rb["name"].strip().lower():
                        note = "same source, relabel"
                else:
                    action = "change"
                    if score >= 0.5:
                        note = f"similar but not identical ({int(score * 100)}%)"
            elif oa:
                action = "unplug"
                if mb is None:
                    note = "socket not available in next act's setup"
            else:
                action = "plug"
            if action != "keep":
                if oa:
                    h = best(ra["name"], oa[0], b_items, key)
                    if h:
                        note = (note + "; " if note else "") + f"“{ra['name']}” continues at {h[1][0]} S{h[1][1]:02d} in the next act"
                if ob:
                    h = best(rb["name"], ob[0], a_items, key)
                    if h:
                        note = (note + "; " if note else "") + f"same source was at {h[1][0]} S{h[1][1]:02d} in the previous act"
            counts[action] += 1
            counts["switch"] += bool(sw)
            rows.append({"box": bx, "socket": s, "action": action, "switch": sw,
                         "from": _lbl(a, oa) if oa else "", "to": _lbl(b, ob) if ob else "",
                         "kind": (ob or oa)[0], "score": score, "note": note})
    needed = counts["change"] + counts["plug"] + counts["unplug"]
    return {"rows": rows, "counts": counts, "needed": needed, "estimate": round(co_base + co_per * needed)}


def align_to_previous(prev: "State", nxt: "State", sim: Similarity, thr: float = 0.75) -> dict:
    """Re-patch `nxt` so sources that also exist in `prev` sit on the same sockets, and new sources
    reuse sockets that `prev` no longer needs. Mutates `nxt` (call it inside Doc.edit)."""
    prev_used = prev.used_map()
    chans = [(k, i) for k in ("in", "out") for i, r in enumerate(nxt.rows(k)) if r["box"] != NO_BOX and r["socket"] > 0]
    orig = {(k, i): (nxt.rows(k)[i]["box"], nxt.rows(k)[i]["socket"]) for k, i in chans}
    for k, i in chans:
        nxt.unpatch(k, i)
    edges = []
    for k, i in chans:
        name = nxt.rows(k)[i]["name"]
        for (bx, s), (pk, pi) in prev_used.items():
            if pk != k or bx not in nxt.boxes or s > nxt.n_sockets:
                continue
            sc = sim.score(name, prev.rows(pk)[pi]["name"])
            if sc >= thr:
                edges.append((sc + (0.001 if orig[(k, i)] == (bx, s) else 0.0), k, i, bx, s))
    edges.sort(reverse=True)
    done_ch: set = set()
    taken: set = set()
    for _sc, k, i, bx, s in edges:
        if (k, i) in done_ch or (bx, s) in taken:
            continue
        want = "IN" if k == "in" else "OUT"
        if nxt.mode(bx, s) != want:
            if s <= nxt.fixed_in:
                continue
            nxt.boxes[bx]["socket_mode"][s - 1] = want
        nxt.patch(k, i, bx, s)
        done_ch.add((k, i))
        taken.add((bx, s))
    used = dict(nxt.used_map())
    unplaced = 0
    for k, i in chans:
        if (k, i) in done_ch:
            continue
        want = "IN" if k == "in" else "OUT"
        cand = [(bx, s) for bx in nxt.box_ids for s in range(1, nxt.n_sockets + 1) if nxt.socket_free(k, bx, s, used)]
        cand.sort(key=lambda c: (0 if c in prev_used else (1 if c == orig[(k, i)] else 2), nxt.box_ids.index(c[0]), c[1]))
        if not cand:                                            # last resort: flip an unused switchable socket
            for bx in nxt.box_ids:
                for s in range(nxt.fixed_in + 1, nxt.n_sockets + 1):
                    if (bx, s) not in used and nxt.mode(bx, s) != want:
                        nxt.boxes[bx]["socket_mode"][s - 1] = want
                        cand = [(bx, s)]
                        break
                if cand:
                    break
        if cand:
            bx, s = cand[0]
            nxt.patch(k, i, bx, s)
            used[(bx, s)] = (k, i)
        else:
            unplaced += 1
    nxt.invalidate()
    final = nxt.used_map()
    for bx in set(nxt.boxes) & set(prev.boxes):                 # unused switchable sockets: copy the previous mode
        for s in range(nxt.fixed_in + 1, min(nxt.n_sockets, prev.n_sockets) + 1):
            if (bx, s) not in final:
                nxt.boxes[bx]["socket_mode"][s - 1] = prev.mode(bx, s)
    return {"placed": len(chans) - unplaced, "unplaced": unplaced}


class Doc(QObject):
    changed = Signal()
    dirtyChanged = Signal()
    lockChanged = Signal()
    blocked = Signal()
    activityAdded = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.ev = default_event()
        self.days = [{"date": today_iso(), "label": ""}]
        self.acts = [Act()]
        self.cur = 0
        self.path: str | None = None
        self.stack = QUndoStack(self)
        self.stack.cleanChanged.connect(self._on_clean_changed)
        self.issues: list = []
        self.problem_map: dict = {}
        self.rev = 0
        self.locked = False
        self.activity: list = []          # [(timestamp, who, text)]
        self.revisions: list = []         # festival-wide revision history
        self._sim = None
        self._recompute()

    # ---- current act ----
    @property
    def act(self) -> Act:
        return self.acts[self.cur]

    @property
    def state(self) -> "State":
        return self.acts[self.cur].state

    @property
    def snapshots(self) -> list:
        return self.act.snapshots

    def act_by_id(self, aid) -> Act | None:
        return next((a for a in self.acts if a.id == aid), None)

    def sorted_acts(self) -> list:
        return sorted(self.acts, key=lambda a: (a.day, parse_hm(a.start), a.stage, a.name.lower()))

    def select_act(self, ident) -> None:
        idx = ident if isinstance(ident, int) else next((i for i, a in enumerate(self.acts) if a.id == ident), -1)
        if 0 <= idx < len(self.acts) and idx != self.cur:
            self.cur = idx
            self.notify()

    def day_label(self, i: int) -> str:
        d = self.days[min(max(i, 0), len(self.days) - 1)]
        return fmt_date(d["date"]) + (f" · {d['label']}" if d["label"] else "")

    def similarity(self) -> "Similarity":
        key = self.ev.get("aliases", "")
        if self._sim is None or self._sim.key != key:
            self._sim = Similarity(key)
        return self._sim

    def _on_clean_changed(self, _clean: bool) -> None:
        self.dirtyChanged.emit()

    @property
    def dirty(self) -> bool:
        return not self.stack.isClean()

    def mark_dirty(self) -> None:
        self.stack.resetClean()
        self.dirtyChanged.emit()

    def _recompute(self) -> None:
        self.issues = self.state.issues()
        pm: dict = {}
        for lvl, kind, i, _t in self.issues:
            if pm.get((kind, i)) != "error":
                pm[(kind, i)] = lvl
        self.problem_map = pm

    def notify(self) -> None:
        self.rev += 1
        self._recompute()
        self.changed.emit()

    # ---- lock / activity log ----
    def set_locked(self, value: bool) -> None:
        if value != self.locked:
            self.locked = value
            self.log("Host", "locked the patch" if value else "unlocked the patch")
            self.lockChanged.emit()

    def log(self, who: str, text: str) -> None:
        self.activity.append((time.time(), who, text))
        del self.activity[:-1000]
        self.activityAdded.emit()

    # ---- editing one act's patch ----
    def edit(self, text: str, mutator, merge=None, who: str = "Host", log: bool = True, act_id: str | None = None) -> bool:
        if self.locked:
            self.blocked.emit()
            return False
        act = self.act_by_id(act_id) if act_id else self.act
        if act is None:
            return False
        st = act.state
        before = st.snapshot()
        mutator(st)
        st.invalidate()
        after = st.snapshot()
        if before == after:
            return False
        mid = (hash((act.id, merge)) & 0x7FFFFFFF) if merge is not None else -1
        self.stack.push(StateCommand(self, act.id, before, after, text, mid))
        if log:
            self.log(who, text[:1].upper() + text[1:])
        self.notify()
        return True

    def restore_act(self, act_id: str, snap: dict) -> None:
        act = self.act_by_id(act_id)
        if act is None:
            return
        act.state.restore(snap)
        self.cur = self.acts.index(act)
        self.notify()

    def restore(self, snap: dict) -> None:
        self.restore_act(self.act.id, snap)

    # ---- editing the project (event info, days, schedule, acts) ----
    def meta_snapshot(self) -> dict:
        ev = dict(self.ev)
        ev["stages"] = list(ev["stages"])
        return {"event": ev, "days": [dict(d) for d in self.days],
                "acts": [(a, a.meta()) for a in self.acts], "cur": self.act.id}

    def restore_meta(self, snap: dict) -> None:
        self.ev = dict(snap["event"])
        self.ev["stages"] = list(self.ev["stages"])
        self.days = [dict(d) for d in snap["days"]]
        self.acts = [a for a, _m in snap["acts"]]
        for a, m in snap["acts"]:
            a.set_meta(m)
        self.cur = next((i for i, a in enumerate(self.acts) if a.id == snap["cur"]), min(self.cur, len(self.acts) - 1))
        self.notify()

    def edit_project(self, text: str, mutator, merge=None, who: str = "Host", log: bool = True) -> bool:
        if self.locked:
            self.blocked.emit()
            return False
        before = self.meta_snapshot()
        mutator(self)
        after = self.meta_snapshot()
        if before == after:
            return False
        mid = (hash(("meta", merge)) & 0x7FFFFFFF) if merge is not None else -1
        self.stack.push(MetaCommand(self, before, after, text, mid))
        if log:
            self.log(who, text[:1].upper() + text[1:])
        self.notify()
        return True

    def add_act(self, fields: dict, state: "State | None" = None) -> str | None:
        if len(self.acts) >= MAX_ACTS:
            return None
        new = Act(state=state if state is not None else State(self.state.cfg))
        new.state.show_name = "New act"
        new.set_meta(fields)
        self.edit_project(f"add act “{new.name}”", lambda d: d.acts.append(new))
        return new.id if new in self.acts else None

    def update_act(self, aid: str, fields: dict, merge=None, text: str | None = None) -> bool:
        a = self.act_by_id(aid)
        if a is None:
            return False
        return self.edit_project(text or f"edit act “{a.name}”", lambda d: a.set_meta(fields), merge)

    def duplicate_act(self, aid: str) -> str | None:
        a = self.act_by_id(aid)
        if a is None or len(self.acts) >= MAX_ACTS:
            return None
        st = State()
        st.restore(a.state.snapshot())
        new = Act(state=st)
        new.set_meta(a.meta())
        new.state.show_name = f"{a.name} (copy)"
        s, e = a.span()
        new.start, new.end = fmt_hm(e + 30), fmt_hm(e + 30 + (e - s))
        self.edit_project(f"duplicate act “{a.name}”", lambda d: d.acts.insert(d.acts.index(a) + 1, new))
        return new.id

    def delete_act(self, aid: str) -> bool:
        a = self.act_by_id(aid)
        if a is None or len(self.acts) <= 1:
            return False
        return self.edit_project(f"delete act “{a.name}”", lambda d: d.acts.remove(a))

    # ---- files ----
    def file_data(self) -> dict:
        return {"format": FILE_FORMAT, "version": FILE_VERSION, "app_version": APP_VERSION, "event": self.ev, "days": self.days,
                "current": self.act.id, "acts": [a.to_json() for a in self.acts], "revisions": self.revisions}

    def load(self, data: dict, path: str | None, dirty: bool = False) -> None:
        self.ev, self.days, self.acts, cur_id = parse_project(data)
        self.cur = next((i for i, a in enumerate(self.acts) if a.id == cur_id), 0)
        raw = data.get("revisions") if isinstance(data, dict) else None
        self.revisions = [r for r in (raw or []) if isinstance(r, dict) and isinstance(r.get("data"), dict)][:MAX_SNAPSHOTS]
        self.activity.clear()
        self.path = path
        self.stack.clear()
        if dirty:
            self.stack.resetClean()
        else:
            self.stack.setClean()
        self.notify()
        self.dirtyChanged.emit()
        self.activityAdded.emit()

    def new(self, cfg: dict | None = None) -> None:
        a = Act(state=State(cfg))
        self.load({"acts": [a.to_json()], "event": default_event(), "days": [{"date": today_iso(), "label": ""}],
                   "current": a.id}, None)

    def mark_saved(self, path: str) -> None:
        self.path = path
        self.stack.setClean()
        self.dirtyChanged.emit()

    # ---- snapshots (of the current act's patch) ----
    def add_snapshot(self, name: str) -> None:
        self.snapshots.insert(0, {"name": name, "time": time.strftime("%Y-%m-%d %H:%M:%S"),
                                  "data": deepcopy(self.state.to_json())})
        del self.snapshots[MAX_SNAPSHOTS:]
        self.mark_dirty()
        self.log("Host", f"saved snapshot “{name}”")

    def delete_snapshot(self, index: int) -> None:
        if 0 <= index < len(self.snapshots):
            self.snapshots.pop(index)
            self.mark_dirty()

    def snapshot_state(self, index: int) -> "State":
        st = State()
        st.load_json(self.snapshots[index]["data"])
        return st

    # ---- festival-wide revision history ----
    def add_revision(self, name: str) -> None:
        data = {k: v for k, v in self.file_data().items() if k != "revisions"}
        self.revisions.insert(0, {"name": name, "time": time.strftime("%Y-%m-%d %H:%M:%S"), "data": data})
        del self.revisions[MAX_SNAPSHOTS:]
        self.mark_dirty()
        self.log("Host", f"saved revision “{name}”")

    def delete_revision(self, index: int) -> None:
        if 0 <= index < len(self.revisions):
            self.revisions.pop(index)
            self.mark_dirty()

    def restore_revision(self, index: int) -> None:
        if not 0 <= index < len(self.revisions):
            return
        self.add_revision("Before restore")
        data = deepcopy(self.revisions[index]["data"])
        revs = self.revisions
        self.load(data, self.path, dirty=True)
        self.revisions = revs

    # ---- pins: channels locked to the same socket across every act ----
    def apply_pins(self) -> int:
        pins = self.ev.get("pins") or []
        if not pins:
            return 0

        def mut_project(d: "Doc") -> None:
            for a in d.acts:
                st = a.state
                for pin in pins:
                    if pin["box"] not in st.boxes or not 1 <= pin["socket"] <= st.n_sockets:
                        continue
                    kind = pin["kind"]
                    want = "IN" if kind == "in" else "OUT"
                    bx, sk = pin["box"], pin["socket"]
                    if sk > st.fixed_in and st.mode(bx, sk) != want:
                        st.boxes[bx]["socket_mode"][sk - 1] = want
                    # free whoever holds the socket
                    owner = st.used_map().get((bx, sk))
                    if owner and owner[0] == kind:
                        st.rows(kind)[owner[1]]["box"], st.rows(kind)[owner[1]]["socket"] = NO_BOX, 0
                    # find a channel with the pinned name, else first empty, and patch it
                    idx = next((i for i, r in enumerate(st.rows(kind))
                                if r["name"].strip().lower() == pin["name"].strip().lower()), None)
                    if idx is None:
                        idx = next((i for i, r in enumerate(st.rows(kind)) if not r["name"]
                                    and r["box"] == NO_BOX), None)
                    if idx is not None:
                        r = st.rows(kind)[idx]
                        if not r["name"]:
                            r["name"] = pin["name"]
                        r["box"], r["socket"] = bx, sk
                st.invalidate()
        self.edit_project("apply pinned channels", mut_project)
        return len(pins)


def atomic_write(path: str, text: str) -> None:
    folder = os.path.dirname(os.path.abspath(path))
    fd, tmp = tempfile.mkstemp(dir=folder, prefix=".sbm_", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        os.replace(tmp, path)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


# ─────────────────────────────────────────────────────────────────────────────
#  Table model + delegates
# ─────────────────────────────────────────────────────────────────────────────
class ChannelModel(QAbstractTableModel):
    def __init__(self, doc: Doc, kind: str) -> None:
        super().__init__()
        self.doc, self.kind = doc, kind
        self.cols = IN_COLS if kind == "in" else OUT_COLS
        self._n = len(self.rows())
        doc.changed.connect(self.refresh)
        self._mono = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
        self._mono.setBold(True)

    def rows(self) -> list:
        return self.doc.state.rows(self.kind)

    def key(self, col: int) -> str:
        return self.cols[col][0]

    def refresh(self) -> None:
        n = len(self.rows())
        if n != self._n:
            self.beginResetModel()
            self._n = n
            self.endResetModel()
        elif n:
            self.dataChanged.emit(self.index(0, 0), self.index(n - 1, len(self.cols) - 1))

    # ---- Qt model interface ----
    def rowCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else self._n

    def columnCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self.cols)

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if orientation == Qt.Orientation.Horizontal:
            if role == Qt.ItemDataRole.DisplayRole:
                return self.cols[section][1]
            if role == Qt.ItemDataRole.TextAlignmentRole:
                return int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        return None

    _F_RO = Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
    _F_RW = _F_RO | Qt.ItemFlag.ItemIsEditable
    _brushes: dict = {}

    @classmethod
    def brush(cls, color: str) -> QBrush:
        """QBrush objects are reused: building thousands per repaint was a large part of redraw time."""
        b = cls._brushes.get(color)
        if b is None:
            b = cls._brushes[color] = QBrush(QColor(color))
        return b

    def flags(self, index):
        if not index.isValid():
            return Qt.ItemFlag.NoItemFlags
        if self.doc.locked or self.cols[index.column()][0] in ("ch", "dir"):
            return self._F_RO
        return self._F_RW

    def _dir(self, r: dict) -> str:
        return self.doc.state.mode(r["box"], r["socket"]) if r["box"] != NO_BOX and r["socket"] > 0 else ""

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        i, key = index.row(), self.key(index.column())
        r = self.rows()[i]
        if role == Qt.ItemDataRole.DisplayRole:
            if key == "ch":
                lc = r.get("lc")
                return f"{i + 1:02d}" + (" ✓" if lc == "ok" else " ✗" if lc == "bad" else "")
            if key == "box":
                return f"{r['direct']} desk" if r.get("direct") else (r["box"] if r["box"] != NO_BOX else "—")
            if key == "socket":
                return "local" if r.get("direct") else (f"S{r['socket']:02d}" if r["socket"] > 0 else "—")
            if key == "type":
                return r["type"] if r["type"] != "---" else "—"
            if key == "dir":
                return self._dir(r)
            return r.get(key, "")
        if role == Qt.ItemDataRole.EditRole:
            return r.get(key)
        if role == Qt.ItemDataRole.ForegroundRole:
            if key == "ch":
                return self.brush(T["ink"])
            if key == "location":
                return self.brush(T["purple"])
            if key in ("note", "gear"):
                return self.brush(T["dim"])
            if key == "dir":
                d = self._dir(r)
                bad = d and d != ("IN" if self.kind == "in" else "OUT")
                return self.brush(T["red"] if bad else (T["green"] if d == "IN" else T["accent2"]))
            if key in ("box", "socket") and r.get("direct"):
                return self.brush(T["accent"])
            if key in ("box", "socket", "type") and not self.data(index, Qt.ItemDataRole.EditRole):
                return self.brush(T["dim"])
            if key in ("box", "socket") and r["box"] != NO_BOX:
                return self.brush(box_color(r["box"]) if T["mode"] == "dark" else T["text"])
            return None
        if role == Qt.ItemDataRole.BackgroundRole:
            if key == "ch":
                return self.brush(BOX_COLORS[(i // 8) % len(BOX_COLORS)] if self.kind == "in" else T["accent2"])
            lvl = self.doc.problem_map.get((self.kind, i))
            if lvl:
                c = QColor(T["red"] if lvl == "error" else T["yellow"])
                c.setAlpha(46)
                return QBrush(c)
            return None
        if role == Qt.ItemDataRole.TextAlignmentRole:
            if key in ("ch", "dir"):
                return int(Qt.AlignmentFlag.AlignCenter)
            return int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        if role == Qt.ItemDataRole.FontRole and key == "ch":
            return self._mono
        if role == Qt.ItemDataRole.ToolTipRole:
            msgs = [t for _l, k, idx, t in self.doc.issues if k == self.kind and idx == i]
            return "\n".join(msgs) if msgs else None
        return None

    def setData(self, index, value, role=Qt.ItemDataRole.EditRole) -> bool:
        if role != Qt.ItemDataRole.EditRole or not index.isValid():
            return False
        key, i = self.key(index.column()), index.row()
        merge = (self.kind, i, key) if key in ("name", "location", "note", "gear") else None
        title = self.cols[index.column()][1]
        return self.doc.edit(f"edit {title.lower()}", lambda s: s.set_field(self.kind, i, key, value), merge)

    # ---- bulk helpers used by copy / paste / clear / fill ----
    def copy_text(self, r: int, c: int) -> str:
        key, row = self.key(c), self.rows()[r]
        if key == "ch":
            return f"{r + 1:02d}"
        if key == "dir":
            return self._dir(row)
        if key == "box":
            return "" if row["box"] == NO_BOX else row["box"]
        if key == "socket":
            return f"S{row['socket']:02d}" if row["socket"] else ""
        if key == "type":
            return "" if row["type"] == "---" else row["type"]
        return row[key]

    @staticmethod
    def _apply_text(s: State, kind: str, i: int, key: str, text: str) -> bool:
        t = text.strip()
        if key == "box":
            u = re.sub(r"^(SB-?|BOX\s*)", "", t.upper())
            if u in ("", "-", "—", "---", "NONE"):
                return s.set_field(kind, i, "box", NO_BOX)
            return s.set_field(kind, i, "box", u) if u in s.box_ids else False
        if key == "socket":
            if t in ("", "-", "—", "---", "none"):
                return s.set_field(kind, i, "socket", 0)
            m = re.fullmatch(r"(?:([A-Ga-g])\s*)?[Ss]?(\d{1,2})", t)
            if not m:
                return False
            if m.group(1):
                s.set_field(kind, i, "box", m.group(1).upper())
            return s.set_field(kind, i, "socket", int(m.group(2)))
        if key == "type":
            if t in ("", "-", "—"):
                return s.set_field(kind, i, "type", "---")
            for o in OUTPUT_TYPES:
                if o.lower() == t.lower():
                    return s.set_field(kind, i, "type", o)
            return False
        return s.set_field(kind, i, key, t)

    def set_texts(self, items: list, label: str) -> int:
        """items = [(row, col, text)]. Returns how many cells were rejected."""
        rejected = [0]

        def mut(s: State) -> None:
            for r, c, text in items:
                key = self.key(c)
                if key in ("ch", "dir") or r >= len(self.rows()):
                    continue
                if not self._apply_text(s, self.kind, r, key, text):
                    rejected[0] += 1
        self.doc.edit(label, mut)
        return rejected[0]

    def clear_cells(self, cells: list) -> None:
        def mut(s: State) -> None:
            for r, c in cells:
                key = self.key(c)
                if key in ("ch", "dir"):
                    continue
                s.set_field(self.kind, r, key, NO_BOX if key == "box" else 0 if key == "socket"
                            else "---" if key == "type" else "")
        self.doc.edit("clear cells", mut)

    def fill_down(self, cells: list) -> None:
        by_col: dict = {}
        for r, c in cells:
            by_col.setdefault(c, []).append(r)

        def mut(s: State) -> None:
            for c, rs in by_col.items():
                key = self.key(c)
                if key in ("ch", "dir", "socket") or len(rs) < 2:
                    continue
                rs.sort()
                src = s.rows(self.kind)[rs[0]][key]
                m = re.search(r"(\d+)\s*$", str(src)) if key == "name" else None
                for n, r in enumerate(rs[1:], start=1):
                    if m:
                        digits = m.group(1)
                        val = str(src)[:m.start(1)] + str(int(digits) + n).zfill(len(digits))
                    else:
                        val = src
                    s.set_field(self.kind, r, key, val)
        self.doc.edit("fill down", mut)


class PaddedDelegate(QStyledItemDelegate):
    """Adds a little left padding to displayed text."""

    def initStyleOption(self, option, index) -> None:
        super().initStyleOption(option, index)
        if option.text:
            option.text = "  " + option.text


class TextDelegate(PaddedDelegate):
    def __init__(self, parent, suggest=None) -> None:
        super().__init__(parent)
        self.suggest = suggest

    def createEditor(self, parent, option, index):
        e = QLineEdit(parent)
        e.setFrame(False)
        if self.suggest:
            c = QCompleter(self.suggest(index), e)
            c.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
            c.setFilterMode(Qt.MatchFlag.MatchContains)
            e.setCompleter(c)
        return e

    def setEditorData(self, editor, index) -> None:
        editor.setText(str(index.data(Qt.ItemDataRole.EditRole) or ""))
        editor.selectAll()

    def setModelData(self, editor, model, index) -> None:
        model.setData(index, editor.text().strip())


class ComboDelegate(PaddedDelegate):
    """Drop-down that opens instantly and commits on selection."""

    def __init__(self, parent, options) -> None:
        super().__init__(parent)
        self.options = options                      # options(index) -> [(label, value)]

    def createEditor(self, parent, option, index):
        cb = QComboBox(parent)
        for label, value in self.options(index):
            cb.addItem(label, value)
        cb.activated.connect(lambda _i, e=cb: self._finish(e))
        QTimer.singleShot(0, cb.showPopup)
        return cb

    def _finish(self, editor) -> None:
        self.commitData.emit(editor)
        self.closeEditor.emit(editor, QAbstractItemDelegate.EndEditHint.NoHint)

    def setEditorData(self, editor, index) -> None:
        pos = editor.findData(index.data(Qt.ItemDataRole.EditRole))
        editor.setCurrentIndex(max(pos, 0))

    def setModelData(self, editor, model, index) -> None:
        model.setData(index, editor.currentData())


class PatchTable(QTableView):
    """Spreadsheet-style table: type to edit, Enter moves down, click CH selects the row."""

    def __init__(self) -> None:
        super().__init__()
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectItems)
        self.setEditTriggers(QAbstractItemView.EditTrigger.DoubleClicked
                             | QAbstractItemView.EditTrigger.EditKeyPressed
                             | QAbstractItemView.EditTrigger.AnyKeyPressed)
        self.setAlternatingRowColors(True)
        self.setShowGrid(False)
        self.setWordWrap(False)
        self.setTabKeyNavigation(True)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.verticalHeader().hide()
        self.verticalHeader().setDefaultSectionSize(34)
        self.horizontalHeader().setHighlightSections(False)
        self.horizontalHeader().setStretchLastSection(True)

    def mousePressEvent(self, e) -> None:
        idx = self.indexAt(e.position().toPoint())
        if (idx.isValid() and idx.column() == 0 and e.button() == Qt.MouseButton.LeftButton
                and e.modifiers() == Qt.KeyboardModifier.NoModifier):
            self.selectRow(idx.row())
            self.setCurrentIndex(self.model().index(idx.row(), 1))
            return
        super().mousePressEvent(e)

    def keyPressEvent(self, e) -> None:
        if (e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)
                and self.state() != QAbstractItemView.State.EditingState and self.currentIndex().isValid()):
            self.edit(self.currentIndex())
            return
        super().keyPressEvent(e)

    def closeEditor(self, editor, hint) -> None:
        super().closeEditor(editor, hint)
        if hint == QAbstractItemDelegate.EndEditHint.SubmitModelCache:       # Enter pressed
            idx = self.currentIndex()
            nxt = idx.siblingAtRow(idx.row() + 1)
            while nxt.isValid() and self.isRowHidden(nxt.row()):
                nxt = nxt.siblingAtRow(nxt.row() + 1)
            if nxt.isValid():
                self.setCurrentIndex(nxt)


# ─────────────────────────────────────────────────────────────────────────────
#  Pages
# ─────────────────────────────────────────────────────────────────────────────
class Page(QWidget):
    """Refreshes lazily: hidden pages only mark themselves stale."""

    def __init__(self) -> None:
        super().__init__()
        self._stale = True

    def mark_stale(self) -> None:
        self._stale = True
        if self.isVisible():
            self._do_refresh()

    def showEvent(self, e) -> None:
        super().showEvent(e)
        if self._stale:
            self._do_refresh()

    def _do_refresh(self) -> None:
        self._stale = False
        self.refresh()

    def refresh(self) -> None:
        pass


class TablePage(Page):
    def __init__(self, win: "MainWindow", kind: str) -> None:
        super().__init__()
        self.win, self.kind = win, kind
        self.model = ChannelModel(win.doc, kind)
        self.view = PatchTable()
        self.view.setModel(self.model)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 18, 22, 14)
        lay.setSpacing(10)

        top = QHBoxLayout()
        title = QLabel("Inputs" if kind == "in" else "Outputs")
        title.setObjectName("PageTitle")
        self.count = QLabel("")
        self.count.setObjectName("Dim")
        top.addWidget(title)
        top.addSpacing(8)
        top.addWidget(self.count)
        top.addStretch(1)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Filter…   (Ctrl+F)")
        self.search.setClearButtonEnabled(True)
        self.search.setFixedWidth(240)
        self.only_free = QCheckBox("Unpatched only")
        auto = QPushButton("Auto-patch…")
        auto.clicked.connect(self.auto_patch)
        names = QPushButton("Auto-name…")
        names.clicked.connect(self.auto_name)
        for w in (self.search, self.only_free, auto, names):
            top.addWidget(w)
        lay.addLayout(top)
        lay.addWidget(self.view, 1)

        self._filter_timer = QTimer(self)
        self._filter_timer.setSingleShot(True)
        self._filter_timer.setInterval(120)
        self._filter_timer.timeout.connect(self.apply_filter)
        self.search.textChanged.connect(lambda _t: self._filter_timer.start())
        self.only_free.toggled.connect(lambda _c: self.apply_filter())

        # column setup
        h = self.view.horizontalHeader()
        widths = {"ch": 64, "name": 240, "box": 90, "socket": 90, "dir": 60, "type": 130, "gear": 110, "location": 160,
                  "group": 110}
        for c, (key, _t) in enumerate(self.model.cols):
            if key in widths:
                h.setSectionResizeMode(c, QHeaderView.ResizeMode.Interactive)
                self.view.setColumnWidth(c, widths[key])
        h.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)

        for c, (key, _t) in enumerate(self.model.cols):
            if key in ("name", "location", "note", "gear", "group"):
                self.view.setItemDelegateForColumn(c, TextDelegate(self.view, self._suggest))
            elif key == "box":
                self.view.setItemDelegateForColumn(c, ComboDelegate(self.view, self._box_options))
            elif key == "socket":
                self.view.setItemDelegateForColumn(c, ComboDelegate(self.view, self._socket_options))
            elif key == "type":
                self.view.setItemDelegateForColumn(c, ComboDelegate(
                    self.view, lambda _i: [("—" if t == "---" else t, t) for t in OUTPUT_TYPES]))
        self.view.customContextMenuRequested.connect(self._context_menu)

    # ---- delegate data providers ----
    def _suggest(self, index) -> list:
        key = self.model.key(index.column())
        rows = self.model.rows()
        if key == "name":
            base = NAME_HINTS_IN if self.kind == "in" else NAME_HINTS_OUT
        elif key == "location":
            base = LOC_HINTS
        elif key == "gear":
            base = GEAR_HINTS
        elif key == "group":
            base = PLOT_GROUPS
        else:
            base = []
        seen = {r.get(key, "") for r in rows if r.get(key)}
        return sorted(seen | set(base), key=str.lower)

    def _box_options(self, _index) -> list:
        st = self.win.doc.state
        return [("—", NO_BOX)] + [(f"{b} · {st.boxes[b]['name']}", b) for b in st.box_ids]

    def _socket_options(self, index) -> list:
        st = self.win.doc.state
        r = st.rows(self.kind)[index.row()]
        res = [("—", 0)]
        if r["box"] != NO_BOX:
            used = st.used_map()
            for s in range(1, st.n_sockets + 1):
                if st.socket_free(self.kind, r["box"], s, used, (self.kind, index.row())):
                    res.append((f"S{s:02d}", s))
        return res

    # ---- refresh / filter ----
    def refresh(self) -> None:
        self.apply_filter()

    def apply_filter(self) -> None:
        text = self.search.text().strip().lower()
        only = self.only_free.isChecked()
        rows = self.win.doc.state.rows(self.kind)
        shown = patched = 0
        for i, r in enumerate(rows):
            is_patched = r["box"] != NO_BOX and r["socket"] > 0
            patched += is_patched
            hay = " ".join((r["name"], r["location"], r["note"], r["box"], r.get("type", ""),
                            f"{r['box']}{r['socket']}", f"{r['box']} s{r['socket']:02d}",
                            f"{tag_of(self.kind)}{i + 1:02d}", str(i + 1))).lower()
            vis = (not text or text in hay) and (not only or not is_patched)
            shown += vis
            if self.view.isRowHidden(i) == vis:
                self.view.setRowHidden(i, not vis)
        filt = " (filtered)" if shown != len(rows) else ""
        self.count.setText(f"{patched} of {len(rows)} patched{filt}")

    def focus_search(self) -> None:
        self.search.setFocus()
        self.search.selectAll()

    # ---- selection helpers ----
    def sel_cells(self) -> list:
        return sorted({(i.row(), i.column()) for i in self.view.selectedIndexes()
                       if not self.view.isRowHidden(i.row())})

    def sel_rows(self) -> list:
        return sorted({r for r, _c in self.sel_cells()})

    def select_rows(self, rows: list, col: int = 1) -> None:
        if not rows:
            return
        sel = QItemSelection()
        last = self.model.columnCount() - 1
        for r in rows:
            sel.select(self.model.index(r, 0), self.model.index(r, last))
        self.view.selectionModel().select(sel, QItemSelectionModel.SelectionFlag.ClearAndSelect)
        idx = self.model.index(rows[0], max(col, 1))
        self.view.selectionModel().setCurrentIndex(idx, QItemSelectionModel.SelectionFlag.NoUpdate)
        self.view.scrollTo(idx)

    # ---- edit actions ----
    def copy(self) -> None:
        cells = self.sel_cells()
        if not cells:
            return
        cs = set(cells)
        rows = sorted({r for r, _ in cells})
        cols = sorted({c for _, c in cells})
        text = "\n".join("\t".join(self.model.copy_text(r, c) if (r, c) in cs else "" for c in cols)
                         for r in rows)
        QApplication.clipboard().setText(text)
        self.win.toast(f"Copied {len(cells)} cell{'s' if len(cells) != 1 else ''}")

    def paste(self) -> None:
        text = QApplication.clipboard().text().replace("\r\n", "\n").replace("\r", "\n").rstrip("\n")
        if not text:
            return
        matrix = [line.split("\t") for line in text.split("\n")]
        cells = self.sel_cells()
        if not cells:
            cur = self.view.currentIndex()
            if not cur.isValid():
                return
            cells = [(cur.row(), cur.column())]
        if len(matrix) == 1 and len(matrix[0]) == 1 and len(cells) > 1:
            items = [(r, c, matrix[0][0]) for r, c in cells]
        else:
            r0, c0 = min(r for r, _ in cells), min(c for _, c in cells)
            items = [(r0 + dr, c0 + dc, t) for dr, line in enumerate(matrix)
                     for dc, t in enumerate(line) if c0 + dc < len(self.model.cols)]
        bad = self.model.set_texts(items, "paste")
        self.win.toast(f"Pasted {len(items) - bad} cells" + (f" · {bad} rejected (socket busy or invalid)" if bad else ""))

    def clear_cells(self) -> None:
        cells = self.sel_cells()
        if cells:
            self.model.clear_cells(cells)

    def fill_down(self) -> None:
        cells = self.sel_cells()
        if len({r for r, _ in cells}) < 2:
            self.win.toast("Select two or more rows in a column to fill down")
            return
        self.model.fill_down(cells)

    def unpatch(self) -> None:
        rows = self.sel_rows()
        if rows:
            self.win.doc.edit("unpatch", lambda s: [s.unpatch(self.kind, r) for r in rows])

    def auto_patch(self) -> None:
        rows = self.sel_rows()
        if not rows:
            self.win.toast("Select the channels you want to patch first (click their CH number)")
            return
        st = self.win.doc.state
        choices = ["Nearest box by stage position", "Any box (first free socket)"] + \
            [f"{b} · {st.boxes[b]['name']}" for b in st.box_ids]
        item, ok = QInputDialog.getItem(self.win, "Auto-patch",
                                        f"Patch {len(rows)} selected channel(s) to:", choices, 0, False)
        if not ok:
            return
        pos = choices.index(item)
        box = None if pos < 2 else st.box_ids[pos - 2]
        res = {}

        def mut(s: State) -> None:
            res["r"] = s.auto_patch(self.kind, rows, box, by_position=(pos == 0), desk=(pos == 0))
            res["far"] = s.last_far
        self.win.doc.edit("auto-patch", mut)
        done, missing = res.get("r", (0, 0))
        self.win.toast(f"Patched {done} channel(s)" + (f" · {res['far']} to a farther box (⚠ in Note)" if res.get("far") else "")
                       + (f" · {missing} had no free socket" if missing else ""))

    def auto_name(self) -> None:
        prefix, ok = QInputDialog.getText(self.win, "Auto-name",
                                          "Name prefix (the channel number is appended):",
                                          text="Input " if self.kind == "in" else "Output ")
        if not ok:
            return
        rows = self.sel_rows()
        if len(rows) < 2:
            rows = list(range(len(self.model.rows())))

        def mut(s: State) -> None:
            for r in rows:
                if not s.rows(self.kind)[r]["name"]:
                    s.rows(self.kind)[r]["name"] = f"{prefix}{r + 1:02d}"
        self.win.doc.edit("auto-name", mut)

    def insert_row(self) -> None:
        cur = self.view.currentIndex()
        if not cur.isValid():
            return
        r, res = cur.row(), {}
        self.win.doc.edit("insert channel", lambda s: res.update(ok=s.insert_row(self.kind, r)))
        if res.get("ok"):
            self.select_rows([r], cur.column())
        else:
            self.win.toast("Can't insert: the last channel is in use. Clear it first.")

    def delete_rows(self) -> None:
        rows = self.sel_rows()
        if rows:
            self.win.doc.edit("delete channel", lambda s: s.delete_rows(self.kind, rows))
            self.select_rows([min(rows)])

    def move(self, delta: int) -> None:
        rows = self.sel_rows()
        if not rows:
            return
        if self.search.text().strip() or self.only_free.isChecked():
            self.win.toast("Clear the filter before reordering channels")
            return
        res = {}
        col = self.view.currentIndex().column()
        self.win.doc.edit("move channel", lambda s: res.update(r=s.move_rows(self.kind, rows, delta)))
        self.select_rows(res.get("r", rows), col)

    def quick_patch(self) -> None:
        rows = self.sel_rows()
        if not rows:
            self.win.toast("Select the channels first (click their CH numbers), then use Quick patch")
            return
        st = self.win.doc.state
        ff = st.first_free(self.kind)
        text, ok = QInputDialog.getText(
            self.win, "Quick patch",
            f"Patch the {len(rows)} selected channel(s) in order onto consecutive sockets,\n"
            "starting at (box + socket, for example A1 or C5):", text=f"{ff[0]}{ff[1]}" if ff else "A1")
        if not ok:
            return
        m = re.fullmatch(r"\s*([A-Za-z])\s*[Ss]?(\d{1,2})\s*", text)
        box, start = (m.group(1).upper(), int(m.group(2))) if m else (None, 0)
        if not m or box not in st.box_ids or not 1 <= start <= st.n_sockets:
            self.win.toast(f"“{text.strip()}” is not a valid socket. Use a box letter and number, e.g. A3")
            return
        res = {}
        self.win.doc.edit("quick patch", lambda s: res.update(r=s.patch_sequence(self.kind, rows, box, start)))
        done, missing = res.get("r", (0, 0))
        self.win.toast(f"Patched {done} channel(s) starting at {box}{start}" + (f" · {missing} did not fit" if missing else ""))

    def insert_preset(self, name: str) -> None:
        items = PRESETS[self.kind][name]
        start = self.view.currentIndex().row() if self.view.currentIndex().isValid() else 0
        rows = self.model.rows()
        n = min(len(items), len(rows) - start)

        def mut(s: State) -> None:
            for k in range(n):
                row = s.rows(self.kind)[start + k]
                row["name"] = items[k][0]
                if items[k][1]:
                    row["location"] = items[k][1]
                if self.kind == "out" and len(items[k]) > 2:
                    row["type"] = items[k][2]
        self.win.doc.edit(f"insert preset “{name}”", mut)
        self.select_rows(list(range(start, start + n)))
        self.win.toast(f"Filled {n} channel(s) from “{name}”, starting at {tag_of(self.kind)}{start + 1:02d}"
                       + (f" · {len(items) - n} did not fit" if n < len(items) else ""))

    def _context_menu(self, pos: QPoint) -> None:
        w = self.win
        m = QMenu(self)
        for a in (w.act_copy, w.act_paste, w.act_clear, w.act_fill):
            m.addAction(a)
        m.addSeparator()
        for a in (w.act_autopatch, w.act_quickpatch, w.act_unpatch):
            m.addAction(a)
        m.addSeparator()
        for a in (w.act_insert, w.act_delete, w.act_up, w.act_down):
            m.addAction(a)
        m.exec(self.view.viewport().mapToGlobal(pos))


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


# ─────────────────────────────────────────────────────────────────────────────
#  Stage boxes page
# ─────────────────────────────────────────────────────────────────────────────
class BoxCard(QFrame):
    def __init__(self, win: "MainWindow", box: str, n_sockets: int, fixed: int) -> None:
        super().__init__()
        self.win, self.box, self.clr = win, box, box_color(box)
        self.n_sockets, self.fixed = n_sockets, fixed
        self.setObjectName("Card")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 8)
        lay.setSpacing(0)

        head = QFrame()
        head.setStyleSheet(f"background:{self.clr}; border-top-left-radius:9px; border-top-right-radius:9px;")
        hl = QHBoxLayout(head)
        hl.setContentsMargins(10, 6, 6, 6)
        self.name = QLineEdit()
        self.name.setStyleSheet("QLineEdit{background:transparent;border:none;border-bottom:2px solid transparent;"
                                "color:#1d2021;font-weight:700;font-size:11pt;padding:2px 0;}"
                                "QLineEdit:focus{border-bottom:2px solid #1d2021;}")
        self.name.editingFinished.connect(self._rename)
        letter = QLabel(box)
        letter.setStyleSheet("background:rgba(0,0,0,0.18);color:#1d2021;font-weight:800;border-radius:5px;padding:2px 9px;")
        menu_btn = QToolButton()
        menu_btn.setText("⋯")
        menu_btn.setStyleSheet("QToolButton{color:#1d2021;font-size:14pt;font-weight:800;}"
                               "QToolButton:hover{background:rgba(0,0,0,0.15);}")
        menu_btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        m = QMenu(menu_btn)
        m.addAction("Fill free sockets with unpatched named channels", self._fill)
        m.addAction("Unpatch everything in this box", self._clear)
        m.addAction("Set switchable sockets back to IN", self._reset_modes)
        menu_btn.setMenu(m)
        hl.addWidget(self.name, 1)
        hl.addWidget(letter)
        hl.addWidget(menu_btn)
        lay.addWidget(head)

        self.usage = QLabel("")
        self.usage.setObjectName("Dim")
        self.usage.setContentsMargins(12, 6, 12, 4)
        lay.addWidget(self.usage)

        self.badges, self.modes, self.slots = {}, {}, {}
        for s in range(1, n_sockets + 1):
            row = QWidget()
            rl = QHBoxLayout(row)
            rl.setContentsMargins(10, 1, 8, 1)
            rl.setSpacing(6)
            badge = QLabel(f"S{s:02d}")
            badge.setFixedWidth(40)
            badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
            if s > fixed:
                mode = QPushButton()
                mode.setCursor(Qt.CursorShape.PointingHandCursor)
                mode.setToolTip("Click to switch this socket between IN and OUT")
                mode.clicked.connect(lambda _c=False, n=s: win.toggle_mode(self.box, n))
            else:
                mode = QLabel("IN")
            mode.setFixedWidth(44)
            slot = QPushButton()
            slot.setCursor(Qt.CursorShape.PointingHandCursor)
            slot.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            slot.setFixedHeight(28)
            slot.clicked.connect(lambda _c=False, n=s: win.socket_clicked(self.box, n))
            slot.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            slot.customContextMenuRequested.connect(
                lambda p, n=s, b=slot: win.socket_menu(self.box, n, b.mapToGlobal(p)))
            rl.addWidget(badge)
            rl.addWidget(mode)
            rl.addWidget(slot, 1)
            lay.addWidget(row)
            self.badges[s], self.modes[s], self.slots[s] = badge, mode, slot

    def _rename(self) -> None:
        new = self.name.text().strip() or f"Box {self.box}"
        if new != self.win.doc.state.boxes[self.box]["name"]:
            self.win.doc.edit("rename box", lambda s: s.boxes[self.box].__setitem__("name", new))

    def _fill(self) -> None:
        def mut(s: State) -> None:
            used = dict(s.used_map())
            for kind in ("in", "out"):
                todo = [i for i, r in enumerate(s.rows(kind))
                        if r["name"] and (r["box"] == NO_BOX or r["socket"] == 0)]
                for sock in range(1, s.n_sockets + 1):
                    if todo and s.socket_free(kind, self.box, sock, used):
                        i = todo.pop(0)
                        s.patch(kind, i, self.box, sock)
                        used[(self.box, sock)] = (kind, i)
        self.win.doc.edit("fill box", mut)

    def _clear(self) -> None:
        def mut(s: State) -> None:
            for kind in ("in", "out"):
                for i, r in enumerate(s.rows(kind)):
                    if r["box"] == self.box:
                        s.unpatch(kind, i)
        self.win.doc.edit("unpatch box", mut)

    def _reset_modes(self) -> None:
        def mut(s: State) -> None:
            for sock in range(s.fixed_in + 1, s.n_sockets + 1):
                if s.mode(self.box, sock) == "OUT":
                    s.toggle_mode(self.box, sock)
        self.win.doc.edit("reset sockets", mut)

    def refresh(self, st: State, used: dict) -> None:
        b = self.box
        if not self.name.hasFocus() and self.name.text() != st.boxes[b]["name"]:
            self.name.setText(st.boxes[b]["name"])
        n_used = fi = fo = 0
        for s in range(1, self.n_sockets + 1):
            mode = st.mode(b, s)
            clr = T["green"] if mode == "IN" else T["accent2"]
            set_css(self.badges[s], f"background:{clr};color:{T['ink']};font-weight:700;border-radius:5px;padding:4px 0;font-size:8pt;")
            w = self.modes[s]
            if s > self.fixed:
                w.setText(mode)
                set_css(w, f"QPushButton{{background:{clr};color:{T['ink']};border:none;border-radius:5px;"
                           f"font-weight:700;font-size:8pt;padding:4px 0;}}QPushButton:hover{{background:{T['text']};}}")
            else:
                set_css(w, f"color:{T['dim']};font-size:8pt;font-weight:700;")
                w.setAlignment(Qt.AlignmentFlag.AlignCenter)
            owner = used.get((b, s))
            slot = self.slots[s]
            if owner:
                kind, i = owner
                r = st.rows(kind)[i]
                n_used += 1
                slot.setText(f"{tag_of(kind)}{i + 1:02d}  {r['name'] or '(unnamed)'}")
                slot.setToolTip("\n".join(x for x in (r["name"], r["location"], r["note"]) if x) or "Patched")
                col = T["accent"] if kind == "in" else T["accent2"]
                set_css(slot, f"QPushButton{{text-align:left;padding:2px 8px;background:{T['surface2']};"
                              f"border:1px solid {T['border']};border-radius:6px;color:{col};font-weight:600;}}"
                              f"QPushButton:hover{{border-color:{col};}}")
            elif st.is_spare(b, s):
                slot.setText("spare · reserved")
                slot.setToolTip("Reserved as a spare. Right-click to free it. Auto-patch skips spares.")
                set_css(slot, f"QPushButton{{text-align:left;padding:2px 8px;background:transparent;"
                              f"border:1px dashed {T['yellow']};border-radius:6px;color:{T['yellow']};font-weight:600;}}"
                              f"QPushButton:hover{{border-color:{T['yellow']};}}")
            else:
                if mode == "IN":
                    fi += 1
                else:
                    fo += 1
                slot.setText("free · click to patch")
                slot.setToolTip("Click to patch a channel to this socket · right-click to mark spare")
                set_css(slot, f"QPushButton{{text-align:left;padding:2px 8px;background:transparent;"
                              f"border:1px dashed {T['border']};border-radius:6px;color:{T['dim']};}}"
                              f"QPushButton:hover{{border-color:{T['accent']};color:{T['text']};}}")
        n_spare = len(st.boxes[b].get("spare", []))
        self.usage.setText(f"{n_used}/{self.n_sockets} used  ·  {fi} IN free  ·  {fo} OUT free"
                           + (f"  ·  {n_spare} spare" if n_spare else ""))


class CardGrid:
    """Responsive grid of fixed-ish width cards inside a scroll area."""

    def __init__(self, owner: QWidget, min_width: int, max_cols: int) -> None:
        self.owner, self.min_width, self.max_cols = owner, min_width, max_cols
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.canvas = QWidget()
        self.canvas.setObjectName("Canvas")
        self.grid = QGridLayout(self.canvas)
        self.grid.setContentsMargins(0, 8, 8, 8)
        self.grid.setSpacing(14)
        self.scroll.setWidget(self.canvas)
        self.cards: list = []
        self.cols = 0
        self.want = max_cols
        self.scroll.viewport().installEventFilter(owner)

    def on_resize(self, width: int) -> None:
        self.want = max(1, min(self.max_cols, (width + 14) // self.min_width))
        self.layout(self.want)

    def set_cards(self, cards: list) -> None:
        for c in self.cards:
            self.grid.removeWidget(c)
            c.setParent(None)
            c.deleteLater()
        self.cards = cards
        self.cols = 0
        self.layout(self.want)

    def layout(self, cols: int) -> None:
        if cols == self.cols or not self.cards:
            return
        self.cols = cols
        for c in self.cards:
            self.grid.removeWidget(c)
        for n, card in enumerate(self.cards):
            self.grid.addWidget(card, n // cols, n % cols, Qt.AlignmentFlag.AlignTop)
        for c in range(12):
            self.grid.setColumnStretch(c, 1 if c < cols else 0)
        for r in range(40):
            self.grid.setRowStretch(r, 0)
        self.grid.setRowStretch(len(self.cards) // cols + 1, 1)


class BoxesPage(Page):
    def __init__(self, win: "MainWindow") -> None:
        super().__init__()
        self.win = win
        outer = QVBoxLayout(self)
        outer.setContentsMargins(22, 18, 22, 8)
        top = QHBoxLayout()
        title = QLabel("Stage Boxes")
        title.setObjectName("PageTitle")
        self.hint = QLabel("")
        self.hint.setObjectName("Dim")
        top.addWidget(title)
        top.addSpacing(10)
        top.addWidget(self.hint)
        top.addStretch(1)
        outer.addLayout(top)
        self.cg = CardGrid(self, 300, 4)
        outer.addWidget(self.cg.scroll, 1)
        self._sig = None

    def eventFilter(self, obj, ev) -> bool:
        if obj is self.cg.scroll.viewport() and ev.type() == QEvent.Type.Resize:
            self.cg.on_resize(ev.size().width())
        return super().eventFilter(obj, ev)

    def refresh(self) -> None:
        st = self.win.doc.state
        sig = (tuple(st.box_ids), st.n_sockets, st.fixed_in)
        if sig != self._sig:
            self._sig = sig
            self.cg.set_cards([BoxCard(self.win, b, st.n_sockets, st.fixed_in) for b in st.box_ids])
            f, n = st.fixed_in, st.n_sockets
            self.hint.setText(f"Sockets 1-{f} are fixed inputs · sockets {f + 1}-{n} can be switched IN / OUT · "
                              "click a socket to patch" if f < n else
                              f"All {n} sockets are fixed inputs · click a socket to patch")
        used = st.used_map()
        for c in self.cg.cards:
            c.refresh(st, used)


# ─────────────────────────────────────────────────────────────────────────────
#  Overview (main screen)
# ─────────────────────────────────────────────────────────────────────────────
class OverviewModel(QAbstractTableModel):
    COLS = [("ch", "CH"), ("name", "Name"), ("patch", "Patch"), ("location", "Location")]

    def __init__(self, doc: Doc, kind: str) -> None:
        super().__init__()
        self.doc, self.kind = doc, kind
        self._n = len(self.rows())
        doc.changed.connect(self.refresh)
        self._mono = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
        self._mono.setBold(True)

    def rows(self) -> list:
        return self.doc.state.rows(self.kind)

    def refresh(self) -> None:
        n = len(self.rows())
        if n != self._n:
            self.beginResetModel()
            self._n = n
            self.endResetModel()
        elif n:
            self.dataChanged.emit(self.index(0, 0), self.index(n - 1, len(self.COLS) - 1))

    def rowCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else self._n

    def columnCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self.COLS)

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return self.COLS[section][1]
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.TextAlignmentRole:
            return int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        return None

    def flags(self, index):
        return Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable if index.isValid() else Qt.ItemFlag.NoItemFlags

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or index.row() >= len(self.rows()):
            return None
        i, key = index.row(), self.COLS[index.column()][0]
        r = self.rows()[i]
        patched = r["box"] != NO_BOX and r["socket"] > 0
        if role == Qt.ItemDataRole.DisplayRole:
            if key == "ch":
                return f"{i + 1:02d}"
            if key == "patch":
                return f"{r['box']} · S{r['socket']:02d}" if patched else "—"
            return r[key]
        if role == Qt.ItemDataRole.ForegroundRole:
            if key == "ch":
                return QBrush(QColor(T["ink"]))
            if key == "location":
                return QBrush(QColor(T["purple"]))
            if key == "patch":
                if not patched:
                    return QBrush(QColor(T["dim"]))
                want = "IN" if self.kind == "in" else "OUT"
                bad = self.doc.state.mode(r["box"], r["socket"]) != want
                return QBrush(QColor(T["red"] if bad else (box_color(r["box"]) if T["mode"] == "dark" else T["text"])))
            return None
        if role == Qt.ItemDataRole.BackgroundRole:
            if key == "ch":
                return ChannelModel.brush(BOX_COLORS[(i // 8) % len(BOX_COLORS)] if self.kind == "in" else T["accent2"])
            lvl = self.doc.problem_map.get((self.kind, i))
            if lvl:
                c = QColor(T["red"] if lvl == "error" else T["yellow"])
                c.setAlpha(46)
                return QBrush(c)
            return None
        if role == Qt.ItemDataRole.TextAlignmentRole:
            return int(Qt.AlignmentFlag.AlignCenter if key == "ch" else Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        if role == Qt.ItemDataRole.FontRole and key == "ch":
            return self._mono
        return None


class OverviewTable(QTableView):
    def __init__(self, model: OverviewModel) -> None:
        super().__init__()
        self.setModel(model)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setAlternatingRowColors(True)
        self.setShowGrid(False)
        self.setWordWrap(False)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.verticalHeader().hide()
        self.verticalHeader().setDefaultSectionSize(30)
        h = self.horizontalHeader()
        h.setHighlightSections(False)
        h.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        h.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        h.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        h.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.setColumnWidth(0, 54)


class OverviewBox(QFrame):
    """Compact, read-only stage box label. Click to open the Stage Boxes page."""

    def __init__(self, win: "MainWindow", box: str) -> None:
        super().__init__()
        self.win, self.box = win, box
        self.setObjectName("Card")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 6)
        lay.setSpacing(0)
        self.head = QLabel()
        self.head.setStyleSheet(f"background:{box_color(box)};color:#1d2021;font-weight:700;padding:6px 10px;"
                                "border-top-left-radius:9px;border-top-right-radius:9px;")
        self.body = QLabel()
        self.body.setTextFormat(Qt.TextFormat.RichText)
        self.body.setContentsMargins(6, 4, 6, 0)
        self.body.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        lay.addWidget(self.head)
        lay.addWidget(self.body)

    def mousePressEvent(self, e) -> None:
        self.win.show_page(PAGE_BOXES)

    def refresh(self, st: State, used: dict) -> None:
        esc = html.escape
        head = f"{esc(st.boxes[self.box]['name'])}  ·  {self.box}"
        if self.head.text() != head:
            self.head.setText(head)
        rows = []
        for s in range(1, st.n_sockets + 1):
            clr = T["green"] if st.mode(self.box, s) == "IN" else T["accent2"]
            o = used.get((self.box, s))
            if o:
                kind, i = o
                r = st.rows(kind)[i]
                tc = T["accent"] if kind == "in" else T["accent2"]
                txt = f'<font color="{tc}"><b>{tag_of(kind)}{i + 1:02d}</b></font> {esc(r["name"] or "(unnamed)")}'
                if r["location"]:
                    txt += f' <font color="{T["purple"]}">· {esc(r["location"])}</font>'
            else:
                txt = f'<font color="{T["dim"]}">–</font>'
            rows.append(f'<tr><td width="34" bgcolor="{clr}" align="center"><font color="{T["ink"]}"><b>{s:02d}</b></font></td>'
                        f'<td>&nbsp;{txt}</td></tr>')
        body = '<table width="100%" cellspacing="2" cellpadding="3">' + "".join(rows) + "</table>"
        if self.body.text() != body:
            self.body.setText(body)


class OverviewPage(Page):
    def __init__(self, win: "MainWindow") -> None:
        super().__init__()
        self.win = win
        outer = QVBoxLayout(self)
        outer.setContentsMargins(22, 18, 22, 14)
        outer.setSpacing(10)
        top = QHBoxLayout()
        title = QLabel("Overview")
        title.setObjectName("PageTitle")
        self.show_lbl = QLabel("")
        self.show_lbl.setObjectName("Dim")
        self.chips = QLabel("")
        self.chips.setTextFormat(Qt.TextFormat.RichText)
        self.hide_empty = QCheckBox("Hide empty channels")
        self.hide_empty.setChecked(True)
        self.hide_empty.toggled.connect(lambda _c: self.apply_hide())
        top.addWidget(title)
        top.addSpacing(10)
        top.addWidget(self.show_lbl)
        top.addStretch(1)
        top.addWidget(self.chips)
        top.addSpacing(16)
        top.addWidget(self.hide_empty)
        outer.addLayout(top)

        self.in_model = OverviewModel(win.doc, "in")
        self.out_model = OverviewModel(win.doc, "out")
        self.in_table = OverviewTable(self.in_model)
        self.out_table = OverviewTable(self.out_model)
        self.in_table.doubleClicked.connect(lambda ix: win.goto("in", ix.row()))
        self.out_table.doubleClicked.connect(lambda ix: win.goto("out", ix.row()))
        self.cg = CardGrid(self, 250, 3)

        split = QSplitter(Qt.Orientation.Horizontal)
        split.setChildrenCollapsible(False)
        for caption, widget in (("INPUTS", self.in_table), ("STAGE BOX LABELS", self.cg.scroll),
                                ("OUTPUTS", self.out_table)):
            box = QWidget()
            bl = QVBoxLayout(box)
            bl.setContentsMargins(0, 0, 0, 0)
            bl.setSpacing(6)
            cap = QLabel(caption)
            cap.setObjectName("Caption")
            bl.addWidget(cap)
            bl.addWidget(widget, 1)
            split.addWidget(box)
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 4)
        split.setStretchFactor(2, 3)
        split.setSizes([430, 560, 430])
        outer.addWidget(split, 1)
        self._sig = None

    def eventFilter(self, obj, ev) -> bool:
        if obj is self.cg.scroll.viewport() and ev.type() == QEvent.Type.Resize:
            self.cg.on_resize(ev.size().width())
        return super().eventFilter(obj, ev)

    def apply_hide(self) -> None:
        st = self.win.doc.state
        hide = self.hide_empty.isChecked()
        for kind, table in (("in", self.in_table), ("out", self.out_table)):
            for i, r in enumerate(st.rows(kind)):
                empty = not (r["name"] or r["location"] or r["note"] or (r["box"] != NO_BOX and r["socket"] > 0))
                want_hidden = hide and empty
                if table.isRowHidden(i) != want_hidden:
                    table.setRowHidden(i, want_hidden)

    def refresh(self) -> None:
        st = self.win.doc.state
        sig = (tuple(st.box_ids), st.n_sockets, st.fixed_in)
        if sig != self._sig:
            self._sig = sig
            self.cg.set_cards([OverviewBox(self.win, b) for b in st.box_ids])
        used = st.used_map()
        for c in self.cg.cards:
            c.refresh(st, used)
        self.apply_hide()
        fi, fo = st.free_counts()
        pi, po = st.patched_count("in"), st.patched_count("out")
        n_issue = len(self.win.doc.issues)
        bad = any(i[0] == "error" for i in self.win.doc.issues)
        ic = T["green"] if n_issue == 0 else (T["red"] if bad else T["yellow"])
        self.show_lbl.setText(st.show_name)
        self.chips.setText(
            f'<span style="color:{T["accent"]}"><b>{pi}</b>/{len(st.inputs)}</span> inputs patched &nbsp;·&nbsp; '
            f'<span style="color:{T["accent2"]}"><b>{po}</b>/{len(st.outputs)}</span> outputs patched &nbsp;·&nbsp; '
            f'<b>{fi}</b> IN / <b>{fo}</b> OUT sockets free &nbsp;·&nbsp; '
            f'<span style="color:{ic}"><b>{"no problems" if n_issue == 0 else f"{n_issue} problem" + ("s" if n_issue != 1 else "")}</b></span>')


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


# ─────────────────────────────────────────────────────────────────────────────
#  Labels / reports
# ─────────────────────────────────────────────────────────────────────────────
PRINT_COLORS = dict(bg="#ffffff", text="#1a1a1a", border="#b9b9b9", head="#f0f0f0", dim="#6b6b6b",
                    inbg="#cfe38a", outbg="#ffc58c", accent="#2b6a7a", soft="#f6f6f4")
SCREEN_COLORS_KEY = ("bg", "text", "border", "head", "dim", "inbg", "outbg", "accent", "soft")


def esc(x) -> str:
    return html.escape(str(x))


def _doc_css(c: dict) -> str:
    return f"""<style>
      body {{ background-color:{c['bg']}; color:{c['text']}; font-family:'Helvetica','Arial',sans-serif; font-size:9pt; }}
      h1 {{ font-size:20pt; margin:0 0 2pt 0; color:{c['accent']}; }}
      h2 {{ font-size:13pt; margin:16pt 0 6pt 0; color:{c['accent']}; }}
      h3 {{ font-size:11pt; margin:12pt 0 4pt 0; }}
      th {{ background-color:{c['head']}; text-align:left; font-size:8pt; padding:3pt; }}
      td {{ padding:3pt; }}
      .dim {{ color:{c['dim']}; }}
      .small {{ font-size:8pt; }}
    </style>"""


def _patch(r: dict) -> str:
    if r.get("direct"):
        return f"{r['direct']} desk (local)"
    return f"{r['box']} S{r['socket']:02d}" if r["box"] != NO_BOX and r["socket"] > 0 else "–"


def box_tables_html(st: State, c: dict, ink: str = "#1d2021") -> str:
    used = st.used_map()

    def cell_box(b: str) -> str:
        bd = st.boxes[b]
        rows = [f'<tr><td colspan="4" bgcolor="{box_color(b)}" style="padding:5pt;color:{ink};">'
                f'<b style="font-size:11pt;">{esc(bd["name"])}</b> &nbsp;({b})</td></tr>']
        for s in range(1, st.n_sockets + 1):
            mode = st.mode(b, s)
            bg = c["inbg"] if mode == "IN" else c["outbg"]
            owner = used.get((b, s))
            if owner:
                kind, i = owner
                r = st.rows(kind)[i]
                chan = f"<b>{tag_of(kind)}{i + 1:02d}</b> {esc(r['name'] or '(unnamed)')}"
                loc = esc(r["location"])
            else:
                chan, loc = '<span class="dim">–</span>', ""
            rows.append(f'<tr><td width="13%" bgcolor="{bg}" style="color:{ink};"><b>S{s:02d}</b></td>'
                        f'<td width="10%" bgcolor="{bg}" style="color:{ink};font-size:7pt;">{mode}</td>'
                        f'<td width="47%">{chan}</td><td width="30%" class="dim">{loc}</td></tr>')
        return (f'<table width="100%" cellspacing="0" cellpadding="3" border="1" bordercolor="{c["border"]}" '
                f'style="border-collapse:collapse;">{"".join(rows)}</table>')

    out = []
    for g in range(0, len(st.box_ids), 2):
        grp = st.box_ids[g:g + 2]
        out.append("<table width='100%' cellspacing='8' cellpadding='0'><tr>"
                   + "".join(f'<td width="50%" valign="top">{cell_box(b)}</td>' for b in grp)
                   + ("<td></td>" if len(grp) == 1 else "") + "</tr></table>")
    return "".join(out)


def channel_lists_html(st: State, c: dict) -> str:
    bc = c["border"]
    plot = ""
    if c is PRINT_COLORS and any(r["name"] for r in st.inputs):
        key = f"plot:{len(_PLOT_REFS) + 1}"
        _PLOT_REFS[key] = st
        plot = f'<h3 style="page-break-before:always;">Stage plot — {esc(st.show_name)}</h3><p><img src="{key}" width="680"></p>'

    out = [f'<table width="100%" cellspacing="0" cellpadding="3" border="1" bordercolor="{bc}" '
           'style="border-collapse:collapse;"><tr><th>CH</th><th>Name</th><th>Patch</th><th>Dir</th>'
           '<th>Mic / DI</th><th>Location</th><th>Note</th></tr>']
    for i, r in enumerate(st.inputs):
        if not (r["name"] or r["note"] or r["location"] or r.get("gear") or r["box"] != NO_BOX):
            continue
        d = st.mode(r["box"], r["socket"]) if r["box"] != NO_BOX and r["socket"] > 0 else ""
        out.append(f"<tr><td><b>{i + 1:02d}</b></td><td>{esc(r['name'])}</td><td>{_patch(r)}</td><td>{d}</td>"
                   f"<td>{esc(r.get('gear', ''))}</td><td>{esc(r['location'])}</td><td class='dim'>{esc(r['note'])}</td></tr>")
    out.append("</table>")
    out.append(f'<h3>Outputs</h3><table width="100%" cellspacing="0" cellpadding="3" border="1" bordercolor="{bc}" '
               'style="border-collapse:collapse;"><tr><th>OUT</th><th>Name</th><th>Type</th><th>Patch</th>'
               '<th>Gear</th><th>Location</th><th>Note</th></tr>')
    for i, r in enumerate(st.outputs):
        if not (r["name"] or r["note"] or r["location"] or r.get("gear") or r["box"] != NO_BOX):
            continue
        out.append(f"<tr><td><b>{i + 1:02d}</b></td><td>{esc(r['name'])}</td>"
                   f"<td>{'' if r['type'] == '---' else esc(r['type'])}</td><td>{_patch(r)}</td>"
                   f"<td>{esc(r.get('gear', ''))}</td><td>{esc(r['location'])}</td><td class='dim'>{esc(r['note'])}</td></tr>")
    out.append("</table>")
    out.append(plot)
    return "".join(out)


def build_html(st: State, c: dict) -> str:
    """Single-act patch document (used by the live preview and single-act export)."""
    parts = [f"<html><head>{_doc_css(c)}</head><body>",
             f"<h1>{esc(st.show_name)}</h1><div class='dim'>Patch list &amp; stage box labels</div>",
             "<h2>Stage box labels</h2>", box_tables_html(st, c),
             '<h2 style="page-break-before:always;">Input &amp; output list</h2>', channel_lists_html(st, c),
             "</body></html>"]
    return "".join(parts)


def _info_table(pairs: list, c: dict) -> str:
    body = ""
    for n in range(0, len(pairs), 2):
        row = pairs[n:n + 2]
        body += "<tr>" + "".join(f'<td width="16%" class="dim">{esc(k)}</td><td width="34%"><b>{esc(v)}</b></td>'
                                 for k, v in row)
        if len(row) == 1:
            body += '<td></td><td></td>'
        body += "</tr>"
    return f'<table width="100%" cellspacing="0" cellpadding="4">{body}</table>'


def build_project_html(doc: "Doc", c: dict, opts: dict | None = None) -> str:
    """The full, professional, client-ready document: cover, schedule per day,
    then for every act its patch sheet, with changeover sheets between consecutive acts."""
    opts = opts or {}
    ev = doc.ev
    show_client = opts.get("client", False)       # client version hides internal/tech notes
    include_patches = opts.get("patches", True)
    include_changeovers = opts.get("changeovers", True)
    sim = doc.similarity()
    P = [f"<html><head>{_doc_css(c)}</head><body>"]

    # ---- cover ----
    logo = ev.get("logo", "")
    if logo.startswith("data:image"):
        P.append(f'<div align="right"><img src="{logo}" height="70"></div>')
    P.append(f"<h1>{esc(ev['name'] or 'Untitled event')}</h1>")
    tagline = " · ".join(x for x in (ev["venue"], ev["client"]) if x)
    if tagline:
        P.append(f"<div class='dim' style='font-size:11pt'>{esc(tagline)}</div>")
    days_span = ""
    if doc.days:
        ds = [fmt_date(d["date"], True) for d in doc.days]
        days_span = ds[0] if len(ds) == 1 else f"{fmt_date(doc.days[0]['date'], True)} – {fmt_date(doc.days[-1]['date'], True)}"
    P.append(f"<div style='font-size:11pt;margin-top:4pt'>{esc(days_span)}</div>")
    info = [(k, ev[f]) for f, k in [("address", "Address"), ("client", "Client"), ("producer", "Production mgr"),
            ("contact", "Contact"), ("foh", "FOH engineer"), ("monitors", "Monitor engineer"),
            ("loadin", "Load-in"), ("curfew", "Curfew")] if ev.get(f)]
    stages = ", ".join(ev["stages"])
    info.append(("Stages", stages))
    info.append(("Acts", str(len(doc.acts))))
    P.append("<br>" + _info_table(info, c))
    if ev.get("notes"):
        P.append(f"<h3>Notes</h3><div>{esc(ev['notes']).replace(chr(10), '<br>')}</div>")
    foot = " · ".join(x for x in (f"Prepared by {ev['prepared_by']}" if ev.get("prepared_by") else "",
                                  f"Revision {ev['revision']}" if ev.get("revision") else "",
                                  f"Generated {time.strftime('%Y-%m-%d %H:%M')} with {APP_NAME} {APP_VERSION}") if x)
    P.append(f"<div class='dim small' style='margin-top:10pt'>{esc(foot)}</div>")

    # ---- schedule per day ----
    analysis = schedule_analysis(doc)
    for di, d in enumerate(doc.days):
        acts = [a for a in doc.sorted_acts() if a.day == di]
        if not acts:
            continue
        P.append(f'<h2 style="page-break-before:always;">Schedule — {esc(doc.day_label(di))}</h2>')
        P.append(f'<table width="100%" cellspacing="0" cellpadding="4" border="1" bordercolor="{c["border"]}" '
                 'style="border-collapse:collapse;"><tr><th>Time</th><th>Act</th><th>Stage</th><th>Status</th>'
                 '<th>Changeover before</th></tr>')
        for a in acts:
            co = ""
            for (pid, nid), r in analysis.items():
                if nid == a.id:
                    co = f"{r['needed']} changes · ~{r['estimate']} min"
                    if r["gap"] < r["estimate"]:
                        co += f' · <span style="color:{"#b00" if r["gap"] < 0 else "#a60"}">gap {r["gap"]}′</span>'
            P.append(f'<tr><td><b>{esc(a.start)}–{esc(a.end)}</b></td><td><b>{esc(a.name)}</b></td>'
                     f'<td>{esc(a.stage)}</td><td>{esc(a.status)}</td><td class="small">{co or "—"}</td></tr>')
        P.append("</table>")

    # ---- per-act patch sheets + changeovers ----
    prev_by_lane: dict = {}
    for a in doc.sorted_acts():
        if include_changeovers:
            prev = prev_by_lane.get((a.day, a.stage))
            if prev is not None:
                r = analyse_changeover(prev.state, a.state, sim, 0.75, ev["co_base"], ev["co_per"])
                P.append(f'<h2 style="page-break-before:always;">Changeover: {esc(prev.name)} → {esc(a.name)}</h2>')
                cc = r["counts"]
                P.append(f'<div class="dim">{cc["keep"]} keep · {cc["change"]} change · {cc["plug"]} plug · '
                         f'{cc["unplug"]} unplug · {cc["switch"]} socket switch &nbsp;—&nbsp; '
                         f'<b>{r["needed"]} cables to move, about {r["estimate"]} minutes</b></div>')
                show = [x for x in r["rows"] if x["action"] != "keep" or x["switch"]]
                if show:
                    P.append(f'<table width="100%" cellspacing="0" cellpadding="3" border="1" bordercolor="{c["border"]}" '
                             'style="border-collapse:collapse;"><tr><th>Box</th><th>Socket</th><th>Action</th>'
                             '<th>Was</th><th>Now</th><th>Note</th></tr>')
                    for x in sorted(show, key=lambda z: (z["box"], z["socket"])):
                        act = ACTION_INFO[x["action"]][0]
                        if x["switch"]:
                            act += f" ({x['switch']})"
                        P.append(f'<tr><td><b>{x["box"]}</b></td><td>S{x["socket"]:02d}</td><td><b>{act}</b></td>'
                                 f'<td>{esc(x["from"]) or "—"}</td><td>{esc(x["to"]) or "—"}</td>'
                                 f'<td class="small dim">{esc(x["note"])}</td></tr>')
                    P.append("</table>")
                else:
                    P.append("<div class='dim'>No changes — the previous patch can stay as it is.</div>")
        prev_by_lane[(a.day, a.stage)] = a

        if include_patches:
            st = a.state
            P.append(f'<h2 style="page-break-before:always;">{esc(a.name)}</h2>')
            meta = [("Day", doc.day_label(a.day)), ("Stage", a.stage), ("Time", f"{a.start}–{a.end}"),
                    ("Status", a.status)]
            if a.contact:
                meta.append(("Contact", a.contact))
            meta.append(("Patched", f'{st.patched_count("in")} in / {st.patched_count("out")} out'))
            P.append(_info_table(meta, c))
            if a.notes:
                P.append(f"<div style='margin-top:4pt'><b>Notes:</b> {esc(a.notes)}</div>")
            if a.tech and not show_client:
                P.append(f"<div class='dim small'><b>Tech:</b> {esc(a.tech)}</div>")
            P.append("<h3>Stage box labels</h3>")
            P.append(box_tables_html(st, c))
            P.append('<h3 style="page-break-before:always;">Input &amp; output list</h3>')
            P.append(channel_lists_html(st, c))
    P.append("</body></html>")
    return "".join(P)


def build_txt(st: State, title: str | None = None) -> str:
    w = 92
    L = [f"PATCH LIST - {title or st.show_name}", "=" * w, "", "STAGE BOXES", "-" * w]
    used = st.used_map()
    for b in st.box_ids:
        L.append(f"[{b}] {st.boxes[b]['name']}")
        for s in range(1, st.n_sockets + 1):
            owner = used.get((b, s))
            if owner:
                kind, i = owner
                r = st.rows(kind)[i]
                what = f"{tag_of(kind)}{i + 1:02d} {r['name']}" + (f"  [{r['location']}]" if r["location"] else "")
            else:
                what = "-"
            L.append(f"   S{s:02d} {st.mode(b, s):<3}  {what}")
        L.append("")
    L += ["INPUTS", "-" * w, f"{'CH':<4} {'NAME':<26} {'PATCH':<8} {'DIR':<4} {'LOCATION':<18} NOTE"]
    for i, r in enumerate(st.inputs):
        p = f"{r['box']}{r['socket']:02d}" if r["box"] != NO_BOX and r["socket"] else "-"
        d = st.mode(r["box"], r["socket"]) if p != "-" else ""
        L.append(f"{i + 1:<4} {r['name']:<26} {p:<8} {d:<4} {r['location']:<18} {r['note']}")
    L += ["", "OUTPUTS", "-" * w, f"{'OUT':<4} {'NAME':<26} {'TYPE':<13} {'PATCH':<8} {'LOCATION':<18} NOTE"]
    for i, r in enumerate(st.outputs):
        p = f"{r['box']}{r['socket']:02d}" if r["box"] != NO_BOX and r["socket"] else "-"
        t = "" if r["type"] == "---" else r["type"]
        L.append(f"{i + 1:<4} {r['name']:<26} {t:<13} {p:<8} {r['location']:<18} {r['note']}")
    return "\n".join(L) + "\n"


def build_project_txt(doc: "Doc") -> str:
    ev = doc.ev
    out = [f"EVENT: {ev['name']}", "=" * 92]
    for f, k in [("venue", "Venue"), ("client", "Client"), ("producer", "Production mgr"), ("foh", "FOH"),
                 ("monitors", "Monitors"), ("prepared_by", "Prepared by"), ("revision", "Revision")]:
        if ev.get(f):
            out.append(f"{k}: {ev[f]}")
    out.append("")
    for di in range(len(doc.days)):
        acts = [a for a in doc.sorted_acts() if a.day == di]
        if not acts:
            continue
        out += [f"--- {doc.day_label(di)} ---"]
        for a in acts:
            out.append(f"  {a.start}-{a.end}  {a.name}  [{a.stage}] ({a.status})")
        out.append("")
    for a in doc.sorted_acts():
        out += ["", "#" * 92, f"ACT: {a.name}  —  {doc.day_label(a.day)}  {a.start}-{a.end}  [{a.stage}]", ""]
        out.append(build_txt(a.state, a.name))
    return "\n".join(out)


def build_csv(doc: "Doc") -> str:
    buf = io.StringIO()
    wr = csv.writer(buf)
    wr.writerow(["Act", "Day", "Stage", "Start", "End", "Kind", "CH", "Name", "Type", "Box", "Socket", "Dir", "Gear", "Location", "Note"])
    for a in doc.sorted_acts():
        st = a.state
        day = doc.days[a.day]["date"] if a.day < len(doc.days) else ""
        for kind, label in (("in", "Input"), ("out", "Output")):
            for i, r in enumerate(st.rows(kind)):
                if not (r["name"] or r["box"] != NO_BOX):
                    continue
                patched = r["box"] != NO_BOX and r["socket"] > 0
                wr.writerow([a.name, day, a.stage, a.start, a.end, label, i + 1, r["name"],
                             "" if r.get("type", "---") == "---" else r.get("type", ""),
                             r["box"] if r["box"] != NO_BOX else "", r["socket"] or "",
                             st.mode(r["box"], r["socket"]) if patched else "", r.get("gear", ""),
                             r["location"], r["note"]])
    return buf.getvalue()


def paint_document(doc: QTextDocument, dev) -> None:
    """Paginate a QTextDocument onto a printer / PDF writer at the device's own resolution
    (QTextDocument.print_ scales incorrectly on some platforms, leaving wide margins)."""
    doc.documentLayout().setPaintDevice(dev)
    page = QSizeF(dev.width(), dev.height())
    doc.setPageSize(page)
    painter = QPainter(dev)
    for n in range(doc.pageCount()):
        if n:
            dev.newPage()
        painter.save()
        painter.translate(0, -n * page.height())
        doc.drawContents(painter, QRectF(0, n * page.height(), page.width(), page.height()))
        painter.restore()
    painter.end()


def screen_doc_colors() -> dict:
    return dict(bg=T["surface"], text=T["text"], border=T["border"], head=T["surface2"], dim=T["dim"],
                inbg=T["green"], outbg=T["accent2"], accent=T["accent"], soft=T["panel"])


class LabelsPage(Page):
    SCOPES = [("Full event document (all acts)", "project"),
              ("Client version (hides tech notes)", "client"),
              ("This act only", "act"),
              ("Schedule only", "schedule")]

    def __init__(self, win: "MainWindow") -> None:
        super().__init__()
        self.win = win
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 18, 22, 14)
        top = QHBoxLayout()
        title = QLabel("Documents")
        title.setObjectName("PageTitle")
        top.addWidget(title)
        top.addSpacing(10)
        self.scope = QComboBox()
        for label, _k in self.SCOPES:
            self.scope.addItem(label)
        self.scope.currentIndexChanged.connect(lambda _i: self.mark_stale())
        top.addWidget(self.scope)
        top.addStretch(1)
        for text, fn, primary in (("Export PDF…", win.export_pdf, True), ("Print…", win.print_doc, False),
                                  ("Export TXT…", win.export_txt, False), ("Export CSV…", win.export_csv, False)):
            b = QPushButton(text)
            if primary:
                b.setObjectName("Primary")
            b.clicked.connect(lambda _c=False, f=fn: f())
            top.addWidget(b)
        lay.addLayout(top)
        self.view = QTextBrowser()
        self.view.setOpenExternalLinks(False)
        lay.addWidget(self.view, 1)

    def scope_key(self) -> str:
        return self.SCOPES[self.scope.currentIndex()][1]

    def document_html(self, c: dict) -> str:
        doc = self.win.doc
        key = self.scope_key()
        if key == "act":
            return build_html(doc.state, c)
        return build_project_html(doc, c, {"client": key == "client", "patches": key != "schedule",
                                           "changeovers": key != "schedule"})

    def refresh(self) -> None:
        c = screen_doc_colors()
        bar = self.view.verticalScrollBar().value()
        self.view.setHtml(self.document_html(c))
        self.view.verticalScrollBar().setValue(bar)


# ─────────────────────────────────────────────────────────────────────────────
#  Live session  (a small web server so phones and other PCs can view / edit)
# ─────────────────────────────────────────────────────────────────────────────
WEB_CLIENT = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="theme-color" content="#282828">
<title>Stage Box Manager</title>
<style>
:root{--bg:#1d2021;--panel:#282828;--surface:#2f2d2c;--surface2:#3c3836;--border:#504945;--text:#ebdbb2;--dim:#a89984;--accent:#83a598;--accent2:#fe8019;--green:#b8bb26;--yellow:#fabd2f;--red:#fb4934;--purple:#d3869b;--ink:#1d2021}
@media (prefers-color-scheme: light){:root{--bg:#fbf1c7;--panel:#f2e5bc;--surface:#fdf6dc;--surface2:#ebdbb2;--border:#d5c4a1;--text:#3c3836;--dim:#7c6f64;--accent:#076678;--accent2:#af3a03;--green:#79740e;--yellow:#b57614;--red:#9d0006;--purple:#8f3f71}}
*{box-sizing:border-box}
html,body{margin:0;min-height:100%;background:var(--bg);color:var(--text);font:15px/1.35 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;-webkit-text-size-adjust:100%}
button,input,select{font:inherit;color:inherit}
header{position:sticky;top:0;z-index:5;background:var(--panel);border-bottom:1px solid var(--border);padding:env(safe-area-inset-top) 12px 0}
.top{display:flex;align-items:center;gap:10px;padding:8px 0}
.brand{font-weight:800;color:var(--accent);white-space:nowrap}
#showname{flex:1;min-width:0;background:transparent;border:1px solid transparent;border-radius:8px;padding:5px 8px;font-weight:600}
#showname:focus{border-color:var(--accent);background:var(--surface)}
.pill{font-size:12px;padding:3px 9px;border-radius:99px;background:var(--surface2);color:var(--dim);white-space:nowrap}
.dot{display:inline-block;width:9px;height:9px;border-radius:50%;background:var(--red);margin-right:6px}
.dot.on{background:var(--green)}
#actsel{background:var(--surface);border:1px solid var(--border);border-radius:8px;padding:5px 6px;max-width:46%}
nav{display:flex;gap:4px;overflow-x:auto;padding-bottom:6px}
nav button{flex:1 0 auto;background:transparent;border:0;border-radius:8px;padding:8px 12px;color:var(--dim);font-weight:700;cursor:pointer}
nav button.on{background:var(--surface2);color:var(--accent)}
main{padding:12px 12px calc(24px + env(safe-area-inset-bottom));max-width:1500px;margin:0 auto}
section{display:none}section.on{display:block}
h2{font-size:12px;letter-spacing:.08em;color:var(--dim);margin:0 0 8px;text-transform:uppercase}
.chips{display:flex;flex-wrap:wrap;gap:8px;margin-bottom:12px;align-items:center}
.chips label{margin-left:auto;color:var(--dim);font-size:13px}
.ov{display:grid;gap:16px;grid-template-columns:1fr}
@media(min-width:900px){.ov{grid-template-columns:1fr 1.25fr 1fr}.ov .c-boxes{order:0}}
.ov .c-boxes{order:-1}
@media(min-width:900px){.ov .c-in{order:-1}.ov .c-boxes{order:0}}
.list{display:flex;flex-direction:column;gap:3px}
.item{display:flex;align-items:center;gap:8px;background:var(--surface);border-radius:8px;padding:4px 8px 4px 4px;cursor:pointer;min-height:34px}
.item.err{background:rgba(251,73,52,.18)}.item.warn{background:rgba(250,189,47,.16)}
.num{flex:0 0 38px;text-align:center;border-radius:6px;color:var(--ink);font:700 13px ui-monospace,Menlo,Consolas,monospace;padding:5px 0}
.item .t{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.item .p{color:var(--accent);font-size:12px;white-space:nowrap}
.item .l{color:var(--purple);font-size:12px;white-space:nowrap}
.card{background:var(--surface);border:1px solid var(--border);border-radius:12px;overflow:hidden;margin-bottom:12px}
.card .hd{padding:7px 10px;color:var(--ink);font-weight:800;display:flex;gap:8px;align-items:center}
.card .hd input{flex:1;min-width:0;background:transparent;border:0;border-bottom:2px solid transparent;color:var(--ink);font-weight:800;padding:2px 0}
.card .hd input:focus{outline:0;border-bottom-color:var(--ink)}
.card .hd b{background:rgba(0,0,0,.2);border-radius:6px;padding:1px 9px}
.sock{display:flex;align-items:center;gap:6px;padding:3px 8px}
.badge{flex:0 0 40px;text-align:center;border-radius:6px;color:var(--ink);font:700 12px ui-monospace,Menlo,Consolas,monospace;padding:6px 0}
.mode{flex:0 0 46px;text-align:center;border:0;border-radius:6px;color:var(--ink);font-weight:800;font-size:12px;padding:6px 0}
.mode.fixed{background:transparent;color:var(--dim)}
.slot{flex:1;min-width:0;text-align:left;background:var(--surface2);border:1px solid var(--border);border-radius:8px;padding:7px 9px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;cursor:pointer}
.slot.free{background:transparent;border-style:dashed;color:var(--dim)}
.slot.in{color:var(--accent)}.slot.out{color:var(--accent2)}
.rows{display:flex;flex-direction:column;gap:6px}
.row{display:flex;flex-wrap:wrap;gap:6px;align-items:center;background:var(--surface);border:1px solid var(--border);border-radius:10px;padding:5px}
.row.err{border-color:var(--red);background:rgba(251,73,52,.1)}.row.warn{border-color:var(--yellow)}
.row.flash{animation:fl 1.4s}
@keyframes fl{0%,60%{box-shadow:0 0 0 3px var(--accent)}100%{box-shadow:0 0 0 0 transparent}}
.row .num{flex:0 0 40px}
.row input,.row select{background:var(--bg);border:1px solid var(--border);border-radius:8px;padding:8px 9px;min-width:0}
.row input:focus,.row select:focus{outline:0;border-color:var(--accent)}
.row input:disabled,.row select:disabled{opacity:.75}
.row .name{flex:3 1 170px}.row .box,.row .sk{flex:0 0 96px}.row .type{flex:0 0 120px}
.row .loc{flex:2 1 120px;color:var(--purple)}.row .note{flex:3 1 140px;color:var(--dim)}
.bar{display:flex;gap:8px;margin-bottom:10px}
.bar input{flex:1;background:var(--surface);border:1px solid var(--border);border-radius:8px;padding:8px 10px}
.grid{display:grid;gap:0 14px;grid-template-columns:repeat(auto-fill,minmax(290px,1fr))}
#login{position:fixed;inset:0;background:var(--bg);display:flex;align-items:center;justify-content:center;padding:20px;z-index:20}
#login form{width:min(360px,100%);background:var(--surface);border:1px solid var(--border);border-radius:14px;padding:20px;display:flex;flex-direction:column;gap:10px}
#login h1{margin:0 0 4px;color:var(--accent);font-size:20px}
#login input{background:var(--bg);border:1px solid var(--border);border-radius:10px;padding:12px;font-size:18px}
#login .go{background:var(--accent);color:var(--ink);border:0;border-radius:10px;padding:12px;font-weight:800;cursor:pointer}
#err{color:var(--red);min-height:1.3em;font-size:14px}
#sheet{position:fixed;inset:0;background:rgba(0,0,0,.55);display:none;align-items:flex-end;justify-content:center;z-index:15}
#sheet.on{display:flex}
#sheet .in{width:min(560px,100%);max-height:80vh;background:var(--panel);border-radius:16px 16px 0 0;padding:12px;display:flex;flex-direction:column;gap:8px;padding-bottom:calc(12px + env(safe-area-inset-bottom))}
@media(min-width:700px){#sheet{align-items:center}#sheet .in{border-radius:16px}}
#sheet h3{margin:0;font-size:15px}
#sheet input{background:var(--bg);border:1px solid var(--border);border-radius:10px;padding:10px}
#sheet .opts{overflow:auto;display:flex;flex-direction:column;gap:4px}
#sheet .opts button{background:var(--surface);border:0;border-radius:8px;padding:11px 10px;text-align:left;cursor:pointer;display:flex;gap:8px}
#sheet .opts button small{color:var(--dim);margin-left:auto}
#toast{position:fixed;left:50%;bottom:calc(16px + env(safe-area-inset-bottom));transform:translateX(-50%);background:var(--surface2);border:1px solid var(--border);border-radius:99px;padding:9px 16px;opacity:0;transition:opacity .25s;pointer-events:none;z-index:30;max-width:92vw}
#toast.on{opacity:1}#toast.bad{border-color:var(--red)}
#banner{display:none;background:var(--red);color:var(--ink);text-align:center;padding:6px;font-weight:700;font-size:13px}
#banner.on{display:block}
</style></head>
<body>
<div id="login"><form id="lf" autocomplete="off">
<h1>Stage Box Manager</h1>
<div style="color:var(--dim)">Enter the access code shown on the host computer.</div>
<input id="pin" inputmode="numeric" pattern="[0-9]*" placeholder="Access code" autocomplete="off">
<input id="who" placeholder="Your name" maxlength="24" autocomplete="off">
<div id="err"></div>
<button class="go" type="submit">Join</button>
</form></div>

<div id="app" style="display:none">
<div id="banner">Connection lost. Reconnecting…</div>
<header>
 <div class="top"><span class="brand" id="evname">Patch</span><select id="actsel" aria-label="Act" title="Choose act"></select><input id="showname" aria-label="Act name">
  <span class="pill" id="users"></span><span class="pill" id="roleb"></span><span class="pill"><span class="dot" id="dot"></span><span id="conn">live</span></span></div>
 <nav id="nav"></nav>
</header>
<main>
 <section id="tab-overview"></section>
 <section id="tab-in"><div class="bar"><input id="q-in" type="search" placeholder="Filter inputs…"></div><div class="rows" id="rows-in"></div></section>
 <section id="tab-out"><div class="bar"><input id="q-out" type="search" placeholder="Filter outputs…"></div><div class="rows" id="rows-out"></div></section>
 <section id="tab-boxes"><div class="grid" id="boxes"></div></section>
</main>
</div>
<div id="sheet"><div class="in"><h3 id="sh-title"></h3><input id="sh-q" placeholder="Search…"><div class="opts" id="sh-opts"></div></div></div>
<div id="toast"></div>

<script>
(function(){
"use strict";
var $=function(s,r){return (r||document).querySelector(s)};
var NO="---",COLORS=["#83a598","#b8bb26","#fabd2f","#fe8019","#fb4934","#d3869b","#8ec07c","#458588","#d79921","#b16286","#689d6a","#cc7a3d"];
var TABS=[["overview","Overview"],["in","Inputs"],["out","Outputs"],["boxes","Stage Boxes"]];
var OUT_TYPES=["---","Aux","Auto-Tune IN","Record","Other"];
var S=null,issues=[],role="view",allowEdit=true,locked=false,acts=[],curAct="",evName="",pin="",myName="",es=null,tab="overview",users=[],hideEmpty=true,retry=null;
function el(t,c,x){var e=document.createElement(t);if(c)e.className=c;if(x!=null)e.textContent=x;return e}
function rows(k){return k==="in"?S.inputs:S.outputs}
function letters(n){var a=[];for(var i=0;i<n;i++)a.push(String.fromCharCode(65+i));return a}
function boxColor(b){return COLORS[(b.charCodeAt(0)-65)%COLORS.length]}
function mode(b,s){var d=S.boxes[b];return d?(d.socket_mode[s-1]||"IN"):"IN"}
function tag(k){return k==="in"?"I":"O"}
function pad(n){return (n<10?"0":"")+n}
function canEdit(){return role==="edit"&&allowEdit}
function usedMap(){var m={};["in","out"].forEach(function(k){rows(k).forEach(function(r,i){if(r.box!==NO&&r.socket>0){var key=r.box+":"+r.socket;if(!(key in m))m[key]=[k,i]}})});return m}
function problems(){var m={};issues.forEach(function(x){var key=x[1]+":"+x[2];if(m[key]!=="err")m[key]=x[0]==="error"?"err":"warn"});return m}
function toast(t,bad){var e=$("#toast");e.textContent=t;e.className="on"+(bad?" bad":"");clearTimeout(toast.t);toast.t=setTimeout(function(){e.className=""},2800)}
function setIf(inp,val,force){if(force||document.activeElement!==inp){if(inp.value!==val)inp.value=val}}
function setOptions(sel,opts,val,force){
  if(!force&&document.activeElement===sel)return;
  var sig=opts.map(function(o){return o[0]+"="+o[1]}).join("|");
  if(sel.dataset.sig!==sig){sel.textContent="";opts.forEach(function(o){var op=el("option",null,o[1]);op.value=o[0];sel.appendChild(op)});sel.dataset.sig=sig}
  sel.value=String(val)
}

/* ---------- connection ---------- */
function showLogin(msg){$("#login").style.display="flex";$("#app").style.display="none";$("#err").textContent=msg||"";if(es){es.close();es=null}}
function connect(p,n,quiet){
  pin=p;myName=n||"Guest";
  return fetch("/api/state?pin="+encodeURIComponent(pin)).then(function(r){
    if(r.status===401){showLogin(quiet?"The host changed the access code.":"That code is not right.");return null}
    if(r.status===429){showLogin("Too many wrong codes. Wait a minute and try again.");return null}
    if(!r.ok){throw new Error("http "+r.status)}
    return r.json()
  }).then(function(j){
    if(!j)return;
    role=j.role;try{localStorage.sbm_pin=pin;localStorage.sbm_name=myName}catch(e){}
    apply(j.data);$("#login").style.display="none";$("#app").style.display="block";openStream()
  }).catch(function(){
    if(quiet){retry=setTimeout(function(){connect(pin,myName,true)},3000)}else{showLogin("Could not reach the host. Is sharing on?")}
  })
}
function openStream(){
  if(es)es.close();
  es=new EventSource("/api/events?pin="+encodeURIComponent(pin)+"&name="+encodeURIComponent(myName));
  es.addEventListener("state",function(e){apply(JSON.parse(e.data));conn(true)});
  es.addEventListener("presence",function(e){users=JSON.parse(e.data);header()});
  es.addEventListener("activity",function(e){toast(JSON.parse(e.data).text)});
  es.onopen=function(){conn(true)};
  es.onerror=function(){conn(false);if(es&&es.readyState===2){es.close();es=null;clearTimeout(retry);retry=setTimeout(function(){connect(pin,myName,true)},3000)}}
}
function conn(ok){$("#dot").className="dot"+(ok?" on":"");$("#conn").textContent=ok?"live":"offline";$("#banner").className=ok?"":"on"}
function apply(d){S=d.state;issues=d.issues||[];locked=!!d.locked;allowEdit=d.allow_edit!==false&&!locked;acts=d.acts||[];curAct=d.current||"";evName=d.event||"";fillActs();render(false)}
function fillActs(){
  var sel=$("#actsel");
  if(acts.length<=1){sel.style.display="none";$("#evname").textContent="Patch"}
  else{sel.style.display="";$("#evname").textContent=evName||"Festival";
    var sig=acts.map(function(a){return a.id+a.name+a.start}).join("|");
    if(sel.dataset.sig!==sig){sel.dataset.sig=sig;sel.textContent="";acts.forEach(function(a){var o=el("option",null,a.name+"  ·  "+a.start);o.value=a.id;sel.appendChild(o)})}
    sel.value=curAct}
}

/* ---------- sending edits ---------- */
function send(op){
  if(!canEdit()){toast(locked?"The host has locked the patch":"You can only view this show",true);return Promise.resolve(false)}
  op.by=myName;
  return fetch("/api/op",{method:"POST",headers:{"Content-Type":"application/json","X-Pin":pin},body:JSON.stringify(op)})
   .then(function(r){return r.json().catch(function(){return {}}).then(function(j){
     if(!r.ok||!j.ok){toast(j.error||("Rejected ("+r.status+")"),true);render(true);return false}
     return true})})
   .catch(function(){toast("Offline: change not sent",true);render(true);return false})
}

/* ---------- rendering ---------- */
function header(){
  var sn=$("#showname");setIf(sn,S?S.show_name:"");sn.disabled=!canEdit();
  var n=users.length||1;$("#users").textContent="👥 "+n;$("#users").title=users.map(function(u){return u.name}).join(", ");
  var rb=$("#roleb");rb.textContent=locked?"🔒 locked":(canEdit()?"can edit":"view only");
}
function render(force){
  if(!S)return;header();
  if(tab==="overview")renderOverview();
  else if(tab==="in"||tab==="out")renderRows(tab,force);
  else renderBoxes();
}
function buildNav(){
  var nav=$("#nav");nav.textContent="";
  TABS.forEach(function(t){var b=el("button",t[0]===tab?"on":"",t[1]);b.onclick=function(){setTab(t[0])};nav.appendChild(b)})
}
function setTab(t){
  tab=t;try{localStorage.sbm_tab=t}catch(e){}
  document.querySelectorAll("main section").forEach(function(s){s.className=s.id==="tab-"+t?"on":""});
  buildNav();render(true);window.scrollTo(0,0)
}
function goChannel(k,i){
  setTab(k);var q=$("#q-"+k);q.value="";filter(k);
  var r=document.querySelector("#rows-"+k+" .row[data-i='"+i+"']");
  if(r){r.scrollIntoView({block:"center"});r.classList.remove("flash");void r.offsetWidth;r.classList.add("flash")}
}

function renderOverview(){
  var root=$("#tab-overview"),used=usedMap(),pr=problems();root.textContent="";
  var chips=el("div","chips");
  function chip(t){chips.appendChild(el("span","pill",t))}
  var pi=S.inputs.filter(function(r){return r.box!==NO&&r.socket>0}).length,po=S.outputs.filter(function(r){return r.box!==NO&&r.socket>0}).length;
  chip(pi+"/"+S.inputs.length+" inputs patched");chip(po+"/"+S.outputs.length+" outputs patched");
  chip(issues.length?issues.length+" problem"+(issues.length>1?"s":""):"no problems");
  var lb=el("label");var cb=el("input");cb.type="checkbox";cb.checked=hideEmpty;cb.onchange=function(){hideEmpty=cb.checked;renderOverview()};lb.appendChild(cb);lb.appendChild(document.createTextNode(" Hide empty"));chips.appendChild(lb);
  root.appendChild(chips);
  var g=el("div","ov");
  var cIn=el("div","c-in"),cBox=el("div","c-boxes"),cOut=el("div","c-out");
  cIn.appendChild(el("h2",null,"Inputs"));cBox.appendChild(el("h2",null,"Stage box labels"));cOut.appendChild(el("h2",null,"Outputs"));
  [["in",cIn],["out",cOut]].forEach(function(p){
    var k=p[0],list=el("div","list");
    rows(k).forEach(function(r,i){
      var patched=r.box!==NO&&r.socket>0;
      if(hideEmpty&&!r.name&&!r.location&&!r.note&&!patched)return;
      var it=el("div","item"+(pr[k+":"+i]?" "+pr[k+":"+i]:""));
      var n=el("span","num",pad(i+1));n.style.background=k==="in"?COLORS[Math.floor(i/8)%COLORS.length]:"var(--accent2)";
      it.appendChild(n);it.appendChild(el("span","t",r.name||"—"));
      if(r.location)it.appendChild(el("span","l",r.location));
      it.appendChild(el("span","p",patched?r.box+" · S"+pad(r.socket):"—"));
      it.onclick=function(){goChannel(k,i)};list.appendChild(it)
    });
    p[1].appendChild(list)
  });
  letters(S.config.boxes).forEach(function(b){
    var c=el("div","card"),hd=el("div","hd");hd.style.background=boxColor(b);hd.appendChild(el("span",null,S.boxes[b].name));hd.appendChild(el("b",null,b));c.appendChild(hd);
    for(var s=1;s<=S.config.sockets;s++){
      var m=mode(b,s),o=used[b+":"+s],row=el("div","sock");
      var bd=el("span","badge",pad(s));bd.style.background=m==="IN"?"var(--green)":"var(--accent2)";row.appendChild(bd);
      var t=el("span","t");
      if(o){var r=rows(o[0])[o[1]];t.appendChild(el("b",null,tag(o[0])+pad(o[1]+1)+" "));t.appendChild(document.createTextNode(r.name||"(unnamed)"));
        t.style.color=o[0]==="in"?"var(--accent)":"var(--accent2)";(function(oo){row.style.cursor="pointer";row.onclick=function(){goChannel(oo[0],oo[1])}})(o)}
      else{t.textContent="–";t.style.color="var(--dim)"}
      t.style.flex="1";t.style.minWidth="0";t.style.overflow="hidden";t.style.textOverflow="ellipsis";t.style.whiteSpace="nowrap";row.appendChild(t);c.appendChild(row)
    }
    cBox.appendChild(c)
  });
  g.appendChild(cIn);g.appendChild(cBox);g.appendChild(cOut);root.appendChild(g)
}

function socketOptions(kind,i,r,used){
  var o=[["0","—"]];if(r.box===NO)return o;
  var want=kind==="in"?"IN":"OUT";
  for(var s=1;s<=S.config.sockets;s++){
    if(mode(r.box,s)!==want)continue;var u=used[r.box+":"+s];
    if(!u||(u[0]===kind&&u[1]===i))o.push([String(s),"S"+pad(s)])
  }
  return o
}
function renderRows(kind,force){
  var cont=$("#rows-"+kind),list=rows(kind),ed=canEdit();
  var sig=kind+"|"+list.length+"|"+S.config.boxes+"|"+ed;
  if(cont.dataset.sig!==sig){
    cont.textContent="";cont.dataset.sig=sig;
    list.forEach(function(r,i){
      var row=el("div","row");row.dataset.i=i;
      var n=el("span","num",pad(i+1));row.appendChild(n);
      var name=el("input","name");name.placeholder=(kind==="in"?"Input ":"Output ")+pad(i+1);name.autocomplete="off";row.appendChild(name);
      var type=null;
      if(kind==="out"){type=el("select","type");OUT_TYPES.forEach(function(t){var o=el("option",null,t==="---"?"Type —":t);o.value=t;type.appendChild(o)});row.appendChild(type)}
      var box=el("select","box"),bo=el("option",null,"Box —");bo.value=NO;box.appendChild(bo);
      letters(S.config.boxes).forEach(function(b){var o=el("option",null,"Box "+b);o.value=b;box.appendChild(o)});row.appendChild(box);
      var sk=el("select","sk");row.appendChild(sk);
      var loc=el("input","loc");loc.placeholder="Location";loc.autocomplete="off";row.appendChild(loc);
      var note=el("input","note");note.placeholder="Note";note.autocomplete="off";row.appendChild(note);
      [name,loc,note].forEach(function(inp){
        var key=inp===name?"name":inp===loc?"location":"note";
        inp.onchange=function(){send({op:"set",kind:kind,row:i,key:key,value:inp.value})};
        inp.onkeydown=function(e){if(e.key==="Enter")inp.blur()}
      });
      if(type)type.onchange=function(){send({op:"set",kind:kind,row:i,key:"type",value:type.value})};
      box.onchange=function(){send({op:"set",kind:kind,row:i,key:"box",value:box.value})};
      sk.onchange=function(){send({op:"set",kind:kind,row:i,key:"socket",value:parseInt(sk.value,10)})};
      cont.appendChild(row)
    });
    filter(kind)
  }
  var used=usedMap(),pr=problems();
  [].forEach.call(cont.children,function(row,i){
    var r=list[i];if(!r)return;
    var n=row.querySelector(".num");n.style.background=kind==="in"?COLORS[Math.floor(i/8)%COLORS.length]:"var(--accent2)";
    row.className="row"+(pr[kind+":"+i]?" "+pr[kind+":"+i]:"")+(row.classList.contains("flash")?" flash":"");
    setIf(row.querySelector(".name"),r.name,force);setIf(row.querySelector(".loc"),r.location,force);setIf(row.querySelector(".note"),r.note,force);
    var t=row.querySelector(".type");if(t&&(force||document.activeElement!==t))t.value=r.type;
    var b=row.querySelector(".box");if(force||document.activeElement!==b)b.value=r.box;
    setOptions(row.querySelector(".sk"),socketOptions(kind,i,r,used),r.socket,force);
    [].forEach.call(row.querySelectorAll("input,select"),function(x){x.disabled=!ed})
  })
}
function filter(kind){
  var q=$("#q-"+kind).value.trim().toLowerCase(),list=rows(kind);
  [].forEach.call($("#rows-"+kind).children,function(row,i){
    var r=list[i];if(!r)return;
    var hay=(r.name+" "+r.location+" "+r.note+" "+r.box+r.socket+" "+(i+1)+" "+tag(kind)+pad(i+1)).toLowerCase();
    row.style.display=(!q||hay.indexOf(q)>=0)?"":"none"
  })
}

function renderBoxes(){
  var root=$("#boxes"),used=usedMap(),ed=canEdit();root.textContent="";
  letters(S.config.boxes).forEach(function(b){
    var c=el("div","card"),hd=el("div","hd");hd.style.background=boxColor(b);
    var nm=el("input");nm.value=S.boxes[b].name;nm.disabled=!ed;nm.onchange=function(){send({op:"box_name",box:b,value:nm.value})};
    hd.appendChild(nm);hd.appendChild(el("b",null,b));c.appendChild(hd);
    for(var s=1;s<=S.config.sockets;s++){(function(s){
      var m=mode(b,s),o=used[b+":"+s],row=el("div","sock");
      var bd=el("span","badge",pad(s));bd.style.background=m==="IN"?"var(--green)":"var(--accent2)";row.appendChild(bd);
      var md;
      if(s>S.config.fixed){md=el("button","mode",m);md.style.background=m==="IN"?"var(--green)":"var(--accent2)";md.disabled=!ed;
        md.onclick=function(){
          if(o&&!confirm("Switching "+b+" S"+pad(s)+" will unpatch "+tag(o[0])+pad(o[1]+1)+". Continue?"))return;
          send({op:"toggle_mode",box:b,socket:s})}}
      else{md=el("span","mode fixed","IN")}
      row.appendChild(md);
      var slot=el("button","slot");
      if(o){var r=rows(o[0])[o[1]];slot.className="slot "+o[0];slot.textContent=tag(o[0])+pad(o[1]+1)+"  "+(r.name||"(unnamed)");slot.onclick=function(){occupied(b,s,o)}}
      else{slot.className="slot free";slot.textContent=ed?"free · tap to patch":"free";slot.onclick=function(){if(ed)pick(b,s)}}
      row.appendChild(slot);c.appendChild(row)
    })(s)}
    root.appendChild(c)
  })
}

/* ---------- bottom sheet ---------- */
function sheet(title,items,search){
  var sh=$("#sheet"),q=$("#sh-q"),box=$("#sh-opts");$("#sh-title").textContent=title;q.style.display=search?"":"none";q.value="";
  function draw(){
    box.textContent="";var t=q.value.trim().toLowerCase();
    items.forEach(function(it){
      if(t&&(it.label+" "+(it.sub||"")).toLowerCase().indexOf(t)<0)return;
      var b=el("button");b.appendChild(el("span",null,it.label));if(it.sub)b.appendChild(el("small",null,it.sub));
      b.onclick=function(){close();it.run()};box.appendChild(b)
    })
  }
  function close(){sh.className=""}
  q.oninput=draw;sh.onclick=function(e){if(e.target===sh)close()};draw();sh.className="on";if(search)setTimeout(function(){q.focus()},50)
}
function pick(b,s){
  var kind=mode(b,s)==="IN"?"in":"out",items=[],later=[];
  rows(kind).forEach(function(r,i){
    var patched=r.box!==NO&&r.socket>0,it={label:tag(kind)+pad(i+1)+"  "+(r.name||"(unnamed)"),sub:patched?r.box+" S"+pad(r.socket):"",run:function(){send({op:"patch",kind:kind,row:i,box:b,socket:s})}};
    (patched?later:items).push(it)
  });
  sheet("Patch to "+b+" S"+pad(s),items.concat(later),true)
}
function occupied(b,s,o){
  var r=rows(o[0])[o[1]],items=[{label:"Go to "+tag(o[0])+pad(o[1]+1)+" "+(r.name||""),run:function(){goChannel(o[0],o[1])}}];
  if(canEdit()){items.push({label:"Replace with another channel…",run:function(){pick(b,s)}});items.push({label:"Unpatch",run:function(){send({op:"unpatch",kind:o[0],row:o[1]})}})}
  sheet(b+" S"+pad(s),items,false)
}

/* ---------- boot ---------- */
$("#lf").onsubmit=function(e){e.preventDefault();var p=$("#pin").value.trim(),n=$("#who").value.trim();if(!p){$("#err").textContent="Enter the code";return}connect(p,n,false)};
$("#showname").onchange=function(){send({op:"show_name",value:$("#showname").value})};
$("#actsel").onchange=function(){var id=$("#actsel").value;fetch("/api/op",{method:"POST",headers:{"Content-Type":"application/json","X-Pin":pin},body:JSON.stringify({op:"select_act",act:id,by:myName})}).then(function(r){return r.json()}).catch(function(){})};
$("#q-in").oninput=function(){filter("in")};$("#q-out").oninput=function(){filter("out")};
document.addEventListener("keydown",function(e){if(e.key==="Escape")$("#sheet").className=""});
(function boot(){
  var h=location.hash.replace(/^#/,""),m=/(?:^|&)pin=(\d+)/.exec(h),saved="",name="";
  try{saved=localStorage.sbm_pin||"";name=localStorage.sbm_name||"";tab=localStorage.sbm_tab||"overview"}catch(e){}
  if(!TABS.some(function(t){return t[0]===tab}))tab="overview";
  $("#who").value=name;buildNav();
  document.querySelectorAll("main section").forEach(function(s){s.className=s.id==="tab-"+tab?"on":""});
  var p=m?m[1]:saved;
  if(m){try{history.replaceState(null,"",location.pathname)}catch(e){}}
  if(p){$("#pin").value=p;connect(p,name||"Guest",false)}
  else{
    // try joining with no code first (host may allow link-only join); fall back to the code screen
    fetch("/api/state?pin=").then(function(r){
      if(r.ok){connect("",name||"Guest",false)}else{showLogin("")}
    }).catch(function(){showLogin("")})
  }
})();
})();
</script>
</body></html>
"""


class _Job:
    __slots__ = ("fn", "event", "result", "error")

    def __init__(self, fn) -> None:
        self.fn, self.event, self.result, self.error = fn, threading.Event(), None, None


class MainThreadCall(QObject):
    """Lets web-server threads run a function on the Qt main thread and wait for the result."""
    _sig = Signal(object)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._sig.connect(self._run, Qt.ConnectionType.QueuedConnection)

    def _run(self, job: _Job) -> None:
        try:
            job.result = job.fn()
        except Exception as ex:                                     # noqa: BLE001
            job.error = ex
        job.event.set()

    def call(self, fn, timeout: float = 6.0):
        job = _Job(fn)
        self._sig.emit(job)
        if not job.event.wait(timeout):
            raise TimeoutError("host is busy")
        if job.error:
            raise job.error
        return job.result


class LiveClient:
    def __init__(self, cid: int, name: str, role: str, addr: str) -> None:
        self.id, self.name, self.role, self.addr = cid, name, role, addr
        self.q: queue.Queue = queue.Queue(maxsize=200)
        self.since = time.time()

    def push(self, event: str, data) -> None:
        try:
            self.q.put_nowait((event, data))
        except queue.Full:                      # slow client: drop the oldest message
            try:
                self.q.get_nowait()
                self.q.put_nowait((event, data))
            except (queue.Empty, queue.Full):
                pass


# Common gateway ranges phones hand out when sharing their connection (hotspot / USB tethering).
HOTSPOT_PREFIXES = ("172.20.10.", "192.168.43.", "192.168.137.", "172.16.", "25.")


def _label_ip(ip: str) -> str:
    if ip.startswith("172.20.10.") or ip.startswith("192.168.43.") or ip.startswith("192.168.137."):
        return "Phone hotspot"
    if ip.startswith(("192.168.", "10.")):
        return "Wi-Fi / LAN"
    if ip.startswith("127."):
        return "This computer only"
    return "Network"


def _primary_ip() -> str | None:
    """The address on the interface with the default route — i.e. the network the laptop is
    actually using right now (the hotspot, when joined to one). This is the address to share."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))                # no packet is sent; just picks the main interface
        ip = s.getsockname()[0]
        s.close()
        return None if ip.startswith("127.") else ip
    except OSError:
        return None


def lan_addresses() -> list:
    """Returns [(ip, label)]. The active interface is first and marked “use this”."""
    primary = _primary_ip()
    ips: list = [primary] if primary else []
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if ip not in ips:
                ips.append(ip)
    except OSError:
        pass
    out = []
    for ip in ips:
        if ip.startswith("127.") or ip.startswith("169.254."):
            continue
        label = _label_ip(ip)
        if ip == primary:
            label += "  ·  use this"
        out.append((ip, label))
    return out or [("127.0.0.1", "This computer only")]


def new_pin() -> str:
    return f"{secrets.randbelow(10 ** 6):06d}"


class LiveServer(QObject):
    clientsChanged = Signal()
    activity = Signal(str)
    runningChanged = Signal(bool)

    def __init__(self, doc: Doc, parent=None) -> None:
        super().__init__(parent)
        self.doc = doc
        self.call = MainThreadCall(self)
        self.httpd = None
        self.thread: threading.Thread | None = None
        self.port = 0
        self.edit_pin = ""
        self.view_pin = ""
        self.allow_edit = True
        self.require_code = True
        self._clients: dict = {}
        self._lock = threading.Lock()
        self._next_id = 1
        self._latest = "{}"
        self._fails: dict = {}
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(40)
        self._timer.timeout.connect(self.push_state)
        doc.changed.connect(self._on_doc_changed)
        doc.lockChanged.connect(self._on_doc_changed)

    # ---- lifecycle ----
    @property
    def running(self) -> bool:
        return self.httpd is not None

    def start(self, port: int, edit_pin: str, view_pin: str, require_code: bool = True) -> None:
        if self.running:
            return
        self.edit_pin, self.view_pin, self.require_code = edit_pin, view_pin, require_code
        httpd = ThreadingHTTPServer(("0.0.0.0", port), make_handler(self))      # may raise OSError
        httpd.daemon_threads = True
        self.httpd, self.port = httpd, httpd.server_address[1]
        self.push_state()
        self.thread = threading.Thread(target=httpd.serve_forever, kwargs={"poll_interval": 0.2}, daemon=True)
        self.thread.start()
        self.runningChanged.emit(True)

    def stop(self) -> None:
        if not self.running:
            return
        httpd, self.httpd = self.httpd, None
        with self._lock:
            clients = list(self._clients.values())
        for c in clients:
            c.q.put(None)
        httpd.shutdown()
        httpd.server_close()
        if self.thread:
            self.thread.join(timeout=2)
        with self._lock:
            self._clients.clear()
        self.runningChanged.emit(False)
        self.clientsChanged.emit()

    # ---- state broadcast ----
    def _on_doc_changed(self) -> None:
        if self.running:
            self._timer.start()

    def push_state(self) -> None:
        if not self.running:
            return
        doc = self.doc
        acts = [{"id": a.id, "name": a.name, "day": a.day, "stage": a.stage, "start": a.start, "status": a.status}
                for a in doc.sorted_acts()]
        payload = {"rev": doc.rev, "allow_edit": self.allow_edit, "locked": doc.locked,
                   "event": doc.ev["name"], "acts": acts, "current": doc.act.id,
                   "day_label": doc.day_label(doc.act.day), "state": doc.state.to_json(),
                   "issues": [list(i) for i in doc.issues]}
        self._latest = json.dumps(payload, separators=(",", ":"))
        for c in self._client_list():
            c.push("state", self._latest)

    def _client_list(self) -> list:
        with self._lock:
            return list(self._clients.values())

    def users(self) -> list:
        return [{"id": 0, "name": "Host", "role": "host"}] + \
               [{"id": c.id, "name": c.name, "role": c.role} for c in self._client_list()]

    def _broadcast(self, event: str, data: str) -> None:
        for c in self._client_list():
            c.push(event, data)

    def add_client(self, name: str, role: str, addr: str) -> LiveClient:
        with self._lock:
            cid, self._next_id = self._next_id, self._next_id + 1
            c = LiveClient(cid, name, role, addr)
            self._clients[cid] = c
        self._broadcast("presence", json.dumps(self.users()))
        self.clientsChanged.emit()
        return c

    def remove_client(self, c: LiveClient) -> None:
        with self._lock:
            self._clients.pop(c.id, None)
        if self.running:
            self._broadcast("presence", json.dumps(self.users()))
        self.clientsChanged.emit()

    def set_allow_edit(self, value: bool) -> None:
        self.allow_edit = value
        self.push_state()

    def set_require_code(self, value: bool) -> None:
        self.require_code = value

    # ---- security ----
    def check_pin(self, ip: str, pin: str):
        """Returns 'edit', 'view', 'locked' or None."""
        now = time.time()
        with self._lock:
            _cnt, until = self._fails.get(ip, (0, 0.0))
            if until > now:
                return "locked"
        if not self.require_code:
            return "edit"
        role = None
        try:
            if hmac.compare_digest(pin.encode(), self.edit_pin.encode()):
                role = "edit"
            elif self.view_pin and hmac.compare_digest(pin.encode(), self.view_pin.encode()):
                role = "view"
        except Exception:                                           # noqa: BLE001
            role = None
        with self._lock:
            if role:
                self._fails.pop(ip, None)
            else:
                cnt = self._fails.get(ip, (0, 0.0))[0] + 1
                self._fails[ip] = (0, now + 60) if cnt >= 8 else (cnt, 0.0)
        return role

    # ---- edits coming from guests (always executed on the Qt main thread) ----
    def apply_op(self, op: dict, who: str) -> dict:
        doc = self.doc
        name = op.get("op")
        if name == "select_act":                       # view action: allowed even when locked
            if doc.act_by_id(op.get("act")):
                doc.select_act(op["act"])
                return {"ok": True, "rev": doc.rev}
            return {"ok": False, "error": "That act no longer exists"}
        st = doc.state
        if doc.locked:
            return {"ok": False, "error": "The patch is locked by the host"}

        def ed(text: str, fn) -> bool:
            return doc.edit(text, fn, who=who, log=False)
        try:
            if name == "set":
                kind, row, key, val = op["kind"], int(op["row"]), op["key"], op["value"]
                if kind not in ("in", "out") or not 0 <= row < len(st.rows(kind)):
                    return {"ok": False, "error": "That channel no longer exists"}
                if key not in ("name", "location", "note", "type", "box", "socket"):
                    return {"ok": False, "error": "Unknown field"}
                if key == "socket":
                    val = int(val)
                elif key in ("name", "location", "note"):
                    val = str(val)[:120]
                res = [False]
                ed(f"{who}: edit", lambda s: res.__setitem__(0, s.set_field(kind, row, key, val)))
                if not res[0]:
                    return {"ok": False, "error": "That socket is not available"}
                what = {"name": "renamed", "location": "set location of", "note": "edited note of",
                        "type": "changed type of", "box": "moved", "socket": "patched"}[key]
                self._announce(who, f"{what} {tag_of(kind)}{row + 1:02d}")
            elif name == "patch":
                kind, row, box, sock = op["kind"], int(op["row"]), op["box"], int(op["socket"])
                if kind not in ("in", "out") or not 0 <= row < len(st.rows(kind)):
                    return {"ok": False, "error": "That channel no longer exists"}
                if not st.socket_free(kind, box, sock, me=(kind, row)):
                    return {"ok": False, "error": "That socket was just taken"}
                ed(f"{who}: patch", lambda s: s.patch(kind, row, box, sock))
                self._announce(who, f"patched {tag_of(kind)}{row + 1:02d} → {box} S{sock:02d}")
            elif name == "unpatch":
                kind, row = op["kind"], int(op["row"])
                if kind not in ("in", "out") or not 0 <= row < len(st.rows(kind)):
                    return {"ok": False, "error": "That channel no longer exists"}
                ed(f"{who}: unpatch", lambda s: s.unpatch(kind, row))
                self._announce(who, f"unpatched {tag_of(kind)}{row + 1:02d}")
            elif name == "toggle_mode":
                box, sock = op["box"], int(op["socket"])
                if box not in st.boxes or not st.fixed_in < sock <= st.n_sockets:
                    return {"ok": False, "error": "That socket can't be switched"}
                ed(f"{who}: switch socket", lambda s: s.toggle_mode(box, sock))
                self._announce(who, f"switched {box} S{sock:02d}")
            elif name == "box_name":
                box, val = op["box"], str(op["value"]).strip()[:40] or f"Box {op['box']}"
                if box not in st.boxes:
                    return {"ok": False, "error": "Unknown box"}
                ed(f"{who}: rename box", lambda s: s.boxes[box].__setitem__("name", val))
                self._announce(who, f"renamed box {box} to “{val}”")
            elif name == "show_name":
                val = str(op["value"]).strip()[:80] or "Untitled Show"
                ed(f"{who}: rename show", lambda s: setattr(s, "show_name", val))
                self._announce(who, f"renamed the show to “{val}”")
            else:
                return {"ok": False, "error": "Unknown action"}
        except (KeyError, ValueError, TypeError):
            return {"ok": False, "error": "Bad request"}
        return {"ok": True, "rev": doc.rev}

    def _announce(self, who: str, text: str) -> None:
        self.doc.log(who, text)
        self.activity.emit(f"{who} {text}")
        self._broadcast("activity", json.dumps({"text": f"{who} {text}"}))


def make_handler(srv: LiveServer):
    class Handler(BaseHTTPRequestHandler):
        server_version = "StageBoxLive"

        def log_message(self, *args) -> None:
            pass

        def _send(self, code: int, body: bytes, ctype: str = "application/json") -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, code: int, obj) -> None:
            self._send(code, json.dumps(obj).encode())

        def _role(self, qs: dict):
            pin = self.headers.get("X-Pin") or (qs.get("pin") or [""])[0]
            return srv.check_pin(self.client_address[0], pin)

        def _deny(self, role) -> None:
            if role == "locked":
                self._json(429, {"ok": False, "error": "Too many wrong codes. Try again in a minute."})
            else:
                self._json(401, {"ok": False, "error": "Wrong code"})

        def do_GET(self) -> None:                                   # noqa: N802
            u = urlparse(self.path)
            qs = parse_qs(u.query)
            if u.path in ("/", "/index.html"):
                return self._send(200, WEB_CLIENT.encode("utf-8"), "text/html; charset=utf-8")
            if u.path == "/api/state":
                role = self._role(qs)
                if role not in ("edit", "view"):
                    return self._deny(role)
                return self._send(200, ('{"role":"%s","data":%s}' % (role, srv._latest)).encode())
            if u.path == "/api/events":
                role = self._role(qs)
                if role not in ("edit", "view"):
                    return self._deny(role)
                name = re.sub(r"[^\w .'\-]", "", (qs.get("name") or [""])[0]).strip()[:24] or "Guest"
                return self._stream(role, name)
            self._json(404, {"ok": False, "error": "Not found"})

        def _stream(self, role: str, name: str) -> None:
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Accel-Buffering", "no")
            self.end_headers()
            client = srv.add_client(name, role, self.client_address[0])
            try:
                self.wfile.write(b"retry: 2000\n\n")
                client.push("state", srv._latest)
                client.push("presence", json.dumps(srv.users()))
                while True:
                    try:
                        item = client.q.get(timeout=12)
                    except queue.Empty:
                        self.wfile.write(b": ping\n\n")
                        self.wfile.flush()
                        continue
                    if item is None:
                        break
                    event, data = item
                    self.wfile.write(f"event: {event}\ndata: {data}\n\n".encode("utf-8"))
                    self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
                pass
            finally:
                srv.remove_client(client)

        def do_POST(self) -> None:                                  # noqa: N802
            u = urlparse(self.path)
            if u.path != "/api/op":
                return self._json(404, {"ok": False, "error": "Not found"})
            role = self._role(parse_qs(u.query))
            if role not in ("edit", "view"):
                return self._deny(role)
            if role != "edit" or not srv.allow_edit:
                return self._json(403, {"ok": False, "error": "Editing is turned off for you"})
            try:
                n = min(int(self.headers.get("Content-Length", "0")), 65536)
                op = json.loads(self.rfile.read(n).decode("utf-8"))
                if not isinstance(op, dict):
                    raise ValueError
            except (ValueError, UnicodeDecodeError):
                return self._json(400, {"ok": False, "error": "Bad request"})
            who = re.sub(r"[^\w .'\-]", "", str(op.get("by", ""))).strip()[:24] or "Guest"
            try:
                res = srv.call.call(lambda: srv.apply_op(op, who))
            except TimeoutError:
                return self._json(503, {"ok": False, "error": "The host is busy, try again"})
            self._json(200, res)

    return Handler


def qr_pixmap(text: str, size: int = 190):
    """QR code via the optional `segno` package (pip install segno). Returns None if unavailable."""
    try:
        import segno
    except ImportError:
        return None
    matrix = segno.make(text, error="m").matrix
    n, border = len(matrix), 2
    scale = max(1, size // (n + 2 * border))
    side = (n + 2 * border) * scale
    img = QImage(side, side, QImage.Format.Format_RGB32)
    img.fill(QColor("#ffffff"))
    p = QPainter(img)
    for y, row in enumerate(matrix):
        for x, v in enumerate(row):
            if v:
                p.fillRect((x + border) * scale, (y + border) * scale, scale, scale, QColor("#000000"))
    p.end()
    return QPixmap.fromImage(img)


class ShareDialog(QDialog):
    """One screen: start sharing, show a big QR + link, pick the network address, and
    see who is connected. Works for same-Wi-Fi and phone-hotspot alike."""

    def __init__(self, win: "MainWindow") -> None:
        super().__init__(win)
        self.win, self.live = win, win.live
        self.setWindowTitle("Share with phones & other computers")
        self.setMinimumWidth(680)
        s = win.settings
        self.live.allow_edit = str(s.value("live/allow_edit", "true")) == "true"
        self.live.require_code = str(s.value("live/require_code", "true")) == "true"
        self.edit_pin = str(s.value("live/edit_pin", "")) or new_pin()
        self.view_pin = str(s.value("live/view_pin", "")) or new_pin()
        lay = QVBoxLayout(self)
        lay.setSpacing(12)

        head = QHBoxLayout()
        self.toggle = QPushButton("Start sharing")
        self.toggle.setObjectName("Primary")
        self.toggle.setMinimumHeight(38)
        self.toggle.clicked.connect(self._toggle)
        self.status = QLabel("")
        self.status.setTextFormat(Qt.TextFormat.RichText)
        head.addWidget(self.toggle)
        head.addSpacing(12)
        head.addWidget(self.status)
        head.addStretch(1)
        lay.addLayout(head)

        body = QHBoxLayout()
        body.setSpacing(18)
        # left: QR
        qr_col = QVBoxLayout()
        self.qr = QLabel("")
        self.qr.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.qr.setFixedSize(260, 260)
        self.qr.setObjectName("Card")
        qr_col.addWidget(self.qr)
        self.scan_hint = QLabel("Point a phone camera at the code")
        self.scan_hint.setObjectName("Dim")
        self.scan_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        qr_col.addWidget(self.scan_hint)
        body.addLayout(qr_col)

        # right: options
        right = QVBoxLayout()
        right.setSpacing(8)
        right.addWidget(QLabel("Network"))
        self.addr = QComboBox()
        self.addr.currentIndexChanged.connect(self._update_link)
        right.addWidget(self.addr)
        self.addr_hint = QLabel("")
        self.addr_hint.setObjectName("Dim")
        self.addr_hint.setWordWrap(True)
        right.addWidget(self.addr_hint)

        right.addSpacing(6)
        self.mode = QComboBox()
        self.mode.addItems(["Link for guests who can edit", "Link for view-only guests"])
        self.mode.currentIndexChanged.connect(self._update_link)
        right.addWidget(self.mode)
        self.link = QLineEdit()
        self.link.setReadOnly(True)
        right.addWidget(self.link)
        btns = QHBoxLayout()
        copy = QPushButton("Copy link")
        copy.clicked.connect(lambda: (QApplication.clipboard().setText(self.link.text()), win.toast("Link copied")))
        refresh = QPushButton("Refresh")
        refresh.setToolTip("Re-detect addresses after switching Wi-Fi / hotspot")
        refresh.clicked.connect(self._sync)
        trouble = QPushButton("Having trouble?")
        trouble.clicked.connect(self._help)
        btns.addWidget(copy)
        btns.addWidget(refresh)
        btns.addWidget(trouble)
        btns.addStretch(1)
        right.addLayout(btns)

        right.addSpacing(6)
        self.require = QCheckBox("Require an access code to join")
        self.require.setChecked(self.live.require_code)
        self.require.toggled.connect(self._require_toggled)
        right.addWidget(self.require)
        self.code_lbl = QLabel("")
        self.code_lbl.setTextFormat(Qt.TextFormat.RichText)
        self.code_lbl.setWordWrap(True)
        right.addWidget(self.code_lbl)
        self.newc = QPushButton("New codes")
        self.newc.clicked.connect(self._new_codes)
        self.allow = QCheckBox("Guests can edit (uncheck for view-only event)")
        self.allow.setChecked(self.live.allow_edit)
        self.allow.toggled.connect(self._allow_toggled)
        right.addWidget(self.newc)
        right.addWidget(self.allow)
        row2 = QHBoxLayout()
        row2.addWidget(QLabel("Port"))
        self.port = QSpinBox()
        self.port.setRange(1024, 65535)
        self.port.setValue(int(s.value("live/port", 8765)))
        row2.addWidget(self.port)
        row2.addStretch(1)
        right.addLayout(row2)
        right.addStretch(1)
        body.addLayout(right, 1)
        lay.addLayout(body)

        cap = QLabel("CONNECTED")
        cap.setObjectName("Caption")
        lay.addWidget(cap)
        self.users = QListWidget()
        self.users.setMaximumHeight(110)
        lay.addWidget(self.users)
        note = QLabel("On the same Wi-Fi, guests just scan the code. Using a phone's hotspot works too — connect this "
                      "computer to the hotspot first, then pick the “Phone hotspot” address. Traffic on the local "
                      "network isn't encrypted, so only share with your crew. Your firewall may ask to allow the app "
                      "the first time.")
        note.setWordWrap(True)
        note.setObjectName("Dim")
        lay.addWidget(note)

        self.live.clientsChanged.connect(self._refresh_users)
        self.live.runningChanged.connect(self._sync)
        self._sync()

    def _toggle(self) -> None:
        if self.live.running:
            self.live.stop()
            return
        try:
            self.live.start(self.port.value(), self.edit_pin, self.view_pin, self.require.isChecked())
        except OSError as ex:
            QMessageBox.warning(self, "Could not start", f"Port {self.port.value()} is not available.\n\n{ex}")
            return
        self.win.settings.setValue("live/port", self.port.value())
        self.win.settings.setValue("live/edit_pin", self.edit_pin)
        self.win.settings.setValue("live/view_pin", self.view_pin)

    def _allow_toggled(self, v: bool) -> None:
        self.win.settings.setValue("live/allow_edit", "true" if v else "false")
        self.live.set_allow_edit(v)

    def _require_toggled(self, v: bool) -> None:
        self.win.settings.setValue("live/require_code", "true" if v else "false")
        self.live.set_require_code(v)
        self._update_link()

    def _new_codes(self) -> None:
        self.edit_pin, self.view_pin = new_pin(), new_pin()
        self.win.settings.setValue("live/edit_pin", self.edit_pin)
        self.win.settings.setValue("live/view_pin", self.view_pin)
        if self.live.running:
            self.live.edit_pin, self.live.view_pin = self.edit_pin, self.view_pin
        self._update_link()

    def _sync(self) -> None:
        run = self.live.running
        self.toggle.setText("Stop sharing" if run else "Start sharing")
        self.port.setEnabled(not run)
        self.addr.blockSignals(True)
        self.addr.clear()
        if run:
            for ip, label in lan_addresses():
                self.addr.addItem(f"{label}   ({ip})", ip)
            hot = next((i for i in range(self.addr.count()) if "hotspot" in self.addr.itemText(i).lower()), -1)
            if hot >= 0:
                self.addr.setCurrentIndex(hot)
        self.addr.blockSignals(False)
        self.status.setText(f'<span style="color:{T["green"] if run else T["dim"]};font-weight:700">'
                            f'{"●  Sharing is ON" if run else "○  Not sharing yet"}</span>')
        self._update_link()
        self._refresh_users()

    def _update_link(self) -> None:
        run = self.live.running
        for w in (self.mode, self.addr, self.link, self.require, self.allow, self.newc):
            w.setEnabled(run)
        need = self.require.isChecked()
        self.newc.setVisible(need)
        pin = self.edit_pin if self.mode.currentIndex() == 0 else self.view_pin
        ip = self.addr.currentData() or ""
        base = f"http://{ip}:{self.live.port}/" if run and ip else ""
        url = base + (f"#pin={pin}" if base and need else "")
        self.link.setText(url)
        lbl = self.addr.currentText().lower()
        if "hotspot" in lbl:
            self.addr_hint.setText("Phones joined to this hotspot can reach the laptop at this address.")
        elif run and ip.startswith("127."):
            self.addr_hint.setText("Only this computer can open this address. Connect to Wi-Fi or a hotspot to let "
                                   "others join.")
        else:
            self.addr_hint.setText("Guests must be on this same Wi-Fi / network.")
        if need:
            self.code_lbl.setText(f'Edit code <b style="font-size:15pt;letter-spacing:2px">{self.edit_pin}</b> '
                                  f'&nbsp;·&nbsp; View code <b style="font-size:15pt;letter-spacing:2px">{self.view_pin}</b>')
            self.scan_hint.setText("Scan to join — no typing. Or share the link + code.")
        else:
            self.code_lbl.setText('<span style="color:%s">Anyone with the link can join and edit — no code.</span>' % T["yellow"])
            self.scan_hint.setText("Scan to join instantly — no code needed.")
        pm = qr_pixmap(url, 250) if url else None
        if pm:
            self.qr.setPixmap(pm)
        elif url:
            self.qr.setPixmap(QPixmap())
            self.qr.setText("QR needs the “segno” package\n(pip install segno)\n\nUse the link below instead.")
        else:
            self.qr.setPixmap(QPixmap())
            self.qr.setText("Press “Start sharing”\nto show a QR code")

    def _help(self) -> None:
        ip = self.addr.currentData() or "192.168.43.x"
        port = self.live.port or self.port.value()
        html_txt = f"""<b>If a device can't open the page</b><br><br>
        <b>1 · Use the right address.</b> Pick the one marked “use this”. On a phone hotspot it's the
        <b>Phone hotspot</b> address (iPhone 172.20.10.x, Android 192.168.43.x), not the Wi-Fi one. Current: <b>{ip}:{port}</b>.<br><br>
        <b>2 · Everyone on the same hotspot.</b> The laptop AND every guest must be joined to the <i>same</i> hotspot's
        Wi-Fi. On a guest phone, being on its own mobile data instead of the hotspot is the usual reason the page won't load.<br><br>
        <b>3 · Allow it through the firewall (most common cause).</b><br>
        • Windows: when the “Windows Security Alert” appeared the first time you shared, you must click <b>Allow access</b>
        and tick the network type shown (a hotspot is usually “Public”). If you dismissed it, remove and re-add the app
        under Windows Defender Firewall → Allow an app, or allow TCP port {port}.<br>
        • Linux: if you run a firewall (ufw / firewalld), allow the port, e.g. <tt>sudo ufw allow {port}/tcp</tt>.<br>
        • macOS: System Settings → Network → Firewall → allow incoming for the app.<br><br>
        <b>4 · Test from the hosting phone itself.</b> Open <tt>http://{ip}:{port}</tt> in the browser of the phone that's
        sharing the hotspot. If that works but other devices don't, the hotspot has “client isolation” / “AP isolation”
        turned on — turn it off in the hotspot settings (some Android phones have this).<br><br>
        <b>5 · Still nothing?</b> Try a different port (some are blocked), or fall back to real Wi-Fi or a small travel
        router — those never isolate devices."""
        box = QMessageBox(self)
        box.setWindowTitle("Connection help")
        box.setTextFormat(Qt.TextFormat.RichText)
        box.setText(html_txt)
        box.exec()

    def _refresh_users(self) -> None:
        self.users.clear()
        if not self.live.running:
            self.users.addItem("Not sharing.")
            return
        self.users.addItem("Host  ·  this computer")
        for c in self.live._client_list():
            self.users.addItem(f"{c.name}   ·   {'can edit' if c.role == 'edit' else 'view only'}   ·   {c.addr}")


class DiffDialog(QDialog):
    def __init__(self, parent, title: str, lines: list) -> None:
        super().__init__(parent)
        self.setWindowTitle("Compare")
        self.resize(640, 460)
        lay = QVBoxLayout(self)
        head = QLabel(title + ("" if lines else "\n\nNo differences."))
        head.setWordWrap(True)
        lay.addWidget(head)
        if lines:
            box = QPlainTextEdit("\n".join(lines))
            box.setReadOnly(True)
            box.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
            lay.addWidget(box, 1)
        close = QPushButton("Close")
        close.clicked.connect(self.accept)
        lay.addWidget(close, 0, Qt.AlignmentFlag.AlignRight)


class RevisionsDialog(QDialog):
    """Festival-wide revision history — save/compare/restore the whole show file."""

    def __init__(self, win: "MainWindow") -> None:
        super().__init__(win)
        self.win = win
        self.setWindowTitle("Festival revisions")
        self.resize(560, 420)
        lay = QVBoxLayout(self)
        info = QLabel("A revision is a saved copy of the entire festival (all acts, schedule and event info). "
                      "Use it to keep “v1.0 sent to client”, then restore or compare later.")
        info.setWordWrap(True)
        info.setObjectName("Dim")
        lay.addWidget(info)
        self.lst = QListWidget()
        lay.addWidget(self.lst, 1)
        row = QHBoxLayout()
        self.b_save = QPushButton("Save revision…")
        self.b_save.setObjectName("Primary")
        self.b_rest = QPushButton("Restore")
        self.b_del = QPushButton("Delete")
        for b in (self.b_save, self.b_rest, self.b_del):
            row.addWidget(b)
        lay.addLayout(row)
        self.b_save.clicked.connect(self.save)
        self.b_rest.clicked.connect(self.restore)
        self.b_del.clicked.connect(self.delete)
        self.refresh()

    def refresh(self) -> None:
        self.lst.clear()
        for r in self.win.doc.revisions:
            acts = len((r.get("data") or {}).get("acts") or [])
            self.lst.addItem(f"{r['name']}   ·   {r['time']}   ·   {acts} act(s)")
        if self.lst.count():
            self.lst.setCurrentRow(0)

    def save(self) -> None:
        name, ok = QInputDialog.getText(self, "Save revision", "Name this revision:",
                                        text=f"Rev {self.win.doc.ev.get('revision', '1.0')}")
        if ok and name.strip():
            self.win.doc.add_revision(name.strip()[:60])
            self.refresh()

    def restore(self) -> None:
        i = self.lst.currentRow()
        if i < 0 or not self.win._unlocked():
            return
        name = self.win.doc.revisions[i]["name"]
        if QMessageBox.question(self, "Restore revision",
                                f"Replace the whole festival with “{name}”?\nThe current state is saved as a "
                                "revision first.") == QMessageBox.StandardButton.Yes:
            self.win.doc.restore_revision(i)
            self.refresh()
            self.win.toast(f"Restored “{name}”")

    def delete(self) -> None:
        i = self.lst.currentRow()
        if i >= 0 and QMessageBox.question(self, "Delete revision", "Delete this revision?") \
                == QMessageBox.StandardButton.Yes:
            self.win.doc.delete_revision(i)
            self.refresh()


class SnapshotsDialog(QDialog):
    """Named checkpoints stored inside the show file. Compare, restore or delete them."""

    def __init__(self, win: "MainWindow") -> None:
        super().__init__(win)
        self.win = win
        self.setWindowTitle("Snapshots")
        self.resize(560, 420)
        lay = QVBoxLayout(self)
        info = QLabel("A snapshot is a saved copy of the whole patch (for example “Soundcheck” or “Before the "
                      "support act”). They are saved inside the show file.")
        info.setWordWrap(True)
        info.setObjectName("Dim")
        lay.addWidget(info)
        self.lst = QListWidget()
        lay.addWidget(self.lst, 1)
        row = QHBoxLayout()
        self.btn_save = QPushButton("Save snapshot…")
        self.btn_save.setObjectName("Primary")
        self.btn_cmp = QPushButton("Compare with now")
        self.btn_rest = QPushButton("Restore")
        self.btn_del = QPushButton("Delete")
        for b in (self.btn_save, self.btn_cmp, self.btn_rest, self.btn_del):
            row.addWidget(b)
        lay.addLayout(row)
        self.btn_save.clicked.connect(self.save)
        self.btn_cmp.clicked.connect(self.compare)
        self.btn_rest.clicked.connect(self.restore)
        self.btn_del.clicked.connect(self.delete)
        self.lst.itemSelectionChanged.connect(self._sync)
        self.lst.itemDoubleClicked.connect(lambda _i: self.compare())
        self.refresh()

    def refresh(self) -> None:
        self.lst.clear()
        for s in self.win.doc.snapshots:
            st = State()
            st.load_json(s["data"])
            n = st.patched_count("in") + st.patched_count("out")
            self.lst.addItem(f"{s['name']}   ·   {s['time']}   ·   {len(st.inputs)} in / {len(st.outputs)} out, {n} patched")
        if self.lst.count():
            self.lst.setCurrentRow(0)
        self._sync()

    def _sync(self) -> None:
        has = self.lst.currentRow() >= 0
        for b in (self.btn_cmp, self.btn_rest, self.btn_del):
            b.setEnabled(has)

    def save(self) -> None:
        name, ok = QInputDialog.getText(self, "Save snapshot", "Name this snapshot:",
                                        text=time.strftime("Snapshot %H:%M"))
        if ok and name.strip():
            self.win.doc.add_snapshot(name.strip()[:60])
            self.refresh()

    def compare(self) -> None:
        i = self.lst.currentRow()
        if i < 0:
            return
        doc = self.win.doc
        lines = diff_states(doc.snapshot_state(i), doc.state)
        DiffDialog(self, f"Changes from snapshot “{doc.snapshots[i]['name']}” to the current patch:", lines).exec()

    def restore(self) -> None:
        i = self.lst.currentRow()
        doc = self.win.doc
        if i < 0 or doc.locked:
            if doc.locked:
                self.win.toast("The patch is locked. Unlock it before restoring a snapshot.")
            return
        name, data = doc.snapshots[i]["name"], deepcopy(doc.snapshots[i]["data"])
        if QMessageBox.question(self, "Restore snapshot",
                                f"Replace the current patch with “{name}”?\n"
                                "The current patch is saved as a new snapshot first, and you can still undo.") \
                != QMessageBox.StandardButton.Yes:
            return
        doc.add_snapshot(f"Before restoring “{name}”")
        doc.edit(f"restore snapshot “{name}”", lambda s: s.load_json(data))
        self.refresh()

    def delete(self) -> None:
        i = self.lst.currentRow()
        if i >= 0 and QMessageBox.question(self, "Delete snapshot", "Delete this snapshot?") \
                == QMessageBox.StandardButton.Yes:
            self.win.doc.delete_snapshot(i)
            self.refresh()


class ActivityDialog(QDialog):
    def __init__(self, win: "MainWindow") -> None:
        super().__init__(win)
        self.win, self._n = win, 0
        self.setWindowTitle("Activity log")
        self.resize(560, 460)
        lay = QVBoxLayout(self)
        info = QLabel("Everything that changed in this session, including edits from people on the live session.")
        info.setWordWrap(True)
        info.setObjectName("Dim")
        lay.addWidget(info)
        self.lst = QListWidget()
        lay.addWidget(self.lst, 1)
        win.doc.activityAdded.connect(self.refresh)
        self.refresh()

    def refresh(self) -> None:
        log = self.win.doc.activity
        if len(log) < self._n or self._n == 0 and self.lst.count():
            self.lst.clear()
            self._n = 0
        stick = self.lst.verticalScrollBar().value() >= self.lst.verticalScrollBar().maximum() - 4
        for ts, who, text in log[self._n:]:
            it = QListWidgetItem(f"{time.strftime('%H:%M:%S', time.localtime(ts))}   {who}   {text}")
            it.setForeground(QBrush(QColor(T["dim"] if who == "Host" else T["accent"])))
            self.lst.addItem(it)
        self._n = len(log)
        if stick:
            self.lst.scrollToBottom()


class HistoryDialog(QDialog):
    def __init__(self, win: "MainWindow") -> None:
        super().__init__(win)
        self.setWindowTitle("Undo history")
        self.resize(380, 460)
        lay = QVBoxLayout(self)
        info = QLabel("Click any step to jump the patch back (or forward) to that point.")
        info.setObjectName("Dim")
        lay.addWidget(info)
        self.view = QUndoView(win.doc.stack)
        self.view.setEmptyLabel("Opened / new show")
        lay.addWidget(self.view, 1)
        self.view.setEnabled(not win.doc.locked)
        win.doc.lockChanged.connect(lambda: self.view.setEnabled(not win.doc.locked))


# ─────────────────────────────────────────────────────────────────────────────
#  Schedule: timeline, act dialog, calendar
# ─────────────────────────────────────────────────────────────────────────────
def act_color(index: int) -> str:
    return BOX_COLORS[index % len(BOX_COLORS)]


def schedule_analysis(doc: "Doc") -> dict:
    """{(from_id, to_id): analysis} for every pair of neighbouring acts on the same stage and day."""
    out: dict = {}
    sim, ev = doc.similarity(), doc.ev
    groups: dict = {}
    for a in doc.sorted_acts():
        groups.setdefault((a.day, a.stage), []).append(a)
    for acts in groups.values():
        for p, n in zip(acts, acts[1:]):
            res = analyse_changeover(p.state, n.state, sim, 0.75, ev["co_base"], ev["co_per"])
            res["gap"] = n.span()[0] - p.span()[1]
            out[(p.id, n.id)] = res
    return out


def schedule_problems(doc: "Doc", analysis: dict | None = None) -> list:
    """[(level, act_id, text)] overlaps and changeovers that do not fit in the gap."""
    res = []
    analysis = analysis if analysis is not None else schedule_analysis(doc)
    byid = {a.id: a for a in doc.acts}
    for (pid, nid), r in analysis.items():
        p, n = byid[pid], byid[nid]
        if r["gap"] < 0:
            res.append(("error", nid, f"{n.name} starts {-r['gap']} min before {p.name} ends ({n.stage}, {doc.day_label(n.day)})"))
        elif r["gap"] < r["estimate"]:
            res.append(("warn", nid, f"{p.name} → {n.name}: gap {r['gap']} min but the changeover needs about {r['estimate']} min"))
    return res


class TimelineView(QWidget):
    actSelected = Signal(str)
    actActivated = Signal(str)
    actMoved = Signal(str, int, int, str)
    menuRequested = Signal(str, QPoint)
    LEFT, HEAD, LANE, PX, SNAP = 130, 30, 84, 2.4, 5

    def __init__(self) -> None:
        super().__init__()
        self.items: list = []
        self.lanes: list = ["Main Stage"]
        self.t0, self.t1 = 14 * 60, 24 * 60
        self.sel = self.current = None
        self.drag: dict | None = None
        self.setMouseTracking(True)
        self.set_data([], ["Main Stage"], None, None)

    def set_data(self, items: list, lanes: list, sel, current) -> None:
        self.items, self.lanes, self.sel, self.current = items, lanes or ["Main Stage"], sel, current
        lo = min((i["start"] for i in items), default=15 * 60)
        hi = max((i["end"] for i in items), default=23 * 60)
        self.t0 = max(0, (lo - 45) // 60 * 60)
        self.t1 = max((hi + 45 + 59) // 60 * 60, self.t0 + 8 * 60)
        self.setFixedSize(self.LEFT + int((self.t1 - self.t0) * self.PX) + 30, self.HEAD + len(self.lanes) * self.LANE + 10)
        self.update()

    def _lane(self, stage: str) -> int:
        return self.lanes.index(stage) if stage in self.lanes else 0

    def _rect(self, it: dict, start=None, end=None, lane=None) -> QRectF:
        s = it["start"] if start is None else start
        e = it["end"] if end is None else end
        li = self._lane(it["stage"]) if lane is None else lane
        return QRectF(self.LEFT + (s - self.t0) * self.PX, self.HEAD + li * self.LANE + 8, max(10.0, (e - s) * self.PX), self.LANE - 16)

    def _hit(self, pos) -> tuple:
        for it in reversed(self.items):
            r = self._rect(it)
            if r.adjusted(-3, 0, 3, 0).contains(pos):
                return it, (r.right() - pos.x() <= 9)
        return None, False

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        fm = p.fontMetrics()
        for li, name in enumerate(self.lanes):
            y = self.HEAD + li * self.LANE
            p.fillRect(0, y, self.width(), self.LANE, QColor(T["surface"] if li % 2 == 0 else T["panel"]))
            p.setPen(QColor(T["dim"]))
            f = p.font()
            f.setBold(True)
            p.setFont(f)
            p.drawText(QRectF(10, y, self.LEFT - 16, self.LANE), int(Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextWordWrap), name)
            f.setBold(False)
            p.setFont(f)
        p.setPen(QPen(QColor(T["border"]), 1))
        for t in range(self.t0, self.t1 + 1, 60):
            x = self.LEFT + (t - self.t0) * self.PX
            p.drawLine(int(x), self.HEAD - 6, int(x), self.height())
            p.setPen(QColor(T["dim"]))
            p.drawText(int(x) + 4, 18, fmt_hm(t) + (" +1" if t >= 1440 else ""))
            p.setPen(QPen(QColor(T["border"]), 1))
        dragged = self.drag["id"] if self.drag else None
        order = [i for i in self.items if i["id"] != dragged] + [i for i in self.items if i["id"] == dragged]
        for it in order:
            d = self.drag if (self.drag and self.drag["id"] == it["id"]) else None
            r = self._rect(it, d["start"] if d else None, d["end"] if d else None, d["lane"] if d else None)
            col = QColor(it.get("color") or act_color(it["ci"]))
            if it["status"] == "Tentative":
                col.setAlpha(150)
            if it["status"] == "Cancelled":
                col = QColor(T["border"])
            p.setBrush(col)
            pen = QPen(QColor(T["text"]), 2) if it["id"] == self.sel else QPen(QColor(T["red"]), 2) if it["conflict"] else QPen(col.darker(130), 1)
            if it["id"] == self.current and it["id"] != self.sel:
                pen = QPen(QColor(T["accent"]), 2, Qt.PenStyle.DashLine)
            p.setPen(pen)
            p.drawRoundedRect(r, 8, 8)
            p.setPen(QColor("#1d2021"))
            f = p.font()
            f.setBold(True)
            p.setFont(f)
            inner = r.adjusted(8, 4, -6, -4)
            p.drawText(inner.adjusted(0, 0, 0, -inner.height() / 2), int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
                       fm.elidedText(it["name"], Qt.TextElideMode.ElideRight, int(inner.width())))
            f.setBold(False)
            f.setPointSizeF(max(7.0, f.pointSizeF() - 1.5))
            p.setFont(f)
            s, e = (d["start"], d["end"]) if d else (it["start"], it["end"])
            p.drawText(inner.adjusted(0, inner.height() / 2, 0, 0), int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop),
                       f"{fmt_hm(s)}–{fmt_hm(e)}  ·  {it['patched']} patched")
            f.setPointSizeF(f.pointSizeF() + 1.5)
            p.setFont(f)
        for it in self.items:
            g = it.get("gap")
            if not g or (self.drag and self.drag["id"] in (it["id"], g["next"])):
                continue
            x0 = self.LEFT + (it["end"] - self.t0) * self.PX
            w = max(0.0, g["min"] * self.PX)
            y = self.HEAD + self._lane(it["stage"]) * self.LANE
            col = QColor(T["green"] if g["min"] >= g["need"] else T["red"])
            p.setPen(col)
            f = p.font()
            f.setBold(True)
            f.setPointSizeF(max(7.0, f.pointSizeF() - 1.5))
            p.setFont(f)
            if w >= 34:
                p.drawText(QRectF(x0, y, w, self.LANE), int(Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap), f"⇄\n{g['min']}′")
            else:
                p.fillRect(QRectF(x0, y + self.LANE / 2 - 12, max(w, 3), 24), col)
            f.setBold(False)
            f.setPointSizeF(f.pointSizeF() + 1.5)
            p.setFont(f)

    def mousePressEvent(self, e) -> None:
        pos = e.position()
        it, edge = self._hit(pos)
        if e.button() == Qt.MouseButton.RightButton:
            if it:
                self.sel = it["id"]
                self.actSelected.emit(it["id"])
                self.update()
                self.menuRequested.emit(it["id"], e.globalPosition().toPoint())
            return
        if it is None:
            self.sel = None
            self.actSelected.emit("")
            self.update()
            return
        self.sel = it["id"]
        self.actSelected.emit(it["id"])
        r = self._rect(it)
        self.drag = {"id": it["id"], "mode": "resize" if edge else "move", "off": pos.x() - r.left(), "start": it["start"],
                     "end": it["end"], "lane": self._lane(it["stage"]), "s0": it["start"], "e0": it["end"], "l0": self._lane(it["stage"]),
                     "moved": False, "dur": it["end"] - it["start"], "x0": pos.x()}
        self.update()

    def mouseMoveEvent(self, e) -> None:
        pos = e.position()
        d = self.drag
        if d is None:
            it, edge = self._hit(pos)
            self.setCursor(Qt.CursorShape.SizeHorCursor if edge else Qt.CursorShape.OpenHandCursor if it else Qt.CursorShape.ArrowCursor)
            if it:
                self.setToolTip(f"{it['name']}\n{it['stage']} · {fmt_hm(it['start'])}–{fmt_hm(it['end'])}\n{it['status']}\n"
                                "Drag to move · drag the right edge to change the length · double-click to edit")
            else:
                self.setToolTip("")
            return
        if abs(pos.x() - d["x0"]) > 3 or d["moved"]:
            d["moved"] = True
        snap = self.SNAP
        if d["mode"] == "move":
            raw = self.t0 + (pos.x() - d["off"] - self.LEFT) / self.PX
            s = int(round(raw / snap) * snap)
            d["start"], d["end"] = s, s + d["dur"]
            d["lane"] = max(0, min(len(self.lanes) - 1, int((pos.y() - self.HEAD) // self.LANE)))
        else:
            raw = self.t0 + (pos.x() - self.LEFT) / self.PX
            d["end"] = max(d["start"] + 10, int(round(raw / snap) * snap))
        self.update()

    def mouseReleaseEvent(self, _e) -> None:
        d, self.drag = self.drag, None
        self.update()
        if d and d["moved"] and (d["start"], d["end"], d["lane"]) != (d["s0"], d["e0"], d["l0"]):
            self.actMoved.emit(d["id"], d["start"], d["end"], self.lanes[d["lane"]])

    def mouseDoubleClickEvent(self, e) -> None:
        it, _edge = self._hit(e.position())
        if it:
            self.drag = None
            self.actActivated.emit(it["id"])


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


class SchedulePage(Page):
    def __init__(self, win: "MainWindow") -> None:
        super().__init__()
        self.win = win
        outer = QVBoxLayout(self)
        outer.setContentsMargins(22, 18, 22, 10)
        outer.setSpacing(10)
        top = QHBoxLayout()
        title = QLabel("Schedule")
        title.setObjectName("PageTitle")
        self.summary = QLabel("")
        self.summary.setObjectName("Dim")
        top.addWidget(title)
        top.addSpacing(10)
        top.addWidget(self.summary)
        top.addStretch(1)
        self.day_combo = QComboBox()
        self.day_combo.setMinimumWidth(220)
        self.day_combo.currentIndexChanged.connect(self._day_changed)
        add_day = QToolButton()
        add_day.setText("＋ Day")
        add_day.clicked.connect(self.add_day)
        edit_day = QToolButton()
        edit_day.setText("Edit day")
        edit_day.clicked.connect(self.edit_day)
        add_act = QPushButton("＋ Add act")
        add_act.setObjectName("Primary")
        add_act.clicked.connect(lambda: self.add_act())
        for w in (QLabel("Day:"), self.day_combo, add_day, edit_day, add_act):
            top.addWidget(w)
        outer.addLayout(top)

        split = QSplitter(Qt.Orientation.Vertical)
        split.setChildrenCollapsible(False)
        tl_wrap = QScrollArea()
        tl_wrap.setWidgetResizable(True)
        tl_wrap.setObjectName("Card")
        tl_wrap.setMinimumHeight(170)
        self.timeline = TimelineView()
        tl_wrap.setWidget(self.timeline)
        self.timeline.actSelected.connect(self._select)
        self.timeline.actActivated.connect(self.edit_act)
        self.timeline.actMoved.connect(self._moved)
        self.timeline.menuRequested.connect(self._menu)
        split.addWidget(tl_wrap)

        self.table = QTableView()
        self.table.setObjectName("ActTable")
        self.model = ActTableModel(win.doc)
        self.table.setModel(self.model)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(30)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.doubleClicked.connect(lambda ix: self.edit_act(self.model.act_id(ix.row())))
        self.table.clicked.connect(lambda ix: self._select(self.model.act_id(ix.row())))
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._table_menu)
        split.addWidget(self.table)
        split.setSizes([230, 300])
        outer.addWidget(split, 1)
        self.model.modelReset.connect(self._resize_cols)

    def _resize_cols(self) -> None:
        for c, wdt in enumerate((150, 70, 70, 130, 70, 90, 110, 120)):
            self.table.setColumnWidth(c, wdt)

    def refresh(self) -> None:
        doc = self.win.doc
        self.day_combo.blockSignals(True)
        self.day_combo.clear()
        for i in range(len(doc.days)):
            n = sum(1 for a in doc.acts if a.day == i)
            self.day_combo.addItem(f"{doc.day_label(i)}   ({n} act{'s' if n != 1 else ''})", i)
        self.day = getattr(self, "day", 0)
        self.day_combo.setCurrentIndex(min(self.day, len(doc.days) - 1))
        self.day_combo.blockSignals(False)
        self.day = self.day_combo.currentIndex()
        self.model.set_day(self.day)
        self._resize_cols()

        analysis = schedule_analysis(doc)
        probs = schedule_problems(doc, analysis)
        pr_by = {}
        for lvl, aid, _t in probs:
            pr_by[aid] = "error" if pr_by.get(aid) == "error" else lvl
        self.model.set_problems(pr_by)
        items, lanes = [], list(doc.ev["stages"])
        for a in doc.acts:
            if a.stage not in lanes:
                lanes.append(a.stage)
        order = {a.id: i for i, a in enumerate(doc.sorted_acts())}
        for a in doc.acts:
            if a.day != self.day:
                continue
            s, e = a.span()
            it = {"id": a.id, "name": a.name, "stage": a.stage, "start": s, "end": e, "status": a.status,
                  "ci": order.get(a.id, 0), "color": stage_color(doc.ev, a.stage),
                  "patched": a.state.patched_count("in") + a.state.patched_count("out"),
                  "conflict": pr_by.get(a.id) == "error"}
            for (pid, nid), r in analysis.items():
                if pid == a.id:
                    it["gap"] = {"min": r["gap"], "need": r["estimate"], "next": nid}
            items.append(it)
        self.timeline.set_data(items, lanes or ["Main Stage"], self.win.doc.act.id if doc.act.day == self.day else None, doc.act.id)
        day_acts = [a for a in doc.acts if a.day == self.day]
        n_err = sum(1 for lvl, _a, _t in probs if lvl == "error")
        n_warn = len(probs) - n_err
        self.summary.setText(f"{len(doc.acts)} act(s) over {len(doc.days)} day(s) · {len(day_acts)} today"
                             + (f" · {n_err} clash(es)" if n_err else "") + (f" · {n_warn} tight changeover(s)" if n_warn else ""))

    def _day_changed(self, i: int) -> None:
        if i >= 0:
            self.day = i
            self.mark_stale()

    def _select(self, aid: str) -> None:
        if aid:
            self.win.doc.select_act(aid)

    def _moved(self, aid: str, start: int, end: int, stage: str) -> None:
        self.win.doc.update_act(aid, {"start": fmt_hm(start), "end": fmt_hm(end), "stage": stage}, text="move act")

    def add_act(self) -> None:
        doc = self.win.doc
        if not self.win._unlocked():
            return
        last = max((a for a in doc.acts if a.day == self.day), key=lambda a: a.span()[1], default=None)
        dflt = {"day": self.day, "stage": self.timeline.lanes[0] if self.timeline.lanes else "Main Stage"}
        if last:
            e = last.span()[1]
            dflt.update(start=fmt_hm(e + 30), end=fmt_hm(e + 90), stage=last.stage)
        dlg = ActDialog(self.win, None, dflt)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        base = dlg.base_choice()
        st = None
        if base == "current":
            st = doc.state.clone()
        elif base not in ("blank", None):
            src = doc.act_by_id(base)
            st = src.state.clone() if src else None
        aid = doc.add_act(dlg.fields(), st)
        if aid:
            doc.select_act(aid)

    def edit_act(self, aid: str) -> None:
        a = self.win.doc.act_by_id(aid)
        if not a or not self.win._unlocked():
            return
        dlg = ActDialog(self.win, a)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.win.doc.update_act(aid, dlg.fields())

    def add_day(self) -> None:
        if not self.win._unlocked():
            return
        doc = self.win.doc
        last = date.fromisoformat(doc.days[-1]["date"]) if valid_iso(doc.days[-1]["date"]) else date.today()
        nxt = last.toordinal() + 1
        doc.edit_project("add day", lambda d: d.days.append({"date": date.fromordinal(nxt).isoformat(), "label": ""}))
        self.day = len(doc.days) - 1
        self.mark_stale()

    def edit_day(self) -> None:
        if not self.win._unlocked():
            return
        doc = self.win.doc
        i = self.day
        d = doc.days[i]
        text, ok = QInputDialog.getText(self.win, "Edit day", "Date (YYYY-MM-DD) and optional label, e.g. 2027-07-16 | Friday:",
                                        text=d["date"] + (f" | {d['label']}" if d["label"] else ""))
        if not ok:
            return
        parts = text.split("|", 1)
        iso = parts[0].strip()
        label = parts[1].strip() if len(parts) > 1 else ""
        if not valid_iso(iso):
            self.win.toast("Use a date like 2027-07-16")
            return
        can_del = len(doc.days) > 1 and not any(a.day == i for a in doc.acts)
        if can_del and not iso:
            return
        doc.edit_project("edit day", lambda dc: dc.days[i].update(date=iso, label=label[:60]))
        self.mark_stale()

    def _menu(self, aid: str, pos: QPoint) -> None:
        self._act_menu(aid, pos)

    def _table_menu(self, pos: QPoint) -> None:
        ix = self.table.indexAt(pos)
        if ix.isValid():
            aid = self.model.act_id(ix.row())
            self._act_menu(aid, self.table.viewport().mapToGlobal(pos))

    def _act_menu(self, aid: str, pos: QPoint) -> None:
        doc = self.win.doc
        a = doc.act_by_id(aid)
        if not a:
            return
        m = QMenu(self)
        m.addAction("Open this act's patch", lambda: (doc.select_act(aid), self.win.show_page(PAGE_OVERVIEW)))
        m.addAction("Edit act details…", lambda: self.edit_act(aid))
        m.addAction("Duplicate act", lambda: doc.duplicate_act(aid))
        move = m.addMenu("Move to day")
        for i in range(len(doc.days)):
            act = move.addAction(doc.day_label(i), lambda i=i: doc.update_act(aid, {"day": i}, text="move act to day"))
            act.setCheckable(True)
            act.setChecked(i == a.day)
        m.addSeparator()
        prev = self._previous_act(a)
        act_align = m.addAction("Match patch to previous act", lambda: self.win.align_act(aid))
        act_align.setEnabled(prev is not None)
        m.addAction("Changeover from previous…", lambda: (doc.select_act(aid), self.win.show_page(PAGE_CHANGE)))
        m.addSeparator()
        dele = m.addAction("Delete act", lambda: self._delete(aid))
        dele.setEnabled(len(doc.acts) > 1)
        m.exec(pos)

    def _previous_act(self, a: "Act"):
        same = [x for x in self.win.doc.sorted_acts() if x.day == a.day and x.stage == a.stage]
        i = same.index(a) if a in same else 0
        return same[i - 1] if i > 0 else None

    def _delete(self, aid: str) -> None:
        a = self.win.doc.act_by_id(aid)
        if a and self.win._unlocked() and QMessageBox.question(
                self.win, "Delete act", f"Delete “{a.name}” and its patch?") == QMessageBox.StandardButton.Yes:
            self.win.doc.delete_act(aid)


class ActTableModel(QAbstractTableModel):
    COLS = ["Act", "Start", "End", "Stage", "Status", "Patched", "Contact", "Changeover"]

    def __init__(self, doc: "Doc") -> None:
        super().__init__()
        self.doc, self.day, self.problems, self._acts = doc, 0, {}, []
        self._co: dict = {}
        doc.changed.connect(self._reload)

    def set_day(self, day: int) -> None:
        self.day = day
        self._reload()

    def set_problems(self, pr: dict) -> None:
        self.problems = pr

    def _reload(self) -> None:
        self.beginResetModel()
        self._acts = [a for a in self.doc.sorted_acts() if a.day == self.day]
        self._co = schedule_analysis(self.doc)
        self.endResetModel()

    def act_id(self, row: int) -> str:
        return self._acts[row].id if 0 <= row < len(self._acts) else ""

    def rowCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self._acts)

    def columnCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self.COLS)

    def headerData(self, s, o, role=Qt.ItemDataRole.DisplayRole):
        if o == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return self.COLS[s]
        return None

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        a = self._acts[index.row()]
        c = index.column()
        if role == Qt.ItemDataRole.DisplayRole:
            if c == 0:
                return a.name
            if c == 1:
                return a.start
            if c == 2:
                return a.end
            if c == 3:
                return a.stage
            if c == 4:
                return a.status
            if c == 5:
                return str(a.state.patched_count("in") + a.state.patched_count("out"))
            if c == 6:
                return a.contact
            if c == 7:
                for (pid, nid), r in self._co.items():
                    if nid == a.id:
                        return f"{r['needed']} changes · ~{r['estimate']} min" + (f" · gap {r['gap']}′" if r["gap"] < r["estimate"] else "")
                return "—"
        if role == Qt.ItemDataRole.ForegroundRole:
            if c == 0 and self.doc.act.id == a.id:
                return QBrush(QColor(T["accent"]))
            if c == 4:
                return QBrush(QColor({"Confirmed": T["green"], "Tentative": T["yellow"], "Cancelled": T["red"]}.get(a.status, T["dim"])))
            if c == 7 and self.problems.get(a.id):
                return QBrush(QColor(T["red"] if self.problems[a.id] == "error" else T["yellow"]))
        if role == Qt.ItemDataRole.BackgroundRole and self.problems.get(a.id):
            col = QColor(T["red"] if self.problems[a.id] == "error" else T["yellow"])
            col.setAlpha(40)
            return QBrush(col)
        if role == Qt.ItemDataRole.FontRole and c == 0 and self.doc.act.id == a.id:
            f = QFont()
            f.setBold(True)
            return f
        return None




# ─────────────────────────────────────────────────────────────────────────────
#  Changeover page: which channels must change between two acts
# ─────────────────────────────────────────────────────────────────────────────
ACTION_INFO = {"keep": ("KEEP", "green"), "change": ("CHANGE", "red"), "plug": ("PLUG IN", "accent"),
               "unplug": ("UNPLUG", "accent2"), "switch": ("SWITCH", "yellow")}


class ChangeoverPage(Page):
    def __init__(self, win: "MainWindow") -> None:
        super().__init__()
        self.win = win
        outer = QVBoxLayout(self)
        outer.setContentsMargins(22, 18, 22, 12)
        outer.setSpacing(10)
        top = QHBoxLayout()
        title = QLabel("Changeover")
        title.setObjectName("PageTitle")
        top.addWidget(title)
        top.addSpacing(10)
        top.addStretch(1)
        top.addWidget(QLabel("From"))
        self.from_combo = QComboBox()
        self.from_combo.setMinimumWidth(190)
        top.addWidget(self.from_combo)
        top.addWidget(QLabel("to"))
        self.to_combo = QComboBox()
        self.to_combo.setMinimumWidth(190)
        top.addWidget(self.to_combo)
        self.from_combo.currentIndexChanged.connect(lambda _i: self._combo_changed())
        self.to_combo.currentIndexChanged.connect(lambda _i: self._combo_changed())
        self.align_btn = QPushButton("Auto-align next act")
        self.align_btn.setToolTip("Re-patch the second act so shared sources stay on the same sockets, cutting the changeover")
        self.align_btn.clicked.connect(self._align)
        top.addWidget(self.align_btn)
        outer.addLayout(top)

        self.summary = QLabel("")
        self.summary.setTextFormat(Qt.TextFormat.RichText)
        self.summary.setWordWrap(True)
        self.summary.setObjectName("Card")
        self.summary.setContentsMargins(14, 10, 14, 10)
        outer.addWidget(self.summary)

        bar = QHBoxLayout()
        self.filter = QComboBox()
        self.filter.addItems(["Only what changes", "Everything (incl. kept)"])
        self.filter.currentIndexChanged.connect(lambda _i: self._render())
        bar.addWidget(self.filter)
        bar.addStretch(1)
        self.hint = QLabel("“Change” = unplug one cable and plug another into the same socket.")
        self.hint.setObjectName("Dim")
        bar.addWidget(self.hint)
        outer.addLayout(bar)

        self.table = QTableView()
        self.table.setObjectName("ChangeTable")
        self.cmodel = ChangeModel()
        self.table.setModel(self.cmodel)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(30)
        h = self.table.horizontalHeader()
        h.setStretchLastSection(True)
        outer.addWidget(self.table, 1)
        self._pair = None

    def set_pair(self, from_id: str, to_id: str) -> None:
        self._pair = (from_id, to_id)
        self.mark_stale()

    def _combo_changed(self) -> None:
        f, t = self.from_combo.currentData(), self.to_combo.currentData()
        if f and t and f != t:
            self._pair = (f, t)
            self._render()

    def refresh(self) -> None:
        doc = self.win.doc
        acts = doc.sorted_acts()
        # default pair: the current act and the act before it on the same stage/day
        if self._pair is None or not all(doc.act_by_id(x) for x in self._pair):
            cur = doc.act
            same = [a for a in acts if a.day == cur.day and a.stage == cur.stage]
            if cur in same and same.index(cur) > 0:
                self._pair = (same[same.index(cur) - 1].id, cur.id)
            elif len(acts) >= 2:
                self._pair = (acts[0].id, acts[1].id)
            else:
                self._pair = (acts[0].id, acts[0].id)
        for combo in (self.from_combo, self.to_combo):
            combo.blockSignals(True)
            combo.clear()
            for a in acts:
                combo.addItem(f"{a.name}  ·  {doc.day_label(a.day).split(' · ')[0]} {a.start}", a.id)
        self.from_combo.setCurrentIndex(next((i for i, a in enumerate(acts) if a.id == self._pair[0]), 0))
        self.to_combo.setCurrentIndex(next((i for i, a in enumerate(acts) if a.id == self._pair[1]), 0))
        for combo in (self.from_combo, self.to_combo):
            combo.blockSignals(False)
        self._render()

    def _render(self) -> None:
        doc = self.win.doc
        fa, ta = doc.act_by_id(self.from_combo.currentData()), doc.act_by_id(self.to_combo.currentData())
        if not fa or not ta or fa is ta:
            self.summary.setText("Pick two different acts to compare." if fa is ta else "")
            self.cmodel.set_rows([])
            self.align_btn.setEnabled(False)
            return
        res = analyse_changeover(fa.state, ta.state, doc.similarity(), 0.75, doc.ev["co_base"], doc.ev["co_per"])
        c = res["counts"]
        gap = ta.span()[0] - fa.span()[1] if fa.day == ta.day else None
        gaptxt = ""
        if gap is not None:
            colour = T["green"] if gap >= res["estimate"] else T["red"]
            gaptxt = (f' &nbsp;·&nbsp; scheduled gap <b style="color:{colour}">{gap} min</b>'
                      if gap >= 0 else f' &nbsp;·&nbsp; <b style="color:{T["red"]}">overlap {-gap} min</b>')
        self.summary.setText(
            f'<b style="font-size:13pt">{html.escape(fa.name)} → {html.escape(ta.name)}</b><br>'
            f'<span style="color:{T["green"]}">{c["keep"]} keep</span> &nbsp; '
            f'<span style="color:{T["red"]}">{c["change"]} change</span> &nbsp; '
            f'<span style="color:{T["accent"]}">{c["plug"]} plug in</span> &nbsp; '
            f'<span style="color:{T["accent2"]}">{c["unplug"]} unplug</span> &nbsp; '
            f'<span style="color:{T["yellow"]}">{c["switch"]} socket switch</span><br>'
            f'<b>{res["needed"]}</b> cables to move &nbsp;·&nbsp; estimated changeover <b>~{res["estimate"]} min</b>{gaptxt}')
        self.align_btn.setEnabled(not doc.locked and self._is_consecutive(fa, ta))
        show_all = self.filter.currentIndex() == 1
        rows = [r for r in res["rows"] if show_all or r["action"] != "keep" or r["switch"]]
        rows.sort(key=lambda r: (r["box"], r["socket"]))
        self.cmodel.set_rows(rows)
        self.table.resizeColumnsToContents()
        self.table.setColumnWidth(4, 260)

    def _is_consecutive(self, fa: "Act", ta: "Act") -> bool:
        same = [a for a in self.win.doc.sorted_acts() if a.day == ta.day and a.stage == ta.stage]
        return fa in same and ta in same and same.index(ta) - same.index(fa) == 1

    def _align(self) -> None:
        ta = self.win.doc.act_by_id(self.to_combo.currentData())
        if ta:
            self.win.align_act(ta.id, self.from_combo.currentData())


class ChangeModel(QAbstractTableModel):
    COLS = ["Box", "Socket", "Action", "Switch", "Note", "Was (previous act)", "Now (this act)"]

    def __init__(self) -> None:
        super().__init__()
        self.rows: list = []
        self._mono = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)

    def set_rows(self, rows: list) -> None:
        self.beginResetModel()
        self.rows = rows
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self.COLS)

    def headerData(self, s, o, role=Qt.ItemDataRole.DisplayRole):
        if o == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return self.COLS[s]
        return None

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        r = self.rows[index.row()]
        c = index.column()
        if role == Qt.ItemDataRole.DisplayRole:
            return [r["box"], f"S{r['socket']:02d}", ACTION_INFO[r["action"]][0], r["switch"] or "",
                    r["note"], r["from"] or "—", r["to"] or "—"][c]
        if role == Qt.ItemDataRole.ForegroundRole:
            if c == 2:
                return QBrush(QColor(T[ACTION_INFO[r["action"]][1]]))
            if c == 0:
                return QBrush(QColor(box_color(r["box"]) if T["mode"] == "dark" else T["text"]))
            if c == 3 and r["switch"]:
                return QBrush(QColor(T["yellow"]))
            if c == 4:
                return QBrush(QColor(T["dim"]))
            if c in (5, 6):
                return QBrush(QColor(T["accent"] if r["kind"] == "in" else T["accent2"]))
        if role == Qt.ItemDataRole.BackgroundRole and r["action"] != "keep":
            col = QColor(T[ACTION_INFO[r["action"]][1]])
            col.setAlpha(28)
            return QBrush(col)
        if role == Qt.ItemDataRole.FontRole and c == 2:
            f = QFont()
            f.setBold(True)
            return f
        if role == Qt.ItemDataRole.TextAlignmentRole and c in (0, 1, 2):
            return int(Qt.AlignmentFlag.AlignCenter)
        return None


# ─────────────────────────────────────────────────────────────────────────────
#  Event details page
# ─────────────────────────────────────────────────────────────────────────────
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
            except Exception:                                   # noqa: BLE001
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


class ColorButton(QPushButton):
    changed = Signal()

    def __init__(self, color: str) -> None:
        super().__init__()
        self.setFixedSize(48, 26)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.set_color(color)
        self.clicked.connect(self._pick)

    def set_color(self, color: str) -> None:
        self._color = color
        self.setStyleSheet(f"background:{color};border:1px solid {T['border']};border-radius:5px;")

    def color(self) -> str:
        return self._color

    def _pick(self) -> None:
        from PySide6.QtWidgets import QColorDialog
        c = QColorDialog.getColor(QColor(self._color), self, "Pick colour")
        if c.isValid():
            self.set_color(c.name())
            self.changed.emit()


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


# ─────────────────────────────────────────────────────────────────────────────
#  Stage plot: a simple top-down view built from the Location field
# ─────────────────────────────────────────────────────────────────────────────
# Known stage positions mapped to a grid cell (col, row) on a 4x3 stage, upstage at the back.
STAGE_ZONES = [
    ("Drums", "Drums / riser", 1, 0), ("Riser", "Drums / riser", 1, 0),
    # Stage left/right are the performer's sides: stage LEFT is on the RIGHT of a plot drawn with the
    # audience at the bottom (the way riders draw them).
    ("Downstage Stage L", "Downstage left", 3, 2), ("Downstage Stage R", "Downstage right", 0, 2),
    ("Stage L", "Stage left", 3, 1), ("Stage R", "Stage right", 0, 1),
    ("Center", "Centre", 1.5, 1), ("Centre", "Centre", 1.5, 1),
    ("Keys", "Keys", 3, 0), ("Pit", "Pit", 1.5, 2), ("DI", "DI world", 2.5, 0),
    ("Downstage", "Downstage", 1.5, 2), ("FOH", "FOH (off stage)", 1.5, 2.6),
    ("Monitor World", "Monitors", 0, 2.4),
]
# Where an instrument group goes when nothing says otherwise (x across, y back -> front, 0..1).
GROUP_SPOTS = {"Drums": (0.5, 0.16), "Percussion": (0.28, 0.16), "Playback": (0.72, 0.12), "Bass": (0.2, 0.42),
               "Keys": (0.8, 0.36), "Guitars": (0.78, 0.6), "Brass/Wind": (0.84, 0.82), "Strings": (0.18, 0.7),
               "Vocals": (0.5, 0.82), "Ambience": (0.5, 0.97), "Talkback": (0.07, 0.97), "Other": (0.42, 0.55)}
PLOT_MODES = ["Stage positions", "Location", "Instrument group"]
PLOT_GROUPS = ["Drums", "Percussion", "Bass", "Guitars", "Keys", "Vocals", "Brass/Wind", "Strings",
               "Playback", "Ambience", "Talkback", "Other"]


def zone_for(location: str) -> tuple:
    """-> (x, y, label) with x, y in 0..1."""
    loc = (location or "").strip().lower()
    if not loc:
        return (0.5, 0.5, "Unplaced")
    for key, label, col, row in STAGE_ZONES:
        if key.lower() in loc:
            return ((col + 0.5) / 4.0, (row + 0.5) / 3.3, label)
    return (0.5, 0.5, location.strip())


def compute_plot(st: "State", mode: str, show_out: bool = True) -> tuple:
    """-> (groups for StagePlotView, members per box). Shared by the page, PDF export and the web view."""
    named = [(i, r) for i, r in enumerate(st.inputs) if r["name"]]
    clusters: dict = {}

    def add(key, x, y, label, item, member, group="", dashed=False, dy=0.0):
        c = clusters.setdefault(key, {"xy": [], "label": label, "items": [], "dashed": dashed,
                                      "members": [], "groups": {}})
        c["xy"].append((x, y))
        c["items"].append(item)
        c["members"].append((*member, dy))
        c["groups"][group] = c["groups"].get(group, 0) + 1
    
    for i, r in named:
        item = f"{i + 1:02d} {r['name']}" + (f" ({r['gear']})" if r.get("gear") else "")
        group = r.get("group") or ""
        if mode == "Stage positions" and r.get("pos"):
            x, y = r["pos"]
            who = r.get("player") or ""
            key = ("p", who or group, round(x, 2), round(y, 2))
            label = f"{who} · {group}" if who and group and who.lower() != group.lower() else (who or group or "Channels")
            add(key, x, y, label, item, ("in", i), group)
        elif mode == "Instrument group" or (mode == "Stage positions" and not r["location"]):
            g = group or "Other"
            x, y = GROUP_SPOTS.get(g, GROUP_SPOTS["Other"])
            add(("g", g), x, y, g, item, ("in", i), g)
        else:
            x, y, label = zone_for(r["location"])
            if label == "Unplaced" and group:
                x, y = GROUP_SPOTS.get(group, GROUP_SPOTS["Other"])
                label = group
            add(("z", label), x, y, label, item, ("in", i), group)
    if show_out:
        for i, r in enumerate(st.outputs):
            if not r["name"]:
                continue
            item = f"OUT {i + 1:02d} {r['name']}"
            if mode == "Stage positions" and r.get("pos"):
                x, y = r["pos"]
                who = r.get("player") or re.sub(r"\s+[LR]$", "", r["name"])
                add(("o", who, round(x, 2), round(y, 2)), x, min(1.0, y + 0.06), f"Monitor · {who}", item,
                    ("out", i), "", True, 0.06)
            elif r.get("location"):
                x, y, label = zone_for(r["location"])
                add(("oz", label), x, min(1.0, y + 0.08), f"Monitors · {label}", item, ("out", i), "", True, 0.08)
    groups, members_out = [], []
    for c in sorted(clusters.values(), key=lambda c: (c["dashed"], c["label"])):
        x = sum(p_[0] for p_ in c["xy"]) / len(c["xy"])
        y = sum(p_[1] for p_ in c["xy"]) / len(c["xy"])
        main = max(c["groups"], key=c["groups"].get) if c["groups"] else ""
        color = (T["dim"] if c["dashed"] else
                 BOX_COLORS[PLOT_GROUPS.index(main) % len(BOX_COLORS)] if main in PLOT_GROUPS else T["accent"])
        groups.append((x, y, c["label"], c["items"], color, c["dashed"]))
        members_out.append(c["members"])
    
    return groups, members_out


def plot_boxes(st: "State", members: list) -> tuple:
    """-> (markers [(letter, x, y, colour, "used/total")], links [set of box letters per plot group])."""
    used = st.used_map()
    markers = []
    for b in st.box_ids:
        x, y = st.box_pos(b)
        n = sum(1 for (bb, _s) in used if bb == b)
        markers.append((b, x, y, box_color(b), f"{n}/{st.n_sockets}", st.box_is_auto(b)))
    if st.desk.get("on"):
        n = sum(1 for r in st.inputs + st.outputs if r.get("direct") == "MON")
        x, y = st.desk["pos"]
        markers.append(("MON", x, y, T["accent"], f"{n} local", False))
    links = []
    for mem in members:
        letters = set()
        for kind, i, _dy in mem:
            r = st.rows(kind)[i]
            if r.get("direct") == "MON":
                letters.add("MON")
            elif r["box"] != NO_BOX and r["socket"] > 0:
                letters.add(r["box"])
        links.append(letters)
    return markers, links


def render_plot_image(st: "State", w: int = 1400, h: int = 820, light: bool = True) -> QImage:
    """The stage plot as a picture (for PDFs / printing), drawn with print-friendly light colours."""
    mode = "Stage positions" if any(r.get("pos") for r in st.inputs if r["name"]) else \
        ("Location" if any(r["location"] for r in st.inputs if r["name"]) else "Instrument group")
    saved = dict(T)
    try:
        if light and T.get("mode") != "light":
            T.update(THEMES["GitHub Light"])
        groups, mem = compute_plot(st, mode, True)
        v = StagePlotView()
        v.editable = False
        v.resize(w, h)
        v.set_data(st.show_name, groups, *plot_boxes(st, mem))
        img = QImage(w * 2, h * 2, QImage.Format.Format_ARGB32)
        img.setDevicePixelRatio(2)
        img.fill(QColor(T["surface"]))
        v.render(img)
        v.deleteLater()
        return img
    finally:
        T.clear()
        T.update(saved)


_PLOT_REFS: dict = {}          # "plot:<n>" -> State, filled while building a printable document


class StagePlotView(QWidget):
    """Top-down stage. Boxes can be dragged; `moved(index, x, y)` reports the new centre (0..1)."""
    moved = Signal(int, float, float)
    boxMoved = Signal(str, float, float)
    PAD = 30
    MK = 38                                    # stage box marker size

    def __init__(self) -> None:
        super().__init__()
        self.groups: list = []
        self.title = ""
        self.editable = True
        self._rects: list = []
        self._cache_key = None
        self._drag = None                      # (index, grab offset QPointF, current top-left QPointF)
        self.markers: list = []
        self.links: list = []
        self._mdrag = None                     # (letter, current centre QPointF)
        self._hover = -1
        self.setMinimumHeight(460)
        self.setMouseTracking(True)

    def set_data(self, title: str, groups: list, markers: list | None = None, links: list | None = None) -> None:
        """groups: (x, y, label, items, colour, dashed) with x, y in 0..1; markers: stage boxes."""
        self.title, self.groups = title, groups
        self.markers, self.links = markers or [], links or []
        self._cache_key = None
        self.update()

    def _marker_rect(self, x: float, y: float) -> QRectF:
        pad, sw, sh = self._stage()
        k = self.MK
        return QRectF(pad + x * sw - k / 2, pad + y * sh - k / 2, k, k)

    def _hit_marker(self, pt) -> str:
        for letter, r in reversed(list(getattr(self, "_mrects", {}).items())):
            if r.adjusted(-3, -3, 3, 3).contains(pt):
                return letter
        return ""

    def _stage(self) -> tuple:
        W, H = self.width(), self.height()
        return self.PAD, W - 2 * self.PAD, H - 2 * self.PAD - 24

    def _layout(self, pad: float, stage_w: float, stage_h: float) -> list:
        key = (round(stage_w), round(stage_h), id(self.groups))
        if key == self._cache_key:                  # repaints (hover, drag) reuse the last layout
            return [QRectF(r) for r in self._rects]
        rects = []
        bw = min(200, max(118, stage_w / 4.6))
        for x, y, label, items, *_rest in self.groups:
            n = min(len(items), 7) + (1 if len(items) > 7 else 0)
            bh = 28 + 14 * n
            cx, cy = pad + x * stage_w, pad + y * stage_h
            rx = max(pad + 4, min(cx - bw / 2, pad + stage_w - bw - 4))
            ry = max(pad + 4, min(cy - bh / 2, pad + stage_h - bh - 4))
            rects.append(QRectF(rx, ry, bw, bh))
        # nudge overlapping boxes apart (sideways first, then up/down), keeping them on the stage
        for _ in range(60):
            moved = False
            for i in range(len(rects)):
                for j in range(i):
                    a, b = rects[i], rects[j]
                    if not a.intersects(b):
                        continue
                    ov = a.intersected(b)
                    if ov.width() < ov.height():
                        d = (ov.width() / 2 + 3) * (1 if a.center().x() >= b.center().x() else -1)
                        a.translate(d, 0)
                        b.translate(-d, 0)
                    else:
                        d = (ov.height() / 2 + 3) * (1 if a.center().y() >= b.center().y() else -1)
                        a.translate(0, d)
                        b.translate(0, -d)
                    moved = True
            for r in rects:
                r.moveLeft(max(pad + 4, min(r.left(), pad + stage_w - r.width() - 4)))
                r.moveTop(max(pad + 4, min(r.top(), pad + stage_h - r.height() - 4)))
            if not moved:
                break
        self._rects, self._cache_key = [QRectF(r) for r in rects], key
        return rects

    # ---- dragging ----
    def _hit(self, pt) -> int:
        for i in range(len(self._rects) - 1, -1, -1):
            if self._rects[i].contains(pt):
                return i
        return -1

    def mousePressEvent(self, e) -> None:
        if self.editable and e.button() == Qt.MouseButton.LeftButton:
            letter = self._hit_marker(e.position())
            if letter:
                self._mdrag = (letter, e.position())
                self.setCursor(Qt.CursorShape.ClosedHandCursor)
                return
        i = self._hit(e.position()) if self.editable else -1
        if i >= 0 and e.button() == Qt.MouseButton.LeftButton:
            r = self._rects[i]
            self._drag = (i, e.position() - r.topLeft(), r.topLeft())
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
        else:
            super().mousePressEvent(e)

    def mouseMoveEvent(self, e) -> None:
        if self._mdrag:
            pad, sw, sh = self._stage()
            p_ = e.position()
            p_.setX(max(pad, min(p_.x(), pad + sw)))
            p_.setY(max(pad, min(p_.y(), pad + sh)))
            self._mdrag = (self._mdrag[0], p_)
            self.update()
            return
        if self._drag:
            i, off, _tl = self._drag
            pad, sw, sh = self._stage()
            r = self._rects[i]
            tl = e.position() - off
            tl.setX(max(pad + 2, min(tl.x(), pad + sw - r.width() - 2)))
            tl.setY(max(pad + 2, min(tl.y(), pad + sh - r.height() - 2)))
            self._drag = (i, off, tl)
            self.update()
            return
        h = self._hit(e.position()) if self.editable else -1
        if self.editable and self._hit_marker(e.position()):
            self.setCursor(Qt.CursorShape.OpenHandCursor)
            self.setToolTip("Monitor desk — channels closer to it than to any box go straight into it.\nDrag it to "
                            "where monitor world really is." if self._hit_marker(e.position()) == "MON" else
                            "Stage box — drag it to where it really sits on stage.\n"
                            "Dashed = placed automatically from where the channels are.")
            return
        self.setToolTip("")
        if h != self._hover:
            self._hover = h
            self.setCursor(Qt.CursorShape.OpenHandCursor if h >= 0 else Qt.CursorShape.ArrowCursor)
            self.update()

    def mouseReleaseEvent(self, e) -> None:
        if self._mdrag:
            letter, p_ = self._mdrag
            self._mdrag = None
            self.setCursor(Qt.CursorShape.OpenHandCursor)
            pad, sw, sh = self._stage()
            self.boxMoved.emit(letter, min(1.0, max(0.0, (p_.x() - pad) / sw)), min(1.0, max(0.0, (p_.y() - pad) / sh)))
            return
        if not self._drag:
            return super().mouseReleaseEvent(e)
        i, _off, tl = self._drag
        self._drag = None
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        r = self._rects[i]
        if (tl - r.topLeft()).manhattanLength() < 3:      # a click, not a drag
            self.update()
            return
        pad, sw, sh = self._stage()
        cx = (tl.x() + r.width() / 2 - pad) / sw
        cy = (tl.y() + r.height() / 2 - pad) / sh
        self.moved.emit(i, min(1.0, max(0.0, cx)), min(1.0, max(0.0, cy)))

    def leaveEvent(self, _e) -> None:
        if self._hover != -1:
            self._hover = -1
            self.update()

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        W, H = self.width(), self.height()
        p.fillRect(0, 0, W, H, QColor(T["surface"]))
        pad, stage_w, stage_h = self._stage()
        p.setPen(QPen(QColor(T["border"]), 2))
        p.setBrush(QColor(T["panel"]))
        p.drawRoundedRect(QRectF(pad, pad, stage_w, stage_h), 10, 10)
        # light grid + centre line help when placing things by hand
        grid = QColor(T["border"])
        grid.setAlpha(70)
        p.setPen(QPen(grid, 1, Qt.PenStyle.DotLine))
        for k in (1, 2, 3):
            x = pad + stage_w * k / 4
            p.drawLine(QPointF(x, pad + 6), QPointF(x, pad + stage_h - 6))
        for k in (1, 2):
            y = pad + stage_h * k / 3
            p.drawLine(QPointF(pad + 6, y), QPointF(pad + stage_w - 6, y))
        p.setPen(QColor(T["dim"]))
        f = p.font()
        f.setBold(True)
        p.setFont(f)
        p.drawText(QPointF(pad, pad - 10), "▲ UPSTAGE (back of stage)")
        p.drawText(QPointF(pad, pad + stage_h + 18), "▼ DOWNSTAGE / audience")
        if self.editable and self.groups:
            f.setBold(False)
            p.setFont(f)
            p.drawText(QRectF(pad, pad + stage_h + 4, stage_w, 18), int(Qt.AlignmentFlag.AlignRight),
                       "Drag boxes to move them · Ctrl+Z undoes")
        if not self.groups:
            f.setBold(False)
            f.setPointSizeF(11)
            p.setFont(f)
            p.drawText(QRectF(pad, pad, stage_w, stage_h), int(Qt.AlignmentFlag.AlignCenter),
                       "No channels yet\n\nImport an artist rider (Ctrl+Shift+I, or drop the PDF on the window)\n"
                       "or name your inputs on the Inputs page.")
        rects = self._layout(pad, stage_w, stage_h)
        order = list(range(len(rects)))
        if self._drag:                                  # draw the dragged box last, on top
            order.remove(self._drag[0])
            order.append(self._drag[0])
            rects[self._drag[0]].moveTopLeft(self._drag[2])
        self._paint_boxes(p, rects, "links")                 # patch lines go under everything else
        for i in order:
            rect = rects[i]
            x, y, label, items, color, dashed = self.groups[i][:6]
            c = QColor(color)
            lifted = self._drag is not None and self._drag[0] == i
            c.setAlpha(28 if dashed else (110 if lifted else 60))
            if lifted:                                  # soft shadow while dragging
                sh = QColor(0, 0, 0, 70)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(sh)
                p.drawRoundedRect(rect.translated(3, 4), 8, 8)
            p.setBrush(c)
            pen = QPen(QColor(color), 2.6 if (i == self._hover or lifted) else (1.6 if dashed else 2))
            if dashed:
                pen.setStyle(Qt.PenStyle.DashLine)
            p.setPen(pen)
            p.drawRoundedRect(rect, 8, 8)
            bx, by, bw = rect.x(), rect.y(), rect.width()
            p.setPen(QColor(T["text"]))
            f.setBold(True)
            f.setPointSizeF(9.0)
            p.setFont(f)
            p.drawText(QRectF(bx + 8, by + 5, bw - 12, 16), int(Qt.AlignmentFlag.AlignLeft),
                       p.fontMetrics().elidedText(label, Qt.TextElideMode.ElideRight, int(bw - 14)))
            f.setBold(False)
            f.setPointSizeF(7.8)
            p.setFont(f)
            p.setPen(QColor(T["dim"]))
            for n, it in enumerate(items[:7]):
                p.drawText(QRectF(bx + 8, by + 23 + n * 14, bw - 12, 14), int(Qt.AlignmentFlag.AlignLeft),
                           p.fontMetrics().elidedText(it, Qt.TextElideMode.ElideRight, int(bw - 14)))
            if len(items) > 7:
                p.drawText(QRectF(bx + 8, by + 23 + 7 * 14, bw - 12, 14), int(Qt.AlignmentFlag.AlignLeft),
                           f"+{len(items) - 7} more")
        self._paint_boxes(p, rects, "markers")
        p.end()

    def _paint_boxes(self, p: QPainter, rects: list, part: str = "all") -> None:
        """Stage boxes as small squares, with a faint line to every group patched into them."""
        if not self.markers:
            return
        pos = {}
        pad, sw, sh = self._stage()
        k = self.MK
        for letter, x, y, color, text, *auto in self.markers:
            r = self._marker_rect(x, y)
            if self._mdrag and self._mdrag[0] == letter:
                r.moveCenter(self._mdrag[1])
            else:
                # don't cover a channel box: dock the marker just outside it (stacked if several)
                taken = [v[0] for v in pos.values()]

                def clear(q):
                    return (pad <= q.left() and q.right() <= pad + sw and pad <= q.top() and q.bottom() <= pad + sh
                            and not any(q.intersects(x) for x in rects) and not any(q.intersects(x) for x in taken))
                hit = next((g for g, rr in enumerate(rects) if rr.intersects(r)), None)
                if hit is not None or not clear(r):
                    rr = rects[hit] if hit is not None else r
                    cands = []
                    for n in range(6):                  # beside, then above/below the box it would cover
                        dy = n * (k + 4)
                        cands += [QPointF(rr.right() + 4 + k / 2, rr.top() + k / 2 + dy),
                                  QPointF(rr.left() - 4 - k / 2, rr.top() + k / 2 + dy)]
                    for n in range(6):
                        dx = n * (k + 4)
                        cands += [QPointF(rr.left() + k / 2 + dx, rr.bottom() + 4 + k / 2),
                                  QPointF(rr.left() + k / 2 + dx, rr.top() - 4 - k / 2)]
                    for c in cands:
                        q = QRectF(r)
                        q.moveCenter(c)
                        if clear(q):
                            r = q
                            break
            pos[letter] = (r, color, text, bool(auto and auto[0]))
        self._mrects = {letter: v[0] for letter, v in pos.items()}
        for gi, letters in enumerate(self.links if part in ("all", "links") else []):
            if gi >= len(rects):
                break
            for letter in letters:
                if letter not in pos:
                    continue
                c = QColor(pos[letter][1])
                c.setAlpha(110)
                p.setPen(QPen(c, 1.4, Qt.PenStyle.DashLine))
                p.drawLine(rects[gi].center(), pos[letter][0].center())
        if part == "links":
            return
        f = p.font()
        for letter, (r, color, text, auto) in pos.items():
            fill = QColor(color)
            if auto:                                     # placed automatically: lighter, dashed edge
                fill.setAlpha(170)
                p.setPen(QPen(QColor(T["text"]), 1.5, Qt.PenStyle.DashLine))
            else:
                p.setPen(QPen(QColor(T["bg"]), 2))
            p.setBrush(fill)
            p.drawRoundedRect(r, 6, 6)
            p.setPen(QColor(T["ink"] if T.get("mode") == "dark" else "#ffffff"))
            f.setBold(True)
            f.setPointSizeF(11 if len(letter) == 1 else 8)
            p.setFont(f)
            p.drawText(r.adjusted(0, -6, 0, 0), int(Qt.AlignmentFlag.AlignCenter), letter)
            f.setPointSizeF(6.5)
            f.setBold(False)
            p.setFont(f)
            p.drawText(r.adjusted(0, 18, 0, 0), int(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop), text)


class StagePlotPage(Page):
    def save_image(self) -> None:
        name = re.sub(r"[^\w\- ]", "", self.win.doc.state.show_name).strip().replace(" ", "_") or "stage_plot"
        start = os.path.join(self.win._last_dir(), f"{name}_stage_plot.png")
        path, _f = QFileDialog.getSaveFileName(self, "Save stage plot", start, "PNG image (*.png)")
        if not path:
            return
        if not path.lower().endswith(".png"):
            path += ".png"
        v = self.view
        old = v.size()
        v.resize(1600, 1000)                         # render at a fixed, print-friendly size
        img = QImage(v.size() * 2, QImage.Format.Format_ARGB32)
        img.setDevicePixelRatio(2)
        img.fill(QColor(T["surface"]))
        v.render(img)
        v.resize(old)
        if img.save(path):
            self.win.toast(f"Saved {os.path.basename(path)}")
        else:
            QMessageBox.warning(self, "Save image", f"Could not write {path}")

    def __init__(self, win: "MainWindow") -> None:
        super().__init__()
        self.win = win
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 18, 22, 14)
        top = QHBoxLayout()
        title = QLabel("Stage Plot")
        title.setObjectName("PageTitle")
        self.mode = QComboBox()
        self.mode.addItems(PLOT_MODES)
        self.mode.setToolTip("Stage positions: where each channel sits — read from the rider's plot, "
                             "or wherever you drag it.\nLocation: each channel's Location column.\n"
                             "Instrument group: a standard band layout.\nDragging a box in any view saves positions.")
        self.mode.currentIndexChanged.connect(lambda _i: self.refresh())
        self.show_out = QCheckBox("Show monitors")
        self.show_out.setChecked(True)
        self.show_out.toggled.connect(lambda _b: self.refresh())
        self.show_boxes = QCheckBox("Stage boxes")
        self.show_boxes.setChecked(True)
        self.show_boxes.setToolTip("Show the stage boxes; drag them to where they really sit")
        self.show_boxes.toggled.connect(lambda _b: self.refresh())
        self.hint = QLabel("")
        self.hint.setObjectName("Dim")
        top.addWidget(title)
        top.addSpacing(10)
        top.addWidget(QLabel("Arrange by"))
        top.addWidget(self.mode)
        top.addWidget(self.show_out)
        top.addWidget(self.show_boxes)
        top.addSpacing(8)
        top.addWidget(self.hint, 1)
        b_rider = QPushButton("Import rider…")
        b_rider.setToolTip("Read channels and positions from an artist rider PDF (Ctrl+Shift+I)")
        b_rider.clicked.connect(lambda: self.win.import_rider())
        b_img = QPushButton("Save image…")
        b_img.setToolTip("Save this stage plot as a PNG")
        b_img.clicked.connect(self.save_image)
        self.b_reset = QPushButton("Reset positions")
        self.b_reset.setToolTip("Forget dragged / imported positions for this act (can be undone)")
        self.b_reset.clicked.connect(self.reset_positions)
        b_patch = QToolButton()
        b_patch.setText("Patch by position")
        b_patch.setToolTip("Patch every channel to the nearest stage box with room")
        b_patch.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)
        b_patch.clicked.connect(lambda: self.patch_by_position(False))
        pm = QMenu(b_patch)
        pm.addAction("Patch unpatched channels (keep existing patch)", lambda: self.patch_by_position(False))
        pm.addAction("Re-patch everything by position…", lambda: self.patch_by_position(True))
        pm.addSeparator()
        pm.addAction("Place boxes automatically (keep this layout)", self.place_boxes)
        pm.addAction("Forget box positions (auto-place again)", self.forget_boxes)
        pm.addSeparator()
        self.a_desk = pm.addAction("Monitor desk on stage (channels next to it go straight in)")
        self.a_desk.setCheckable(True)
        self.a_desk.toggled.connect(lambda on: self._desk_opt("on", on))
        self.a_iem = pm.addAction("IEM transmitters at the monitor desk")
        self.a_iem.setCheckable(True)
        self.a_iem.toggled.connect(lambda on: self._desk_opt("iem", on))
        self.a_rf = pm.addAction("Wireless mic receivers at the monitor desk")
        self.a_rf.setCheckable(True)
        self.a_rf.toggled.connect(lambda on: self._desk_opt("rf", on))
        pm.aboutToShow.connect(self._sync_desk_menu)
        b_patch.setMenu(pm)
        top.addWidget(b_patch)
        top.addWidget(self.b_reset)
        top.addWidget(b_rider)
        top.addWidget(b_img)
        lay.addLayout(top)
        self.view = StagePlotView()
        self.view.moved.connect(self._moved)
        self.view.boxMoved.connect(self._box_moved)
        self._members: list = []
        wrap = QScrollArea()
        wrap.setWidgetResizable(True)
        wrap.setObjectName("Card")
        wrap.setWidget(self.view)
        lay.addWidget(wrap, 1)
        self._auto = True

    def reset_positions(self) -> None:
        st = self.win.doc.state
        if not any(r.get("pos") for r in st.inputs + st.outputs):
            self.win.toast("No saved positions in this act")
            return

        def mut(s_: State) -> None:
            for r in s_.inputs + s_.outputs:
                r.pop("pos", None)
        self.win.doc.edit("reset stage positions", mut)
        self.win.toast("Positions cleared · Ctrl+Z to undo")

    def _box_moved(self, letter: str, x: float, y: float) -> None:
        if not self.win._unlocked():
            self.refresh()
            return

        def mut(s_: State) -> None:
            if letter == "MON":
                s_.desk["pos"] = [round(x, 3), round(y, 3)]
            elif letter in s_.boxes:
                s_.boxes[letter]["pos"] = [round(x, 3), round(y, 3)]
        self.win.doc.edit("move monitor desk" if letter == "MON" else f"move box {letter} on stage", mut)

    def _sync_desk_menu(self) -> None:
        d = self.win.doc.state.desk
        for a, k in ((self.a_desk, "on"), (self.a_iem, "iem"), (self.a_rf, "rf")):
            a.blockSignals(True)
            a.setChecked(bool(d.get(k)))
            a.blockSignals(False)

    def _desk_opt(self, key: str, on: bool) -> None:
        if not self.win._unlocked() or bool(self.win.doc.state.desk.get(key)) == on:
            return

        def mut(s_: State) -> None:
            s_.desk[key] = on
        what = {"on": "monitor desk ", "iem": "IEMs at monitor desk ", "rf": "wireless at monitor desk "}[key]
        self.win.doc.edit(what + ("on" if on else "off"), mut)
        self.win.toast("Applies the next time you patch by position")

    def place_boxes(self) -> None:
        """Turn the automatic box layout into saved positions you can then fine-tune by dragging."""
        st = self.win.doc.state
        auto = {b: st.box_pos(b) for b in st.box_ids if st.box_is_auto(b)}
        if not auto:
            self.win.toast("Every box already has a position — use “Forget box positions” to start over")
            return

        def mut(s_: State) -> None:
            for b, p_ in auto.items():
                s_.boxes[b]["pos"] = list(p_)
        self.win.doc.edit("place stage boxes", mut)
        self.win.toast(f"Placed {len(auto)} box(es) — drag any of them to adjust")

    def forget_boxes(self) -> None:
        def mut(s_: State) -> None:
            for b in s_.box_ids:
                s_.boxes[b].pop("pos", None)
        self.win.doc.edit("auto-place stage boxes", mut)

    def patch_by_position(self, everything: bool) -> None:
        if not self.win._unlocked():
            return
        if everything and QMessageBox.question(
                self, "Re-patch by position", "Clear the patch of every named channel in this act and patch them "
                "again to the nearest stage boxes?\n\nYou can undo this with Ctrl+Z.") != QMessageBox.StandardButton.Yes:
            return
        res = {}

        def mut(s_: State) -> None:
            far = 0
            for kind in ("in", "out"):
                rows = [i for i, r in enumerate(s_.rows(kind)) if r["name"]]
                if everything:
                    for i in rows:
                        s_.unpatch(kind, i)
                d, mi = s_.auto_patch(kind, rows, switch_sockets=True, desk=True)
                far += s_.last_far
                res["direct"] = res.get("direct", 0) + s_.last_direct
                res["sw"] = res.get("sw", 0) + s_.last_switched
                res[kind] = (d, mi)
            res["far"] = far
        self.win.doc.edit("patch by stage position", mut)
        done = sum(v[0] for k, v in res.items() if k in ("in", "out"))
        missing = sum(v[1] for k, v in res.items() if k in ("in", "out"))
        msg = f"Patched {done} channel(s) by position"
        if res.get("direct"):
            msg += f" · {res['direct']} straight into a desk (↳ in Note)"
        if res.get("sw"):
            msg += f" · switched {res['sw']} socket(s) IN/OUT"
        if res.get("far"):
            msg += f" · {res['far']} sent to a farther box (marked ⚠ in Note)"
        if missing:
            msg += f" · {missing} had no free socket"
        self.win.toast(msg)

    def _moved(self, idx: int, x: float, y: float) -> None:
        """A box was dropped: it gets the new spot; every other box keeps where it is now."""
        if not (0 <= idx < len(self._members)) or not self.win._unlocked():
            self.refresh()
            return
        boxes = [(g[0], g[1], m) for g, m in zip(self.view.groups, self._members)]

        def mut(s_: State) -> None:
            for k, (bx, by, members) in enumerate(boxes):
                nx, ny = (x, y) if k == idx else (bx, by)
                for kind, i, dy in members:
                    rows = s_.rows(kind)
                    if i < len(rows) and rows[i]["name"] and (k == idx or not rows[i].get("pos")):
                        rows[i]["pos"] = [round(nx, 3), round(min(1.0, max(0.0, ny - dy)), 3)]
        self.win.doc.edit("move on stage plot", mut)
        if self.mode.currentIndex() != 0:
            self.mode.setCurrentIndex(0)                 # positions now exist: show them

    def refresh(self) -> None:
        st = self.win.doc.state
        named = [(i, r) for i, r in enumerate(st.inputs) if r["name"]]
        has_pos = any(r.get("pos") for _, r in named)
        if self._auto:                              # pick a sensible default the first time
            self._auto = False
            self.mode.blockSignals(True)
            self.mode.setCurrentIndex(0 if has_pos else
                                      1 if any(r["location"] for _, r in named) else 2)
            self.mode.blockSignals(False)
        mode = PLOT_MODES[self.mode.currentIndex()]
        hints = {"Stage positions": "Positions from the rider's plot or where you dragged them." if has_pos else
                 "No positions yet — drag boxes to place them, or import a rider with a stage plot.",
                 "Location": "Built from each channel's Location (Stage L, Drums, Center…).",
                 "Instrument group": "A standard layout by instrument group."}
        self.hint.setText(hints[mode])
        self.b_reset.setEnabled(any(r.get("pos") for r in st.inputs + st.outputs))
        self.view.editable = not self.win.doc.locked
        groups, self._members = compute_plot(st, mode, self.show_out.isChecked())
        markers, links = plot_boxes(st, self._members) if self.show_boxes.isChecked() else ([], [])
        self.view.set_data(st.show_name, groups, markers, links)


# ─────────────────────────────────────────────────────────────────────────────
#  Rider import (artist PDF -> channels, groups, stage positions)
# ─────────────────────────────────────────────────────────────────────────────
GROUP_NAMES = ["Drums", "Percussion", "Bass", "Guitars", "Keys", "Vocals", "Brass/Wind", "Strings",
               "Playback", "Ambience", "Talkback", "Other"]


class RiderWorker(QThread):
    progress = Signal(str)
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, path: str, force_ocr: bool, read_plot: bool) -> None:
        super().__init__()
        self.path, self.force_ocr, self.read_plot = path, force_ocr, read_plot
        self._cancel = False

    def cancel(self) -> None:
        self._cancel = True

    def run(self) -> None:
        try:
            res = RI.import_rider(self.path, force_ocr=self.force_ocr, read_plot=self.read_plot,
                                  progress=self.progress.emit, cancelled=lambda: self._cancel)
            self.done.emit(res)
        except RI.ImportCancelled:
            self.failed.emit("")
        except (ValueError, SystemExit) as ex:
            self.failed.emit(str(ex))
        except Exception as ex:                                     # noqa: BLE001
            self.failed.emit(f"Could not read this PDF ({type(ex).__name__}: {ex})")


class RiderImportDialog(QDialog):
    IN_COLS = ["", "Ch", "Name", "Mic / DI", "Group", "Location", "Player", "Note"]
    OUT_COLS = ["", "Out", "Name", "Gear", "Player", "Note"]

    def __init__(self, win: "MainWindow", path: str | None = None) -> None:
        super().__init__(win)
        self.win, self.worker, self.result, self.path = win, None, None, None
        self.setWindowTitle("Import artist rider")
        self.setAcceptDrops(True)
        self.resize(1040, 720)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 16, 20, 14)
        lay.setSpacing(10)
        head = QLabel("Import artist rider")
        head.setObjectName("PageTitle")
        sub = QLabel("Reads the input list, monitor outputs, instrument groups and the stage plot from a rider PDF. "
                     "Nothing is added until you press Import — and it can be undone.")
        sub.setObjectName("Dim")
        sub.setWordWrap(True)
        lay.addWidget(head)
        lay.addWidget(sub)

        # file picker / drop zone
        self.drop = QFrame()
        self.drop.setObjectName("Card")
        dl = QHBoxLayout(self.drop)
        dl.setContentsMargins(14, 12, 14, 12)
        self.file_lbl = QLabel("Drop a rider PDF here, or")
        self.file_lbl.setWordWrap(True)
        self.btn_browse = QPushButton("Choose PDF…")
        self.btn_browse.clicked.connect(self._browse)
        self.opt_plot = QCheckBox("Read stage plot")
        self.opt_ocr = QCheckBox("Force OCR")
        s = win.settings
        self.opt_plot.setChecked(str(s.value("rider/plot", "true")) == "true")
        self.opt_ocr.setChecked(str(s.value("rider/ocr", "false")) == "true")
        self.opt_plot.setToolTip("Look for a STAGE PLOT page and place each channel where the plot shows it.")
        self.opt_ocr.setToolTip("Read the pages as images. Use for scanned riders (slower).")
        ok, msg = RI.ocr_status() if RI else (False, "")
        self.ocr_lbl = QLabel(("● " if ok else "○ ") + msg)
        self.ocr_lbl.setObjectName("Dim")
        self.ocr_lbl.setToolTip("OCR is only needed for scanned riders and stage plots drawn as pictures.")
        if not ok:
            self.opt_ocr.setEnabled(False)
        dl.addWidget(self.file_lbl, 1)
        dl.addWidget(self.btn_browse)
        dl.addSpacing(12)
        dl.addWidget(self.opt_plot)
        dl.addWidget(self.opt_ocr)
        dl.addWidget(self.ocr_lbl)
        lay.addWidget(self.drop)

        # progress
        prow = QHBoxLayout()
        self.bar = QProgressBar()
        self.bar.setRange(0, 0)
        self.bar.setMaximumHeight(8)
        self.bar.setTextVisible(False)
        self.status = QLabel("")
        self.status.setObjectName("Dim")
        self.btn_stop = QPushButton("Stop")
        self.btn_stop.clicked.connect(self._stop)
        prow.addWidget(self.status)
        prow.addWidget(self.bar, 1)
        prow.addWidget(self.btn_stop)
        self.prog = QWidget()
        self.prog.setLayout(prow)
        self.prog.hide()
        lay.addWidget(self.prog)

        # result
        self.res = QWidget()
        rl = QVBoxLayout(self.res)
        rl.setContentsMargins(0, 0, 0, 0)
        self.summary = QLabel("")
        self.summary.setWordWrap(True)
        self.summary.setTextFormat(Qt.TextFormat.RichText)
        self.warn = QLabel("")
        self.warn.setWordWrap(True)
        self.warn.setStyleSheet(f"color: {T['yellow']};")
        rl.addWidget(self.summary)
        rl.addWidget(self.warn)
        form = QHBoxLayout()
        self.name = QLineEdit()
        self.name.setMaxLength(60)
        self.day = QComboBox()
        for i in range(len(win.doc.days)):
            self.day.addItem(win.doc.day_label(i))
        self.day.setCurrentIndex(min(win.doc.act.day, self.day.count() - 1))
        self.stage = QComboBox()
        self.stage.addItems(list(win.doc.ev.get("stages") or ["Main Stage"]))
        self.stage.setCurrentText(win.doc.act.stage)
        self.target = QComboBox()
        self.target.addItems(["Add as a new act", f"Replace channels of “{win.doc.act.name}”"])
        for lbl, w in (("Act", self.name), ("Day", self.day), ("Stage", self.stage), ("Import as", self.target)):
            form.addWidget(QLabel(lbl))
            form.addWidget(w, 2 if w is self.name else 1)
        rl.addLayout(form)
        self.tabs = QTabWidget()
        self.t_in = self._table(self.IN_COLS)
        self.t_out = self._table(self.OUT_COLS)
        self.tabs.addTab(self.t_in, "Inputs")
        self.tabs.addTab(self.t_out, "Outputs")
        rl.addWidget(self.tabs, 1)
        legend = QLabel("Untick rows you don't want. Every cell can be edited. "
                        "<span style='color:%s'>■</span> rows worth a second look (no mic/DI, unclear group, or not on the plot)."
                        % T["yellow"])
        legend.setObjectName("Dim")
        legend.setTextFormat(Qt.TextFormat.RichText)
        rl.addWidget(legend)
        self.res.hide()
        lay.addWidget(self.res, 1)
        self.empty = QLabel("📄\n\nNo rider loaded yet")
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty.setObjectName("Dim")
        lay.addWidget(self.empty, 1)

        # bottom
        bottom = QHBoxLayout()
        self.opt_boxes = QCheckBox("Use my current stage boxes")
        self.opt_boxes.setToolTip("Keep the box layout of the current act. Untick to use the box layout "
                                  "the importer suggests for this rider.")
        self.opt_rpatch = QCheckBox("Use the rider's own box patch")
        self.opt_rpatch.setToolTip("The rider has a SUBBOX / BOX column (A1, B5…): patch those channels exactly there.")
        self.opt_rpatch.setChecked(True)
        self.opt_rpatch.hide()
        self.opt_patch = QCheckBox("Auto-patch")
        self.opt_open = QCheckBox("Show stage plot afterwards")
        bottom.addWidget(self.opt_rpatch)
        for w, key, default in ((self.opt_boxes, "boxes", "true"), (self.opt_patch, "patch", "true"),
                                (self.opt_open, "open", "true")):
            w.setChecked(str(s.value(f"rider/{key}", default)) == "true")
            bottom.addWidget(w)
        bottom.addStretch(1)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        self.btn_import = QPushButton("Import")
        self.btn_import.setObjectName("Primary")
        self.btn_import.setEnabled(False)
        self.btn_import.clicked.connect(self._import)
        bottom.addWidget(cancel)
        bottom.addWidget(self.btn_import)
        lay.addLayout(bottom)
        if RI is None:
            self.file_lbl.setText("The rider importer isn't available: rider_import.py or pdfplumber is missing.\n"
                                  "Install with:  pip install pdfplumber")
            self.btn_browse.setEnabled(False)
        elif path:
            QTimer.singleShot(0, lambda: self.load(path))

    def _table(self, cols: list) -> QTableWidget:
        t = QTableWidget(0, len(cols))
        t.setHorizontalHeaderLabels(cols)
        t.verticalHeader().setVisible(False)
        t.setAlternatingRowColors(True)
        t.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        h = t.horizontalHeader()
        h.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        h.setStretchLastSection(True)
        return t

    # ---- loading ----
    def _browse(self) -> None:
        start = str(self.win.settings.value("rider/dir", self.win._last_dir()))
        path, _f = QFileDialog.getOpenFileName(self, "Choose a rider PDF", start, "PDF files (*.pdf);;All files (*)")
        if path:
            self.load(path)

    def dragEnterEvent(self, e) -> None:
        if e.mimeData().hasUrls() and any(u.toLocalFile().lower().endswith(".pdf") for u in e.mimeData().urls()):
            e.acceptProposedAction()

    def dropEvent(self, e) -> None:
        for u in e.mimeData().urls():
            if u.toLocalFile().lower().endswith(".pdf"):
                self.load(u.toLocalFile())
                break

    def load(self, path: str) -> None:
        if RI is None or (self.worker and self.worker.isRunning()):
            return
        self.path = path
        self.win.settings.setValue("rider/dir", os.path.dirname(path))
        self.file_lbl.setText(f"<b>{html.escape(os.path.basename(path))}</b>")
        self.btn_import.setEnabled(False)
        self.btn_browse.setEnabled(False)
        self.status.setText("Starting…")
        self.prog.show()
        self.worker = RiderWorker(path, self.opt_ocr.isChecked(), self.opt_plot.isChecked())
        self.worker.progress.connect(self.status.setText)
        self.worker.done.connect(self._loaded)
        self.worker.failed.connect(self._failed)
        self.worker.finished.connect(lambda: (self.prog.hide(), self.btn_browse.setEnabled(True)))
        self.worker.start()

    def _stop(self) -> None:
        if self.worker:
            self.worker.cancel()
            self.status.setText("Stopping…")

    def _failed(self, msg: str) -> None:
        if msg:
            QMessageBox.warning(self, "Rider import", msg)

    def _loaded(self, res: dict) -> None:
        self.result = res
        p = res["parsed"]
        names = {a.name.lower() for a in self.win.doc.acts}
        name, n = res["name"], 2
        while name.lower() in names:
            name, n = f"{res['name']} ({n})", n + 1
        self.name.setText(name)
        plot = p.get("plot") or {}
        chips = [f"<b>{len(p['inputs'])}</b> inputs", f"<b>{len(p['outputs'])}</b> outputs"]
        groups: dict = {}
        for r in p["inputs"]:
            groups[r.get("group") or "Other"] = groups.get(r.get("group") or "Other", 0) + 1
        chips.append(" · ".join(f"{g} {c}" for g, c in sorted(groups.items(), key=lambda kv: -kv[1])))
        if plot.get("page"):
            chips.append(f"stage plot on page {plot['page']} → {plot['placed_in']} inputs placed")
        else:
            chips.append("no stage plot read — positions come from instrument groups")
        if res.get("ocr"):
            chips.append("read with OCR — check spelling")
        if plot.get("players"):
            chips.append("musicians: " + html.escape(", ".join(plot["players"])))
        self.summary.setText(" &nbsp;•&nbsp; ".join(chips))
        self.warn.setText("\n".join("⚠ " + w for w in res["warnings"]))
        self.warn.setVisible(bool(res["warnings"]))
        self._fill(self.t_in, [[r["ch"], r["name"], r["gear"], r.get("group", ""), r.get("location", ""),
                                r.get("player", ""), r.get("note", "")] for r in p["inputs"]],
                   [not r["gear"] or r.get("group") in ("", "Other") or (plot.get("page") and not r.get("pos"))
                    for r in p["inputs"]], group_col=4)
        self._fill(self.t_out, [[r.get("n", i + 1), r["name"], r["gear"], r.get("player", ""), r.get("note", "")]
                                for i, r in enumerate(p["outputs"])], [False] * len(p["outputs"]))
        has_sbox = any(r.get("sbox") for r in p["inputs"])
        self.opt_rpatch.setVisible(has_sbox)
        if has_sbox:
            chips.append("the rider gives its own stage box patch")
            self.summary.setText(" &nbsp;•&nbsp; ".join(chips))
        if plot.get("desk"):
            self.summary.setText(self.summary.text() + " &nbsp;•&nbsp; monitor desk position read from the plot")
        self.tabs.setTabText(0, f"Inputs ({len(p['inputs'])})")
        self.tabs.setTabText(1, f"Outputs ({len(p['outputs'])})")
        self.empty.hide()
        self.res.show()
        self.btn_import.setEnabled(bool(p["inputs"] or p["outputs"]))

    def _fill(self, t: QTableWidget, rows: list, flags: list, group_col: int = -1) -> None:
        t.setRowCount(0)
        t.setRowCount(len(rows))
        warn = QColor(T["yellow"])
        warn.setAlpha(40)
        for i, (vals, flag) in enumerate(zip(rows, flags)):
            chk = QTableWidgetItem()
            chk.setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled)
            chk.setCheckState(Qt.CheckState.Checked)
            t.setItem(i, 0, chk)
            for c, v in enumerate(vals, start=1):
                it = QTableWidgetItem(str(v))
                if c == 1:
                    it.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
                    it.setTextAlignment(int(Qt.AlignmentFlag.AlignCenter))
                if c == group_col and v:
                    col = QColor(BOX_COLORS[GROUP_NAMES.index(v) % len(BOX_COLORS)] if v in GROUP_NAMES else T["dim"])
                    it.setForeground(col)
                if flag:
                    it.setBackground(warn)
                t.setItem(i, c, it)
        t.resizeColumnsToContents()
        for c in range(t.columnCount()):
            t.setColumnWidth(c, min(t.columnWidth(c) + 12, 260))

    # ---- importing ----
    def _rows(self, t: QTableWidget, src: list, keys: list) -> list:
        out = []
        for i, r in enumerate(src):
            if i >= t.rowCount() or t.item(i, 0).checkState() != Qt.CheckState.Checked:
                continue
            r = dict(r)
            for c, k in enumerate(keys, start=2):
                it = t.item(i, c)
                r[k] = (it.text() if it else "").strip()[:80]
            if r["name"]:
                out.append(r)
        return out

    def _import(self) -> None:
        if not self.result or not self.win._unlocked():
            return
        p = self.result["parsed"]
        ins = self._rows(self.t_in, p["inputs"], ["name", "gear", "group", "location", "player", "note"])
        outs = self._rows(self.t_out, p["outputs"], ["name", "gear", "player", "note"])
        if not ins and not outs:
            QMessageBox.information(self, "Rider import", "Nothing is ticked.")
            return
        name = self.name.text().strip() or "Imported act"
        data = RI.make_act(name, {**p, "inputs": ins, "outputs": outs})
        data["day"], data["stage"] = self.day.currentIndex(), self.stage.currentText()
        new = Act.from_json(data)
        doc, s = self.win.doc, self.win.settings
        if self.opt_boxes.isChecked():                 # keep the user's real stage boxes
            cur = doc.state
            snap = cur.snapshot()
            snap["show"] = name
            snap["cfg"] = dict(cur.cfg, inputs=max(cur.cfg["inputs"], new.state.cfg["inputs"]),
                               outputs=max(cur.cfg["outputs"], new.state.cfg["outputs"]))
            pad = lambda rows, n, blank: [dict(r, box=NO_BOX, socket=0) for r in rows] + \
                [blank() for _ in range(n - len(rows))]
            snap["inputs"] = pad(new.state.inputs, snap["cfg"]["inputs"], blank_input)
            snap["outputs"] = pad(new.state.outputs, snap["cfg"]["outputs"], blank_output)
            if data["patch"].get("desk"):
                snap["desk"] = norm_desk(data["patch"]["desk"])       # the rider's plot shows monitor world
            new.state.restore(snap)
            if self.opt_rpatch.isVisible() and self.opt_rpatch.isChecked():
                st_ = new.state                            # put the rider's own patch onto my boxes
                for i, r in enumerate(ins):
                    sb = r.get("sbox")
                    k = r["ch"] - 1
                    if not sb or not 0 <= k < len(st_.inputs) or sb[0] not in st_.boxes or not 1 <= sb[1] <= st_.n_sockets:
                        continue
                    if st_.mode(sb[0], sb[1]) != "IN" and sb[1] > st_.fixed_in:
                        st_.boxes[sb[0]]["socket_mode"][sb[1] - 1] = "IN"
                    if st_.socket_free("in", sb[0], sb[1], me=("in", k)):
                        st_.patch("in", k, sb[0], sb[1])
        elif not (self.opt_rpatch.isVisible() and self.opt_rpatch.isChecked()):
            for r in new.state.inputs:                       # rider patch not wanted: start unpatched
                if not r.get("direct"):
                    r["box"], r["socket"] = NO_BOX, 0
        if self.opt_patch.isChecked():
            st = new.state
            st.auto_patch("in", [i for i, r in enumerate(st.inputs) if r["name"]], switch_sockets=True, desk=True)
            st.auto_patch("out", [i for i, r in enumerate(st.outputs) if r["name"]], switch_sockets=True, desk=True)
        if self.target.currentIndex() == 0:
            if len(doc.acts) >= MAX_ACTS:
                QMessageBox.warning(self, "Rider import", f"A show can hold at most {MAX_ACTS} acts.")
                return
            if not doc.edit_project(f"import rider “{name}”", lambda d: d.acts.append(new)):
                return
            doc.select_act(new.id)
        else:
            snap = new.state.snapshot()
            snap["show"] = doc.state.show_name
            doc.edit("import rider channels", lambda st: st.restore(snap))
        for key, w in (("plot", self.opt_plot), ("ocr", self.opt_ocr), ("boxes", self.opt_boxes),
                       ("patch", self.opt_patch), ("open", self.opt_open)):
            s.setValue(f"rider/{key}", "true" if w.isChecked() else "false")
        st = doc.state
        unpatched = sum(1 for r in st.inputs + st.outputs
                        if r["name"] and not r.get("direct") and (r["box"] == NO_BOX or not r["socket"]))
        self.win.toast(f"Imported {len(ins)} inputs and {len(outs)} outputs from the rider"
                       + (f" · {unpatched} not patched (no free sockets)" if self.opt_patch.isChecked() and unpatched
                          else "") + " · Ctrl+Z to undo")
        if self.opt_open.isChecked():
            self.win.plot_page._auto = True
            self.win.show_page(self.win.pages.index(self.win.plot_page))
        self.accept()

    def done(self, r: int) -> None:          # closing while reading: stop the worker first
        if self.worker and self.worker.isRunning():
            self.worker.cancel()
            self.worker.wait(20000)
        super().done(r)


# ─────────────────────────────────────────────────────────────────────────────
#  Engineer tools: equipment list and line check
# ─────────────────────────────────────────────────────────────────────────────
_BRANDS = re.compile(r"\b(shure|sennheiser|audix|akg|audio[\s-]?technica|neumann|beyer\w*|electro[\s-]?voice|ev|"
                     r"radial|bss|klark|countryman|dpa|rode|telefunken|heil|avalon)\b", re.I)
_WIRELESS = re.compile(r"\b(wireless|wir|ur\d|ulx\w*|qlx\w*|axient|ad\d|slx\w*|ew\s?\d+|skm|psm|rf)\b", re.I)
_DI = re.compile(r"\b(d\.?i\.?|di\s?box|j48|ar[\s-]?133|pro\s?di|pro\s?48|dn100|adb|radial|stereo\s?di|passive\s?di|"
                 r"active\s?di)\b", re.I)
_LINE = re.compile(r"^\s*(xlr|line|jack|cable|cabo|direct\w*|directo)\s*$", re.I)
_ARTIST = re.compile(r"artist|artista|\(\*\)|band\s?own", re.I)
_STANDS = [("Tall boom stand", re.compile(r"\b(tall|gra(nde)?|grande|big|high|alto)\b", re.I)),
           ("Short boom stand", re.compile(r"\b(short|peq(ueno)?|pequeno|small|low|baixo)\b", re.I)),
           ("Clip / drum mount", re.compile(r"\b(clip|clamp|mount|garra)\b", re.I))]


def gear_kind(g: str) -> tuple:
    """-> (category, display name) for one Mic / DI cell."""
    g = (g or "").strip()
    if not g:
        return ("", "")
    if _ARTIST.search(g):
        return ("Provided by artist", "Artist's own")
    if _LINE.match(g):
        return ("Lines", "XLR / line")
    if _WIRELESS.search(g):
        model = re.sub(r"\s+", " ", _BRANDS.sub("", re.sub(r"\(.*?\)", "", g))).strip(" –-*")
        return ("Wireless", model or g)
    if _DI.search(g) and not re.search(r"\b(sm|beta|e\d{3}|md|km|c\d{3})", g, re.I):
        return ("DI boxes", re.sub(r"\s+", " ", _BRANDS.sub("", g)).strip() or "DI")
    model = re.sub(r"\(.*?\)", "", g)
    model = re.sub(r"\s+", " ", _BRANDS.sub("", model)).strip(" –-*/")
    return ("Microphones", model or g)


def _out_count(name: str) -> tuple:
    """Monitor outputs -> (category, units). '4 x MON' counts four wedges."""
    low = name.lower()
    m = re.search(r"(\d+)\s*x\s*(mon|wedge|sub|fill)", low)
    n = int(m.group(1)) if m else 1
    if re.search(r"\b(iem|in[\s-]?ear|ear)\b", low):
        return ("In-ear mixes", 1)
    if re.search(r"\bsub\b|sub-?grave", low):
        return ("Subs", n)
    if "fill" in low or re.search(r"\bsf\b", low):
        return ("Side / drum fills", n)
    if re.search(r"\b(mon|wedge|monitor|cunha)\b", low):
        return ("Wedges", n)
    if re.search(r"\b(xlr|line|out)\b", low):
        return ("Line outputs", n)
    return ("Other outputs", 1)


def equipment_for(st: "State") -> dict:
    """{(category, item): count} for one act."""
    out: dict = {}

    def bump(cat, item, n=1):
        out[(cat, item)] = out.get((cat, item), 0) + n
    for r in st.inputs:
        if not r["name"]:
            continue
        cat, item = gear_kind(r.get("gear", ""))
        if cat:
            # the same model written differently ("SM58", "Shure Sm58") counts as one
            bump(cat, item.upper() if cat == "Microphones" and len(item) <= 12 else item)
        text = f"{r.get('note', '')} {r.get('gear', '')}"
        if re.search(r"\b48\s?v\b|phantom", text, re.I) and not re.search(r"\b(no|sem|without|off)\s*48\s?v", text, re.I):
            bump("Power", "48V phantom channels")
        stand = next((lbl for lbl, pat in _STANDS if re.search(r"stand|trip|tripé", r.get("note", ""), re.I)
                      and pat.search(r.get("note", ""))), "")
        if stand:
            bump("Stands", stand)
    seen_pairs = set()
    for r in st.outputs:
        if not r["name"]:
            continue
        base = re.sub(r"\s+[LR]$", "", r["name"]).strip()
        cat, n = _out_count(base)
        if (cat, base) in seen_pairs:              # a stereo pair is one mix / one set of boxes
            continue
        seen_pairs.add((cat, base))
        bump(cat, "count", n)
    return out


CAT_ORDER = ["Microphones", "DI boxes", "Wireless", "Lines", "Provided by artist", "Power", "Stands",
             "In-ear mixes", "Wedges", "Side / drum fills", "Subs", "Line outputs", "Other outputs"]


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
                    it.setTextAlignment(int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter))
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


class LineCheckDialog(QDialog):
    """Tick channels off during the line check. Space = OK, X = problem, Del = clear."""
    STATES = {"": ("·", "Not checked"), "ok": ("✓", "OK"), "bad": ("✗", "Problem")}

    def __init__(self, win: "MainWindow") -> None:
        super().__init__(win)
        self.win = win
        self.setWindowTitle("Line check")
        self.resize(760, 680)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 14, 18, 12)
        head = QLabel(f"Line check — {win.doc.act.name}")
        head.setObjectName("PageTitle")
        tip = QLabel("Space marks OK and moves on · X marks a problem · Del clears · the result is saved with the show "
                     "and can be undone.")
        tip.setObjectName("Dim")
        tip.setWordWrap(True)
        self.prog = QProgressBar()
        self.prog.setTextVisible(True)
        self.tabs = QTabWidget()
        self.t_in, self.t_out = self._table(), self._table()
        self.tabs.addTab(self.t_in, "Inputs")
        self.tabs.addTab(self.t_out, "Outputs")
        btns = QHBoxLayout()
        for text, fn in (("Mark OK", lambda: self._mark("ok")), ("Problem", lambda: self._mark("bad")),
                         ("Clear", lambda: self._mark("")), ("Reset all…", self._reset)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            btns.addWidget(b)
        btns.addStretch(1)
        close = QPushButton("Done")
        close.setObjectName("Primary")
        close.clicked.connect(self.accept)
        btns.addWidget(close)
        for w_ in (head, tip, self.prog):
            lay.addWidget(w_)
        lay.addWidget(self.tabs, 1)
        lay.addLayout(btns)
        self.refresh()
        self.t_in.setFocus()
        if self.t_in.rowCount():
            self.t_in.selectRow(0)

    def _table(self) -> QTableWidget:
        t = QTableWidget(0, 6)
        t.setHorizontalHeaderLabels(["", "Ch", "Name", "Mic / DI", "Patch", "Note"])
        t.verticalHeader().setVisible(False)
        t.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        t.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        t.horizontalHeader().setStretchLastSection(True)
        t.installEventFilter(self)
        t.cellDoubleClicked.connect(lambda _r, _c: self._mark("ok"))
        return t

    def _kind(self) -> str:
        return "in" if self.tabs.currentIndex() == 0 else "out"

    def _rows(self, kind: str) -> list:
        return [(i, r) for i, r in enumerate(self.win.doc.state.rows(kind)) if r["name"]]

    def refresh(self) -> None:
        colors = {"ok": T["green"], "bad": T["red"], "": T["dim"]}
        done = total = 0
        for kind, t in (("in", self.t_in), ("out", self.t_out)):
            rows = self._rows(kind)
            sel = t.currentRow()
            t.setRowCount(len(rows))
            for k, (i, r) in enumerate(rows):
                stt = r.get("lc", "")
                sym = QTableWidgetItem(self.STATES.get(stt, self.STATES[""])[0])
                sym.setForeground(QColor(colors.get(stt, T["dim"])))
                sym.setTextAlignment(int(Qt.AlignmentFlag.AlignCenter))
                f = sym.font()
                f.setBold(True)
                sym.setFont(f)
                t.setItem(k, 0, sym)
                patch = _patch(r)
                for c, v in enumerate([f"{i + 1:02d}", r["name"], r.get("gear", ""), patch, r.get("note", "")], 1):
                    it = QTableWidgetItem(v)
                    if stt == "bad":
                        it.setForeground(QColor(T["red"]))
                    t.setItem(k, c, it)
                done += stt in ("ok", "bad")
                total += 1
            t.resizeColumnsToContents()
            t.setColumnWidth(0, 34)
            if 0 <= sel < t.rowCount():
                t.selectRow(sel)
        bad = sum(1 for kind in ("in", "out") for _i, r in self._rows(kind) if r.get("lc") == "bad")
        self.prog.setMaximum(max(total, 1))
        self.prog.setValue(done)
        self.prog.setFormat(f"{done} / {total} checked" + (f" · {bad} problem(s)" if bad else ""))

    def _mark(self, state: str) -> None:
        t = self.t_in if self._kind() == "in" else self.t_out
        rows = self._rows(self._kind())
        sel = sorted({ix.row() for ix in t.selectedIndexes()}) or ([t.currentRow()] if t.currentRow() >= 0 else [])
        idx = [rows[k][0] for k in sel if 0 <= k < len(rows)]
        if not idx or not self.win._unlocked():
            return
        kind = self._kind()

        def mut(s_: State) -> None:
            for i in idx:
                if state:
                    s_.rows(kind)[i]["lc"] = state
                else:
                    s_.rows(kind)[i].pop("lc", None)
        self.win.doc.edit("line check", mut, merge="linecheck")
        self.refresh()
        if len(sel) == 1 and state and sel[0] + 1 < t.rowCount():   # move on to the next channel
            t.selectRow(sel[0] + 1)

    def _reset(self) -> None:
        if QMessageBox.question(self, "Line check", "Clear the line check for every channel of this act?") \
                != QMessageBox.StandardButton.Yes:
            return

        def mut(s_: State) -> None:
            for r in s_.inputs + s_.outputs:
                r.pop("lc", None)
        self.win.doc.edit("reset line check", mut)
        self.refresh()

    def eventFilter(self, obj, e) -> bool:
        if e.type() == QEvent.Type.KeyPress and obj in (self.t_in, self.t_out):
            k = e.key()
            if k == Qt.Key.Key_Space:
                self._mark("ok")
                return True
            if k == Qt.Key.Key_X:
                self._mark("bad")
                return True
            if k in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
                self._mark("")
                return True
        return super().eventFilter(obj, e)


# ─────────────────────────────────────────────────────────────────────────────
#  Compare two acts
# ─────────────────────────────────────────────────────────────────────────────
class CompareActsDialog(QDialog):
    def __init__(self, win: "MainWindow") -> None:
        super().__init__(win)
        self.win = win
        self.setWindowTitle("Compare two acts")
        self.resize(640, 520)
        lay = QVBoxLayout(self)
        row = QHBoxLayout()
        self.a = QComboBox()
        self.b = QComboBox()
        for combo in (self.a, self.b):
            for act in win.doc.sorted_acts():
                combo.addItem(act.name, act.id)
            combo.currentIndexChanged.connect(lambda _i: self._render())
        if self.b.count() > 1:
            self.b.setCurrentIndex(1)
        row.addWidget(QLabel("From"))
        row.addWidget(self.a, 1)
        row.addWidget(QLabel("to"))
        row.addWidget(self.b, 1)
        lay.addLayout(row)
        self.out = QPlainTextEdit()
        self.out.setReadOnly(True)
        self.out.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        lay.addWidget(self.out, 1)
        close = QPushButton("Close")
        close.clicked.connect(self.accept)
        lay.addWidget(close, 0, Qt.AlignmentFlag.AlignRight)
        self._render()

    def _render(self) -> None:
        if not hasattr(self, "out"):
            return
        doc = self.win.doc
        aa, ba = doc.act_by_id(self.a.currentData()), doc.act_by_id(self.b.currentData())
        if not aa or not ba or aa is ba:
            self.out.setPlainText("Pick two different acts.")
            return
        lines = diff_states(aa.state, ba.state)
        self.out.setPlainText(f"{aa.name} → {ba.name}\n" + "=" * 40 + "\n\n"
                              + ("\n".join(lines) if lines else "The two patches are identical."))


# ─────────────────────────────────────────────────────────────────────────────
#  Main window
# ─────────────────────────────────────────────────────────────────────────────
# ─────────────────────────────────────────────────────────────────────────────
#  Workspace shell: inspector panel and command palette
# ─────────────────────────────────────────────────────────────────────────────
WORKSPACES = [("Festival", "◷", [PAGE_SCHEDULE, PAGE_EVENT]),
              ("Patch", "▦", [PAGE_OVERVIEW, PAGE_IN, PAGE_OUT, PAGE_BOXES, PAGE_PLOT]),
              ("Deliver", "⇪", [PAGE_CHANGE, PAGE_LABELS])]
TAB_NAMES = {PAGE_SCHEDULE: "Schedule", PAGE_EVENT: "Event", PAGE_OVERVIEW: "Overview", PAGE_IN: "Inputs",
             PAGE_OUT: "Outputs", PAGE_BOXES: "Boxes", PAGE_PLOT: "Stage plot", PAGE_CHANGE: "Changeover",
             PAGE_LABELS: "Documents"}


def glyph_icon(glyph: str, size: int = 22) -> QIcon:
    """A crisp icon drawn from a text glyph, in normal / active colours."""
    icon = QIcon()
    for mode, color in ((QIcon.Mode.Normal, T["dim"]), (QIcon.Mode.Active, T["text"]), (QIcon.Mode.Selected, T["accent"])):
        for st_, c in ((QIcon.State.Off, color), (QIcon.State.On, T["accent"])):
            pm = QPixmap(size * 2, size * 2)
            pm.setDevicePixelRatio(2)
            pm.fill(Qt.GlobalColor.transparent)
            p = QPainter(pm)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            f = p.font()
            f.setPixelSize(int(size * 0.9))
            f.setBold(True)
            p.setFont(f)
            p.setPen(QColor(c))
            p.drawText(QRectF(0, 0, size, size), int(Qt.AlignmentFlag.AlignCenter), glyph)
            p.end()
            icon.addPixmap(pm, mode, st_)
    return icon


class Inspector(QFrame):
    """Right-hand panel. A channel selected in Inputs / Outputs: everything about it, editable.
    Nothing selected: a summary of the act (patch progress, problems, next changeover)."""

    def __init__(self, win: "MainWindow") -> None:
        super().__init__()
        self.win = win
        self.setObjectName("Inspector")
        self.setMinimumWidth(290)
        self.setMaximumWidth(360)
        self.kind, self.row = None, -1
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(8)
        self.head = QLabel("")
        self.head.setObjectName("InspHead")
        self.head.setWordWrap(True)
        self.sub = QLabel("")
        self.sub.setObjectName("Dim")
        self.sub.setWordWrap(True)
        lay.addWidget(self.head)
        lay.addWidget(self.sub)
        # --- channel editor ---
        self.edit = QWidget()
        form = QFormLayout(self.edit)
        form.setContentsMargins(0, 6, 0, 0)
        form.setVerticalSpacing(7)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        self.f = {}
        for key, label in (("name", "Name"), ("gear", "Mic / DI"), ("group", "Group"), ("location", "Location"),
                           ("player", "Musician"), ("note", "Note")):
            e = QLineEdit()
            e.setObjectName("InspField")
            e.editingFinished.connect(lambda k=key: self._commit(k))
            if key in ("gear", "group", "location"):
                comp = QCompleter({"gear": GEAR_HINTS, "group": PLOT_GROUPS, "location": LOC_HINTS}[key], e)
                comp.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
                e.setCompleter(comp)
            self.f[key] = e
            form.addRow(label, e)
        prow = QHBoxLayout()
        self.box = QComboBox()
        self.box.activated.connect(lambda _i: self._commit_patch())
        self.sock = QSpinBox()
        self.sock.setPrefix("S")
        self.sock.setRange(0, 99)
        self.sock.setSpecialValueText("—")
        self.sock.editingFinished.connect(self._commit_patch)
        prow.addWidget(self.box, 2)
        prow.addWidget(self.sock, 1)
        form.addRow("Patch", prow)
        self.where = QLabel("")
        self.where.setObjectName("Dim")
        self.where.setWordWrap(True)
        form.addRow("", self.where)
        lc = QHBoxLayout()
        self.lc = {}
        for st, text in (("ok", "✓ OK"), ("bad", "✗ Problem"), ("", "Clear")):
            b = QPushButton(text)
            b.setObjectName("Chip")
            b.setCheckable(st != "")
            b.clicked.connect(lambda _c=False, s=st: self._linecheck(s))
            self.lc[st] = b
            lc.addWidget(b)
        form.addRow("Line check", lc)
        lay.addWidget(self.edit)
        self.actions = QWidget()
        al = QGridLayout(self.actions)
        al.setContentsMargins(0, 8, 0, 0)
        al.setSpacing(6)
        for k, (text, fn, tip) in enumerate((
                ("⌖  Patch to nearest box", self._autopatch, "Re-patch this channel by its stage position"),
                ("Unpatch", self._unpatch, "Remove this channel's patch"),
                ("Show on stage plot", lambda: self.win.show_page(PAGE_PLOT), "Open the Stage plot"))):
            b = QPushButton(text)
            b.setToolTip(tip)
            b.clicked.connect(fn)
            if k == 0:
                b.setObjectName("Primary")
                al.addWidget(b, 0, 0, 1, 2)
            else:
                al.addWidget(b, 1, k - 1)
        lay.addWidget(self.actions)
        # --- act summary ---
        self.rename = QWidget()
        rl_ = QHBoxLayout(self.rename)
        rl_.setContentsMargins(0, 4, 0, 4)
        lbl = QLabel("Act name")
        lbl.setObjectName("Dim")
        rl_.addWidget(lbl)
        if getattr(win, "show_edit", None) is not None:
            win.show_edit.setFixedWidth(16777215)
            rl_.addWidget(win.show_edit, 1)
        lay.addWidget(self.rename)
        self.summary = QLabel("")
        self.summary.setObjectName("InspBody")
        self.summary.setWordWrap(True)
        self.summary.setTextFormat(Qt.TextFormat.RichText)
        self.summary.setOpenExternalLinks(False)
        self.summary.linkActivated.connect(self._link)
        lay.addWidget(self.summary)
        lay.addStretch(1)
        self.hint = QLabel("Tip: Ctrl+K finds any channel, act or command.")
        self.hint.setObjectName("Dim")
        self.hint.setWordWrap(True)
        lay.addWidget(self.hint)
        self.show_channel(None, -1)

    # ---- what to show ----
    def show_channel(self, kind, row: int) -> None:
        self.kind, self.row = kind, row
        self.refresh()

    def refresh(self) -> None:
        st = self.win.doc.state
        rows = st.rows(self.kind) if self.kind else []
        if not self.kind or not 0 <= self.row < len(rows):
            self._summary(st)
            return
        r = rows[self.row]
        self.edit.show()
        self.actions.show()
        self.rename.hide()
        self.summary.hide()
        tag = "IN" if self.kind == "in" else "OUT"
        self.head.setText(f"{tag} {self.row + 1:02d}  ·  {r['name'] or 'empty channel'}")
        grp = r.get("group") or ""
        self.sub.setText(" · ".join(x for x in (grp, r.get("player", ""), st.show_name) if x))
        for k, e in self.f.items():
            if not e.hasFocus():
                e.setText(str(r.get(k, "") or ""))
        self.f["group"].setEnabled(self.kind == "in")
        self.box.blockSignals(True)
        self.box.clear()
        self.box.addItem("Not patched", NO_BOX)
        for b in st.box_ids:
            self.box.addItem(f"Box {b} · {st.boxes[b]['name']}", b)
        self.box.addItem("MON desk (local input)", "MON")
        self.box.addItem("FOH desk (local input)", "FOH")
        cur = r.get("direct") or r["box"]
        self.box.setCurrentIndex(max(0, self.box.findData(cur)))
        self.box.blockSignals(False)
        self.sock.blockSignals(True)
        self.sock.setRange(0, st.n_sockets)
        self.sock.setValue(0 if r.get("direct") else r["socket"])
        self.sock.setEnabled(not r.get("direct") and r["box"] != NO_BOX)
        self.sock.blockSignals(False)
        p = st.row_pos(self.kind, self.row) if r["name"] else None
        info = []
        if p:
            near = st.box_order(p)[0]
            info.append(f"Nearest box: {near}")
            if r["box"] not in (NO_BOX, near) and not r.get("direct"):
                info.append("patched to a box farther away")
        if r["box"] != NO_BOX and r["socket"]:
            info.append(f"{st.mode(r['box'], r['socket'])} socket")
        self.where.setText(" · ".join(info))
        lcv = r.get("lc", "")
        for s_, b in self.lc.items():
            if s_:
                b.setChecked(lcv == s_)
        locked = self.win.doc.locked
        for w_ in list(self.f.values()) + [self.box, self.sock] + list(self.lc.values()):
            w_.setEnabled(not locked and (w_ is not self.f["group"] or self.kind == "in")
                          and (w_ is not self.sock or (not r.get("direct") and r["box"] != NO_BOX)))

    def _summary(self, st: "State") -> None:
        doc = self.win.doc
        self.edit.hide()
        self.actions.hide()
        self.rename.show()
        self.summary.show()
        a = doc.act
        self.head.setText(a.name)
        self.sub.setText(f"{doc.day_label(a.day)} · {a.stage} · {a.start}")
        ni = sum(1 for r in st.inputs if r["name"])
        no = sum(1 for r in st.outputs if r["name"])
        pi = sum(1 for r in st.inputs if r["name"] and (r.get("direct") or (r["box"] != NO_BOX and r["socket"])))
        po = sum(1 for r in st.outputs if r["name"] and (r.get("direct") or (r["box"] != NO_BOX and r["socket"])))
        lc_ok = sum(1 for r in st.inputs + st.outputs if r["name"] and r.get("lc") == "ok")
        lc_bad = sum(1 for r in st.inputs + st.outputs if r["name"] and r.get("lc") == "bad")

        def bar(n, total, color):
            pct = 0 if not total else int(100 * n / total)
            return (f"<table width='100%' cellspacing='0' cellpadding='0' style='margin:2px 0 8px 0'><tr>"
                    f"<td width='{max(pct, 1)}%' style='background:{color};height:6px'></td>"
                    f"<td style='background:{T['surface2']};height:6px'></td></tr></table>")
        out = [f"<p style='margin:0'><b>Inputs</b> &nbsp; {pi} / {ni} patched</p>", bar(pi, ni, T["accent"]),
               f"<p style='margin:0'><b>Outputs</b> &nbsp; {po} / {no} patched</p>", bar(po, no, T["accent2"])]
        if lc_ok or lc_bad:
            out.append(f"<p><b>Line check</b> &nbsp; <span style='color:{T['green']}'>{lc_ok} ✓</span>"
                       + (f" &nbsp; <span style='color:{T['red']}'>{lc_bad} ✗</span>" if lc_bad else "") + "</p>")
        iss = doc.issues
        if iss:
            out.append(f"<p><b>Problems</b> &nbsp; <a href='issues' style='color:{T['yellow']}'>{len(iss)} — show</a></p><ul style='margin-left:-20px'>")
            for lvl, _kind, _i, text in iss[:4]:
                out.append(f"<li style='color:{T['red'] if lvl == 'error' else T['dim']}'>{html.escape(str(text))[:90]}</li>")
            out.append("</ul>")
        else:
            out.append(f"<p style='color:{T['green']}'>✓ No problems in this patch</p>")
        # next act on the same stage: how many cables to move
        same = [x for x in doc.sorted_acts() if x.day == a.day and x.stage == a.stage]
        if a in same and same.index(a) + 1 < len(same):
            nxt = same[same.index(a) + 1]
            try:
                co = analyse_changeover(a.state, nxt.state, doc.similarity(), 0.75, doc.ev["co_base"], doc.ev["co_per"])
                out.append(f"<p><b>Next</b> &nbsp; {html.escape(nxt.name)} at {nxt.start}<br>"
                           f"<span style='color:{T['dim']}'>{co['needed']} cable(s) to move · "
                           f"<a href='change' style='color:{T['accent']}'>changeover</a></span></p>")
            except Exception:
                pass
        rf = sum(1 for r in st.inputs if r["name"] and r.get("direct"))
        if rf:
            out.append(f"<p style='color:{T['dim']}'>{rf} input(s) go straight into a desk</p>")
        out.append(f"<p style='color:{T['dim']}'>Select a channel in Inputs or Outputs to edit it here.</p>")
        self.summary.setText("".join(out))

    def _link(self, href: str) -> None:
        if href == "issues":
            self.win.show_issues()
        elif href == "change":
            self.win.show_page(PAGE_CHANGE)

    # ---- edits (all undoable) ----
    def _ok(self) -> bool:
        st = self.win.doc.state
        return bool(self.kind) and 0 <= self.row < len(st.rows(self.kind)) and self.win._unlocked()

    def _commit(self, key: str) -> None:
        if not self._ok():
            return
        val = self.f[key].text().strip()
        r = self.win.doc.state.rows(self.kind)[self.row]
        if str(r.get(key, "") or "") == val:
            return
        kind, row = self.kind, self.row

        def mut(s_: State) -> None:
            if key in ("name", "gear", "location", "note"):
                s_.set_field(kind, row, key, val)
            else:
                rr = s_.rows(kind)[row]
                if val:
                    rr[key] = val[:40]
                else:
                    rr.pop(key, None)
        self.win.doc.edit(f"edit {key}", mut, merge=f"insp-{kind}-{row}-{key}")

    def _commit_patch(self) -> None:
        if not self._ok():
            return
        kind, row = self.kind, self.row
        b = self.box.currentData()
        s = self.sock.value()
        st = self.win.doc.state

        def mut(s_: State) -> None:
            if b in ("MON", "FOH"):
                s_.patch_direct(kind, row, b)
            elif b == NO_BOX:
                s_.unpatch(kind, row)
            else:
                sock = s
                if not sock or not s_.socket_free(kind, b, sock, me=(kind, row)):
                    sock = next((x for x in range(1, s_.n_sockets + 1) if s_.socket_free(kind, b, x, me=(kind, row))), 0)
                if sock:
                    s_.patch(kind, row, b, sock)
        before = (st.rows(kind)[row]["box"], st.rows(kind)[row]["socket"], st.rows(kind)[row].get("direct"))
        self.win.doc.edit("patch", mut)
        r = self.win.doc.state.rows(kind)[row]
        if b not in ("MON", "FOH", NO_BOX) and (r["box"], r["socket"], r.get("direct")) == before:
            self.win.toast(f"Box {b} has no free {'IN' if kind == 'in' else 'OUT'} socket")
        self.refresh()

    def _unpatch(self) -> None:
        if self._ok():
            k, i = self.kind, self.row
            self.win.doc.edit("unpatch", lambda s_: s_.unpatch(k, i))

    def _autopatch(self) -> None:
        if self._ok():
            k, i = self.kind, self.row
            res = {}

            def mut(s_: State) -> None:
                s_.unpatch(k, i)
                res["r"] = s_.auto_patch(k, [i], switch_sockets=True, desk=True)
            self.win.doc.edit("patch by position", mut)
            if res.get("r", (0, 1))[1]:
                self.win.toast("No free socket for this channel")

    def _linecheck(self, state: str) -> None:
        if not self._ok():
            return
        k, i = self.kind, self.row

        def mut(s_: State) -> None:
            if state:
                s_.rows(k)[i]["lc"] = state
            else:
                s_.rows(k)[i].pop("lc", None)
        self.win.doc.edit("line check", mut, merge="linecheck")


class CommandPalette(QDialog):
    """Ctrl+K: type to find any command, page, act or channel, Enter to go."""

    def __init__(self, win: "MainWindow") -> None:
        super().__init__(win, Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint)
        self.win = win
        self.setObjectName("Palette")
        self.resize(620, 440)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 10, 10, 10)
        self.q = QLineEdit()
        self.q.setObjectName("PaletteInput")
        self.q.setPlaceholderText("Search commands, pages, acts and channels…")
        self.list = QListWidget()
        self.list.setObjectName("PaletteList")
        lay.addWidget(self.q)
        lay.addWidget(self.list, 1)
        self.items = self._collect()
        self.q.textChanged.connect(self._filter)
        self.q.returnPressed.connect(self._run)
        self.list.itemActivated.connect(lambda _it: self._run())
        self.q.installEventFilter(self)
        self._filter("")
        g = win.geometry()
        self.move(g.x() + (g.width() - self.width()) // 2, g.y() + 90)

    def _collect(self) -> list:
        w = self.win
        items = []
        for n, title in TAB_NAMES.items():
            items.append(("Go to", title, "", lambda n=n: w.show_page(n)))
        for a in w.doc.sorted_acts():
            items.append(("Act", f"{a.name} — {w.doc.day_label(a.day)} · {a.stage} {a.start}", "",
                          lambda aid=a.id: w.doc.select_act(aid)))
        seen = set()
        for menu in w.menuBar().findChildren(QMenu):
            for act in menu.actions():
                t = act.text().replace("&", "").strip()
                if not t or act.isSeparator() or act.menu() or t in seen or not act.isEnabled():
                    continue
                seen.add(t)
                items.append(("Command", t, act.shortcut().toString(), lambda a=act: a.trigger()))
        st = w.doc.state
        for kind in ("in", "out"):
            for i, r in enumerate(st.rows(kind)):
                if r["name"]:
                    patch = _patch(r)
                    items.append(("Channel", f"{'IN' if kind == 'in' else 'OUT'} {i + 1:02d}  {r['name']}",
                                  patch, lambda k=kind, i=i: (w.goto(k, i), w.inspector.show_channel(k, i))))
        return items

    def _filter(self, text: str) -> None:
        toks = text.lower().split()
        self.list.clear()
        scored = []
        for n, (cat, title, extra, fn) in enumerate(self.items):
            hay = f"{cat} {title} {extra}".lower()
            if all(t in hay for t in toks):
                score = (0 if toks and title.lower().startswith(toks[0]) else 1,
                         {"Go to": 0, "Command": 1, "Act": 2, "Channel": 3}[cat], n)
                scored.append((score, n))
        for _s, n in sorted(scored)[:200]:
            cat, title, extra, _fn = self.items[n]
            it = QListWidgetItem(f"{title}" + (f"     {extra}" if extra else ""))
            it.setData(Qt.ItemDataRole.UserRole, n)
            it.setToolTip(cat)
            it.setData(Qt.ItemDataRole.UserRole + 1, cat)
            self.list.addItem(it)
        if self.list.count():
            self.list.setCurrentRow(0)

    def _run(self) -> None:
        it = self.list.currentItem()
        if not it:
            return
        fn = self.items[it.data(Qt.ItemDataRole.UserRole)][3]
        self.close()
        QTimer.singleShot(0, fn)

    def eventFilter(self, obj, e) -> bool:
        if obj is self.q and e.type() == QEvent.Type.KeyPress:
            k = e.key()
            if k in (Qt.Key.Key_Down, Qt.Key.Key_Up):
                r = self.list.currentRow() + (1 if k == Qt.Key.Key_Down else -1)
                self.list.setCurrentRow(max(0, min(self.list.count() - 1, r)))
                return True
            if k == Qt.Key.Key_Escape:
                self.close()
                return True
        return super().eventFilter(obj, e)


class NotifyButton(QToolButton):
    """Bell in the top bar. The badge shows how many problems the patch has (red = errors,
    yellow = warnings); a small dot means there are messages you haven't seen."""

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("IconBtn")
        self.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(38, 32)
        self.count, self.level, self.unread = 0, "", 0

    def set_state(self, count: int, level: str, unread: int) -> None:
        self.count, self.level, self.unread = count, level, unread
        self.setText("No problems" if not count else f"{count} problem{'s' if count != 1 else ''}")
        tip = "No problems" if not count else f"{count} problem{'s' if count != 1 else ''} in this patch"
        if unread:
            tip += f" · {unread} new message{'s' if unread != 1 else ''}"
        self.setToolTip(tip + "  (click to open)")
        self.update()

    def paintEvent(self, e) -> None:
        super().paintEvent(e)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect())
        # bell
        c = QColor(T["text"] if (self.count or self.unread) else T["dim"])
        p.setPen(QPen(c, 1.6))
        p.setBrush(Qt.BrushStyle.NoBrush)
        cx, cy = r.center().x(), r.center().y() + 1
        path = QPainterPath()
        path.moveTo(cx - 6, cy + 4)
        path.cubicTo(cx - 6, cy - 8, cx + 6, cy - 8, cx + 6, cy + 4)
        path.lineTo(cx - 6, cy + 4)
        p.drawPath(path)
        p.drawLine(QPointF(cx - 8, cy + 4), QPointF(cx + 8, cy + 4))
        p.drawEllipse(QPointF(cx, cy + 7), 1.8, 1.8)
        if self.count:
            col = QColor(T["red"] if self.level == "error" else T["yellow"])
            txt = str(self.count) if self.count < 100 else "99+"
            f = p.font()
            f.setPointSizeF(7.5)
            f.setBold(True)
            p.setFont(f)
            w = max(16, p.fontMetrics().horizontalAdvance(txt) + 8)
            badge = QRectF(r.right() - w - 1, 1, w, 15)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(col)
            p.drawRoundedRect(badge, 7.5, 7.5)
            p.setPen(QColor(T["ink"]))
            p.drawText(badge, int(Qt.AlignmentFlag.AlignCenter), txt)
        elif self.unread:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(T["accent"]))
            p.drawEllipse(QPointF(r.right() - 8, 8), 4, 4)
        p.end()


class NotifyPanel(QFrame):
    """Drop-down under the bell: the patch's problems (click to jump) and recent messages."""

    def __init__(self, win: "MainWindow") -> None:
        super().__init__(win, Qt.WindowType.Popup)
        self.win = win
        self.setObjectName("NotifyPanel")
        self.setFixedWidth(400)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(6)
        head = QHBoxLayout()
        t = QLabel("Notifications")
        t.setObjectName("InspHead")
        head.addWidget(t)
        head.addStretch(1)
        clear = QPushButton("Clear messages")
        clear.setObjectName("Flat")
        clear.clicked.connect(self._clear)
        head.addWidget(clear)
        lay.addLayout(head)
        issues = win.doc.issues
        cap = QLabel(f"PROBLEMS IN {win.doc.act.name.upper()}")
        cap.setObjectName("Caption")
        lay.addWidget(cap)
        if not issues:
            ok = QLabel("✓  No problems — the patch is consistent")
            ok.setStyleSheet(f"color:{T['green']};")
            lay.addWidget(ok)
        for lvl, kind, i, text in issues[:8]:
            b = QPushButton(("✖  " if lvl == "error" else "⚠  ") + text)
            b.setObjectName("NotifyItem")
            b.setStyleSheet(f"QPushButton#NotifyItem{{color:{T['red'] if lvl == 'error' else T['yellow']};}}")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setToolTip("Go to this channel")
            b.clicked.connect(lambda _c=False, k=kind, n=i: (self.close(), win.goto(k, n)))
            lay.addWidget(b)
        if len(issues) > 8:
            more = QPushButton(f"Show all {len(issues)} problems…")
            more.setObjectName("Flat")
            more.clicked.connect(lambda: (self.close(), win.show_issues()))
            lay.addWidget(more)
        cap2 = QLabel("RECENT")
        cap2.setObjectName("Caption")
        lay.addSpacing(6)
        lay.addWidget(cap2)
        notes = list(reversed(win._notes[-12:]))
        if not notes:
            n = QLabel("No messages yet")
            n.setObjectName("Dim")
            lay.addWidget(n)
        for k, (when, text) in enumerate(notes):
            row = QLabel(f"<span style='color:{T['dim']}'>{when}</span> &nbsp; {html.escape(text)}")
            row.setWordWrap(True)
            row.setTextFormat(Qt.TextFormat.RichText)
            row.setObjectName("NotifyNew" if k < win._unread else "")
            lay.addWidget(row)
        win._unread = 0
        win._update_notify()

    def _clear(self) -> None:
        self.win._notes.clear()
        self.win._unread = 0
        self.win._update_notify()
        self.close()


class AboutDialog(QDialog):
    """Help › What's new: the version and the changelog."""

    def __init__(self, win: "MainWindow") -> None:
        super().__init__(win)
        self.setWindowTitle(f"About {APP_NAME}")
        self.resize(560, 600)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 18, 22, 14)
        head = QLabel(f"{APP_NAME}")
        head.setObjectName("PageTitle")
        ver = QLabel(f"Version <b>{APP_VERSION}</b> &nbsp;·&nbsp; show file format {FILE_VERSION}"
                     + (f" &nbsp;·&nbsp; rider import {RI.__version__}" if RI is not None and hasattr(RI, "__version__") else ""))
        ver.setObjectName("Dim")
        lay.addWidget(head)
        lay.addWidget(ver)
        body = QTextBrowser()
        body.setOpenExternalLinks(False)
        parts = []
        for v, title, items in CHANGELOG:
            cur = " <span style='color:%s'>(this version)</span>" % T["green"] if v == APP_VERSION else ""
            parts.append(f"<h3 style='margin-bottom:2px'>{v} — {html.escape(title)}{cur}</h3><ul style='margin-top:2px'>"
                         + "".join(f"<li>{html.escape(i)}</li>" for i in items) + "</ul>")
        body.setHtml("".join(parts))
        lay.addWidget(body, 1)
        b = QPushButton("Close")
        b.setObjectName("Primary")
        b.clicked.connect(self.accept)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(b)
        lay.addLayout(row)


class MainWindow(QMainWindow):
    MAX_RECENT = 8

    def __init__(self) -> None:
        super().__init__()
        self.settings = QSettings(ORG_NAME, APP_NAME)
        self.doc = Doc()
        self.live = LiveServer(self.doc, self)
        self.share_dlg = None
        self._notes, self._unread = [], 0          # messages shown under the bell
        self.setAcceptDrops(True)
        self.resize(1440, 900)
        self.setMinimumSize(1000, 640)

        # pages
        self.schedule_page = SchedulePage(self)
        self.overview_page = OverviewPage(self)
        self.in_page = TablePage(self, "in")
        self.out_page = TablePage(self, "out")
        self.boxes_page = BoxesPage(self)
        self.plot_page = StagePlotPage(self)
        self.change_page = ChangeoverPage(self)
        self.event_page = EventPage(self)
        self.labels_page = LabelsPage(self)
        self.pages = [self.schedule_page, self.overview_page, self.in_page, self.out_page,
                      self.boxes_page, self.plot_page, self.change_page, self.event_page, self.labels_page]
        self.stack = QStackedWidget()
        for p in self.pages:
            self.stack.addWidget(p)

        # ── workspace rail (left) ──────────────────────────────────────────
        self.side = side = QFrame()
        side.setObjectName("Rail")
        rl = QVBoxLayout(side)
        rl.setContentsMargins(8, 12, 8, 12)
        rl.setSpacing(6)
        mark = QLabel("SB")
        mark.setObjectName("RailMark")
        mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
        mark.setToolTip(f"{APP_NAME} {APP_VERSION}")
        rl.addWidget(mark)
        rl.addSpacing(10)
        self.ws_group = QButtonGroup(self)
        self.ws_group.setExclusive(True)
        self.ws_buttons = []
        for k, (title, glyph, pages) in enumerate(WORKSPACES):
            b = QToolButton()
            b.setObjectName("RailBtn")
            b.setCheckable(True)
            b.setText(title)
            b.setIcon(glyph_icon(glyph))
            b.setIconSize(QSize(22, 22))
            b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setToolTip(" · ".join(TAB_NAMES[p] for p in pages))
            b.clicked.connect(lambda _c=False, k=k: self.show_workspace(k))
            self.ws_group.addButton(b, k)
            self.ws_buttons.append(b)
            rl.addWidget(b)
        rl.addStretch(1)
        for glyph, text, fn, tip in (("⚙", "Setup", lambda: self.show_setup(), "Channels & stage boxes (Ctrl+,)"),
                                     ("◐", "Look", lambda: self.show_appearance(), "Themes & text size (Ctrl+T)"),
                                     ("?", "Keys", lambda: self.show_help(), "Keyboard shortcuts (F1)")):
            b = QToolButton()
            b.setObjectName("RailBtnSmall")
            b.setText(text)
            b.setIcon(glyph_icon(glyph, 18))
            b.setIconSize(QSize(18, 18))
            b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setToolTip(tip)
            b.clicked.connect(fn)
            rl.addWidget(b)
        self.setup_btn = None
        self.mini = QFrame()                  # kept for older code paths; the rail is always visible
        self.mini.setVisible(False)
        self.collapse_btn = None
        self._sections = []

        # ── top bar ────────────────────────────────────────────────────────
        top = QFrame()
        top.setObjectName("TopBar")
        tl = QHBoxLayout(top)
        tl.setContentsMargins(14, 8, 12, 8)
        tl.setSpacing(8)
        self.nav_back = QToolButton()
        self.nav_fwd = QToolButton()
        for b, txt, tip, fn in ((self.nav_back, "‹", "Back (Alt+←)", lambda: self.go_back()),
                                (self.nav_fwd, "›", "Forward (Alt+→)", lambda: self.go_forward())):
            b.setObjectName("NavArrow")
            b.setText(txt)
            b.setToolTip(tip)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(fn)
            tl.addWidget(b)
        tl.addSpacing(4)
        self.act_prev = QToolButton()
        self.act_prev.setObjectName("ActStep")
        self.act_prev.setText("◀")
        self.act_prev.setToolTip("Previous act in running order (Ctrl+PgUp)")
        self.act_prev.clicked.connect(lambda: self.step_act(-1))
        tl.addWidget(self.act_prev)
        self.act_combo = QComboBox()
        self.act_combo.setObjectName("ActSwitch")
        self.act_combo.setMinimumWidth(240)
        self.act_combo.setMaximumWidth(380)
        self.act_combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
        self.act_combo.setToolTip("The act you are working on (Ctrl+K to search acts)")
        self.act_combo.activated.connect(self._pick_act)
        tl.addWidget(self.act_combo)
        self.act_next = QToolButton()
        self.act_next.setObjectName("ActStep")
        self.act_next.setText("▶")
        self.act_next.setToolTip("Next act in running order (Ctrl+PgDn)")
        self.act_next.clicked.connect(lambda: self.step_act(1))
        tl.addWidget(self.act_next)
        self.show_edit = QLineEdit()
        self.show_edit.setObjectName("ActName")
        self.show_edit.setPlaceholderText("Act name")
        self.show_edit.setToolTip("Rename this act")
        self.show_edit.editingFinished.connect(self._rename_show)
        tabbar = QFrame()
        tabbar.setObjectName("TabBar")
        tbl = QHBoxLayout(tabbar)
        tbl.setContentsMargins(14, 0, 14, 0)
        tbl.setSpacing(2)
        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        self.nav_buttons = []
        for n in range(len(PAGE_NAMES)):
            b = QPushButton(TAB_NAMES[n])
            b.setObjectName("Tab")
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setToolTip(f"{PAGE_NAMES[n]}  (Ctrl+{n + 1})")
            self.nav_group.addButton(b, n)
            self.nav_buttons.append((n, b))
            tbl.addWidget(b)
        self.nav_group.idClicked.connect(self.show_page)
        tbl.addStretch(1)
        self.crumb = QLabel("")
        self.crumb.setObjectName("Dim")
        tbl.addWidget(self.crumb)
        tl.addStretch(1)
        search = QPushButton("⌕  Search…   Ctrl+K")
        search.setObjectName("SearchBox")
        search.setToolTip("Search channels, acts, pages and commands (Ctrl+K)")
        search.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        search.setCursor(Qt.CursorShape.IBeamCursor)
        search.clicked.connect(self.show_palette)
        tl.addWidget(search)
        self.issues_btn = NotifyButton()
        self.issues_btn.clicked.connect(self.show_notifications)
        self.live_btn = QPushButton("")
        self.live_btn.setObjectName("Pill")
        self.live_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.live_btn.clicked.connect(self.show_share)
        self.lock_btn = QPushButton("")
        self.lock_btn.setObjectName("Pill")
        self.lock_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.lock_btn.clicked.connect(self.toggle_lock)
        for w_ in (self.live_btn, self.lock_btn, self.issues_btn):
            tl.addWidget(w_)
        self.insp_btn = QToolButton()
        self.insp_btn.setObjectName("IconBtn")
        self.insp_btn.setText("◨")
        self.insp_btn.setCheckable(True)
        self.insp_btn.setToolTip("Show / hide the Inspector (Ctrl+\\)")
        self.insp_btn.clicked.connect(self.toggle_sidebar)
        tl.addWidget(self.insp_btn)

        # ── body: pages + inspector ────────────────────────────────────────
        self.inspector = Inspector(self)
        body = QSplitter(Qt.Orientation.Horizontal)
        body.setObjectName("Body")
        body.setChildrenCollapsible(False)
        body.addWidget(self.stack)
        body.addWidget(self.inspector)
        body.setStretchFactor(0, 1)
        body.setStretchFactor(1, 0)
        body.setSizes([1100, 310])
        self.body = body
        for pg in self.pages:                  # the top bar names the page; drop the big per-page titles
            for lbl in pg.findChildren(QLabel):
                if lbl.objectName() == "PageTitle":
                    lbl.hide()
                    break
        for tp in (self.in_page, self.out_page):
            tp.view.selectionModel().currentRowChanged.connect(
                lambda cur, _prev, k=tp.kind: self.inspector.show_channel(k, cur.row()))

        # ── status strip (bottom) ──────────────────────────────────────────
        self.stats = QLabel("")
        self.stats.setObjectName("Status")
        self.statusBar().addPermanentWidget(self.stats)
        self.ver_btn = QPushButton(f"v{APP_VERSION}")
        self.ver_btn.setObjectName("VerBtn")
        self.ver_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.ver_btn.setToolTip("What's new in this version")
        self.ver_btn.clicked.connect(self.show_about)
        self.statusBar().addPermanentWidget(self.ver_btn)
        self.statusBar().setSizeGripEnabled(False)

        right = QWidget()
        rv = QVBoxLayout(right)
        rv.setContentsMargins(0, 0, 0, 0)
        rv.setSpacing(0)
        rv.addWidget(top)
        rv.addWidget(tabbar)
        rv.addWidget(body, 1)
        central = QWidget()
        cl = QHBoxLayout(central)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(0)
        cl.addWidget(side)
        cl.addWidget(right, 1)
        self.setCentralWidget(central)

        self._build_actions()
        self._build_menus()

        self._refresh_timer = QTimer(self)
        self._refresh_timer.setSingleShot(True)
        self._refresh_timer.setInterval(0)
        self._refresh_timer.timeout.connect(self._refresh)
        self.doc.changed.connect(self._refresh_timer.start)
        self.doc.dirtyChanged.connect(self._update_title)
        self.live.clientsChanged.connect(self._update_live_btn)
        self.live.runningChanged.connect(lambda _r: self._update_live_btn())
        self.live.activity.connect(self.toast)
        self.doc.blocked.connect(lambda: self.toast("The patch is locked. Press Ctrl+Shift+L to unlock it."))
        self.doc.lockChanged.connect(self._on_lock_changed)
        self.doc.stack.indexChanged.connect(self._sync_undo)
        self._dialogs: dict = {}

        self._autosave = QTimer(self)
        self._autosave.setInterval(30_000)
        self._autosave.timeout.connect(self._write_autosave)
        self._autosave.start()

        geo = self.settings.value("geometry")
        if geo:
            self.restoreGeometry(geo)
        self._hist, self._hpos, self._last_page = [], -1, None
        self.show_page(PAGE_OVERVIEW)
        last_seen = str(self.settings.value("last_version", ""))
        if last_seen != APP_VERSION:
            self.settings.setValue("last_version", APP_VERSION)
            if last_seen:
                QTimer.singleShot(1500, lambda: self.toast(f"Updated to {APP_VERSION} — Help › What's new"))
        self._refresh()
        self._update_live_btn()
        self._on_lock_changed()
        shown = str(self.settings.value("inspector", "1")) == "1"
        self.inspector.setVisible(shown)
        self.insp_btn.setChecked(shown)
        self._update_recent_menu()
        QTimer.singleShot(0, self._maybe_recover)

    # ---- actions & menus ----
    def _act(self, text: str, slot, shortcut=None, checkable: bool = False) -> QAction:
        a = QAction(text, self)
        if shortcut:
            a.setShortcut(QKeySequence(shortcut))
        a.setCheckable(checkable)
        a.triggered.connect(lambda _c=False: slot())
        return a

    def _build_actions(self) -> None:
        tp = lambda fn: (lambda: (self.cur_table() and fn(self.cur_table())))        # noqa: E731
        self.act_new = self._act("New", self.file_new, "Ctrl+N")
        self.act_open = self._act("Open…", self.file_open, "Ctrl+O")
        self.act_save = self._act("Save", self.file_save, "Ctrl+S")
        self.act_saveas = self._act("Save As…", self.file_save_as, "Ctrl+Shift+S")
        self.act_pdf = self._act("Export PDF…", self.export_pdf, "Ctrl+E")
        self.act_print = self._act("Print…", self.print_doc, "Ctrl+P")
        self.act_txt = self._act("Export TXT…", self.export_txt)
        self.act_csv = self._act("Export CSV…", self.export_csv)
        self.act_share = self._act("Share live session…", self.show_share, "Ctrl+L")
        self.act_setup = self._act("Show setup…  (channels & stage boxes)", self.show_setup, "Ctrl+,")
        self.act_quit = self._act("Quit", self.close, "Ctrl+Q")

        self.act_undo = self._act("Undo", self.do_undo, "Ctrl+Z")
        self.act_redo = self._act("Redo", self.do_redo)
        self.act_redo.setShortcuts([QKeySequence("Ctrl+Shift+Z"), QKeySequence("Ctrl+Y")])
        self.act_history = self._act("Undo history…", self.show_history, "F6")
        self.act_newtpl = None
        self.act_savetpl = self._act("Save as template…", self.save_template)
        self.act_snap = self._act("Snapshots (this act)…", self.show_snapshots, "F7")
        self.act_revisions = self._act("Festival revisions…", self.show_revisions)
        self.act_compare = self._act("Compare two acts…", self.show_compare, "Ctrl+Shift+C")
        self.act_autosched = self._act("Auto-schedule (fit changeovers)…", self.auto_schedule)
        self.act_pins = self._act("Apply pinned channels to all acts", self.apply_pins_action)
        self.act_import = self._act("Import CSV…", self.import_csv)
        self.act_rider = self._act("Import artist rider (PDF)…", self.import_rider, "Ctrl+Shift+I")
        self.act_equip = self._act("Equipment list…", lambda: EquipmentDialog(self).exec(), "Ctrl+Shift+E")
        self.act_linecheck = self._act("Line check…", self.show_linecheck, "F5")
        self.act_docplot = self._act("Include stage plots in PDF / print", self._toggle_docplot)
        self.act_docplot.setCheckable(True)
        self.act_docplot.setChecked(self.settings.value("doc_plot", "true") == "true")
        self.act_goto = self._act("Go to channel…", self.go_to_channel, "Ctrl+G")
        self.act_quickpatch = self._act("Quick patch from socket…", tp(TablePage.quick_patch), "Ctrl+B")
        self.act_lock = self._act("Lock patch", self.toggle_lock, "Ctrl+Shift+L", checkable=True)
        self.act_activity = self._act("Activity log…", self.show_activity, "F9")
        self.act_full = self._act("Full screen", self.toggle_fullscreen, "F11", checkable=True)
        self.act_sidebar = self._act("Show / hide Inspector", self.toggle_sidebar, "Ctrl+\\")
        self.act_palette = self._act("Search / run a command…", self.show_palette, "Ctrl+K")
        self.addAction(self.act_palette)
        self.addAction(self.act_sidebar)

        self.act_copy = self._act("Copy cells", tp(TablePage.copy), "Ctrl+C")
        self.act_paste = self._act("Paste", tp(TablePage.paste), "Ctrl+V")
        self.act_clear = self._act("Clear cells", tp(TablePage.clear_cells), "Del")
        self.act_fill = self._act("Fill down", tp(TablePage.fill_down), "Ctrl+D")
        self.act_autopatch = self._act("Auto-patch selected…", tp(TablePage.auto_patch), "Ctrl+Shift+P")
        self.act_unpatch = self._act("Unpatch selected", tp(TablePage.unpatch), "Ctrl+Shift+U")
        self.act_autoname = self._act("Auto-name empty channels…", tp(TablePage.auto_name), "Ctrl+Shift+N")
        self.act_insert = self._act("Insert channel above", tp(TablePage.insert_row), "Ctrl+I")
        self.act_delete = self._act("Delete channel (shift up)", tp(TablePage.delete_rows), "Ctrl+Shift+Backspace")
        self.act_up = self._act("Move channel up", lambda: self.cur_table() and self.cur_table().move(-1), "Alt+Up")
        self.act_down = self._act("Move channel down", lambda: self.cur_table() and self.cur_table().move(1), "Alt+Down")
        self.act_find = self._act("Filter channels", tp(TablePage.focus_search), "Ctrl+F")
        self.table_actions = [self.act_copy, self.act_paste, self.act_clear, self.act_fill, self.act_autopatch,
                              self.act_unpatch, self.act_autoname, self.act_insert, self.act_delete,
                              self.act_up, self.act_down, self.act_find, self.act_quickpatch]

        visual = [p for _t, _g, pages in WORKSPACES for p in pages]          # the order the tabs appear in
        self.act_pages = [self._act(TAB_NAMES[p], lambda p=p: self.show_page(p), f"Ctrl+{k + 1}")
                          for k, p in enumerate(visual)]
        self.act_ws = [self._act(f"{t} area", lambda k=k: self.show_workspace(k), f"Alt+{k + 1}")
                       for k, (t, _g, _p) in enumerate(WORKSPACES)]
        self.act_back = self._act("Back", lambda: self.go_back(), "Alt+Left")
        self.act_fwd = self._act("Forward", lambda: self.go_forward(), "Alt+Right")
        self.act_lastpage = self._act("Last page", lambda: self.last_page(), "Ctrl+Tab")
        self.act_prevact = self._act("Previous act", lambda: self.step_act(-1), "Ctrl+[")
        self.act_nextact = self._act("Next act", lambda: self.step_act(1), "Ctrl+]")
        self.act_prevact.setShortcuts([QKeySequence("Ctrl+["), QKeySequence("Ctrl+PgUp")])     # PgUp/PgDn: no AltGr needed
        self.act_nextact.setShortcuts([QKeySequence("Ctrl+]"), QKeySequence("Ctrl+PgDown")])
        self.act_about = self._act("What's new / About…", self.show_about)
        for a in self.act_ws + [self.act_back, self.act_fwd, self.act_lastpage, self.act_prevact, self.act_nextact]:
            self.addAction(a)
        self.act_theme = self._act("Appearance…  (themes & text size)", self.show_appearance, "Ctrl+T")
        self.act_swap_theme = self._act("Switch light / dark theme", self.swap_theme, "Ctrl+Shift+T")
        self.act_check = self._act("Check patch for problems…", self.show_issues, "F8")
        self.act_help = self._act("Keyboard shortcuts", self.show_help, "F1")

    def _build_menus(self) -> None:
        mb = self.menuBar()
        f = mb.addMenu("&File")
        f.addAction(self.act_new)
        self.tpl_menu = f.addMenu("New from template")
        self.tpl_menu.aboutToShow.connect(self._populate_templates)
        f.addAction(self.act_open)
        self.recent_menu = f.addMenu("Open Recent")
        f.addSeparator()
        for a in (self.act_save, self.act_saveas, self.act_savetpl, self.act_snap, self.act_revisions):
            f.addAction(a)
        f.addSeparator()
        f.addAction(self.act_rider)
        f.addAction(self.act_import)
        f.addAction(self.act_setup)
        f.addAction(self.act_share)
        f.addSeparator()
        for a in (self.act_pdf, self.act_print, self.act_txt, self.act_csv):
            f.addAction(a)
        f.addSeparator()
        f.addAction(self.act_quit)
        e = mb.addMenu("&Edit")
        for a in (self.act_undo, self.act_redo, self.act_history):
            e.addAction(a)
        e.addSeparator()
        for a in (self.act_copy, self.act_paste, self.act_clear, self.act_fill, self.act_find):
            e.addAction(a)
        e.addSeparator()
        for a in (self.act_autopatch, self.act_quickpatch, self.act_unpatch, self.act_autoname):
            e.addAction(a)
        self.preset_menu = e.addMenu("Insert channel preset")
        self.preset_menu.aboutToShow.connect(self._populate_presets)
        e.addAction(self.act_goto)
        e.addSeparator()
        for a in (self.act_insert, self.act_delete, self.act_up, self.act_down):
            e.addAction(a)
        v = mb.addMenu("&View")
        for a in self.act_pages:
            v.addAction(a)
        v.addSeparator()
        for a in self.act_ws + [self.act_back, self.act_fwd, self.act_lastpage, self.act_prevact, self.act_nextact]:
            v.addAction(a)
        v.addSeparator()
        for a in (self.act_lock, self.act_activity, self.act_compare, self.act_autosched, self.act_pins,
                  self.act_check, self.act_full):
            v.addAction(a)
        v.addSeparator()
        for a in (self.act_theme, self.act_swap_theme):
            v.addAction(a)
        t = mb.addMenu("&Tools")
        for a in (self.act_rider, self.act_equip, self.act_linecheck):
            t.addAction(a)
        t.addSeparator()
        for a in (self.act_check, self.act_compare, self.act_autosched):
            t.addAction(a)
        t.addSeparator()
        t.addAction(self.act_docplot)
        h = mb.addMenu("&Help")
        h.addAction(self.act_help)
        h.addAction(self.act_about)

    def cur_table(self):
        w = self.stack.currentWidget()
        return w if isinstance(w, TablePage) else None

    # ---- navigation ----
    def align_act(self, aid: str, from_id: str | None = None) -> None:
        doc = self.doc
        ta = doc.act_by_id(aid)
        if ta is None or not self._unlocked():
            return
        if from_id:
            prev = doc.act_by_id(from_id)
        else:
            same = [a for a in doc.sorted_acts() if a.day == ta.day and a.stage == ta.stage]
            prev = same[same.index(ta) - 1] if ta in same and same.index(ta) > 0 else None
        if prev is None:
            self.toast("No earlier act on the same stage to match to")
            return
        res = {}
        doc.select_act(aid)
        before = sum(analyse_changeover(prev.state, ta.state, doc.similarity(), 0.75,
                                        doc.ev["co_base"], doc.ev["co_per"])["needed"] for _ in [0])
        ok = doc.edit(f"align “{ta.name}” to “{prev.name}”",
                      lambda s: res.update(r=align_to_previous(prev.state, s, doc.similarity())), act_id=aid)
        after = analyse_changeover(prev.state, ta.state, doc.similarity(), 0.75, doc.ev["co_base"], doc.ev["co_per"])["needed"]
        if ok:
            r = res.get("r", {})
            msg = f"Matched “{ta.name}” to “{prev.name}” — changeover now {after} cable(s), was {before}"
            if r.get("unplaced"):
                msg += f" · {r['unplaced']} channel(s) couldn't be placed"
            self.toast(msg)
        else:
            self.toast("Nothing to re-align — the patches already line up")

    def toggle_sidebar(self) -> None:
        """Ctrl+\\ shows / hides the Inspector panel."""
        shown = not self.inspector.isVisible()
        self.inspector.setVisible(shown)
        self.insp_btn.setChecked(shown)
        self.settings.setValue("inspector", "1" if shown else "0")

    def show_palette(self) -> None:
        CommandPalette(self).exec()

    def show_about(self) -> None:
        AboutDialog(self).exec()

    # ---- navigation history (like a browser): page + act ----
    def _here(self) -> tuple:
        return (self.stack.currentIndex(), self.doc.act.id)

    def _record(self) -> None:
        if getattr(self, "_nav_lock", False) or not hasattr(self, "_hist"):
            return
        here = self._here()
        if self._hist and self._hist[self._hpos] == here:
            return
        prev = self._hist[self._hpos] if self._hist else None
        del self._hist[self._hpos + 1:]
        self._hist.append(here)
        self._hist = self._hist[-60:]
        self._hpos = len(self._hist) - 1
        if prev and prev[0] != here[0]:
            self._last_page = prev[0]
        self._sync_nav()

    def _jump(self, pos: int) -> None:
        if not 0 <= pos < len(self._hist):
            return
        page, aid = self._hist[pos]
        self._nav_lock = True
        try:
            if self.doc.act_by_id(aid) is not None and aid != self.doc.act.id:
                self.doc.select_act(aid)
            self.show_page(page)
        finally:
            self._nav_lock = False
        self._hpos = pos
        self._sync_nav()

    def go_back(self) -> None:
        self._jump(self._hpos - 1)

    def go_forward(self) -> None:
        self._jump(self._hpos + 1)

    def last_page(self) -> None:
        lp = getattr(self, "_last_page", None)
        if lp is not None and lp != self.stack.currentIndex():
            self.show_page(lp)

    def step_act(self, d: int) -> None:
        order = self.doc.sorted_acts()
        if len(order) < 2:
            return
        k = next((i for i, a in enumerate(order) if a.id == self.doc.act.id), 0)
        k2 = k + d
        if 0 <= k2 < len(order):
            self.doc.select_act(order[k2].id)
            self.toast(f"{order[k2].name} · {self.doc.day_label(order[k2].day).split(' · ')[0]} {order[k2].start}")

    def _sync_nav(self) -> None:
        if not hasattr(self, "nav_back"):
            return
        self.nav_back.setEnabled(self._hpos > 0)
        self.nav_fwd.setEnabled(self._hpos < len(self._hist) - 1)
        order = self.doc.sorted_acts()
        k = next((i for i, a in enumerate(order) if a.id == self.doc.act.id), 0)
        self.act_prev.setEnabled(k > 0)
        self.act_next.setEnabled(k < len(order) - 1)

    def show_workspace(self, k: int) -> None:
        last = int(self.settings.value(f"ws_last_{k}", WORKSPACES[k][2][0]))
        self.show_page(last if last in WORKSPACES[k][2] else WORKSPACES[k][2][0])

    def _set_section(self, title: str, expanded: bool) -> None:
        pass

    def toggle_section(self, title: str) -> None:
        pass

    def show_page(self, i: int) -> None:
        self.stack.setCurrentIndex(i)
        ws = next(k for k, (_t, _g, pages) in enumerate(WORKSPACES) if i in pages)
        self.ws_buttons[ws].setChecked(True)
        self.settings.setValue(f"ws_last_{ws}", i)
        for n, b in self.nav_buttons:                  # tabs of the current workspace only
            b.setVisible(n in WORKSPACES[ws][2])
        self.crumb.setText(f"{WORKSPACES[ws][0]}  ›  {TAB_NAMES[i]}")
        btn = self.nav_group.button(i)
        if btn:
            btn.setChecked(True)
        if i not in (PAGE_IN, PAGE_OUT):
            self.inspector.show_channel(None, -1)
        self._record()
        on = isinstance(self.stack.currentWidget(), TablePage)
        for a in self.table_actions:
            a.setEnabled(on)
        self.preset_menu.setEnabled(on)

    def goto(self, kind: str, i: int) -> None:
        page = self.in_page if kind == "in" else self.out_page
        self.show_page(PAGE_IN if kind == "in" else PAGE_OUT)
        page.search.clear()
        page.only_free.setChecked(False)
        page.apply_filter()
        page.select_rows([i])
        page.view.setFocus()

    def toast(self, text: str) -> None:
        self.statusBar().showMessage(text, 5000)
        if not hasattr(self, "_notes"):
            return
        self._notes.append((time.strftime("%H:%M"), text))
        del self._notes[:-50]
        self._unread = min(self._unread + 1, 50)
        self._update_notify()

    def _update_notify(self) -> None:
        if not hasattr(self, "_notes"):
            return
        iss = self.doc.issues
        lvl = "error" if any(i[0] == "error" for i in iss) else ("warn" if iss else "")
        self.issues_btn.set_state(len(iss), lvl, self._unread)

    def show_notifications(self) -> None:
        panel = NotifyPanel(self)
        panel.adjustSize()
        b = self.issues_btn
        pt = b.mapToGlobal(QPoint(b.width() - panel.width(), b.height() + 6))
        panel.move(pt)
        panel.show()

    # ---- refresh ----
    def _refresh(self) -> None:
        for p in self.pages:
            p.mark_stale()
        st = self.doc.state
        self._refresh_acts()
        if not self.show_edit.hasFocus() and self.show_edit.text() != st.show_name:
            self.show_edit.setText(st.show_name)
        pi, po = st.patched_count("in"), st.patched_count("out")
        fi, fo = st.free_counts()
        self.stats.setText(f"Inputs {pi}/{len(st.inputs)} patched   ·   Outputs {po}/{len(st.outputs)} patched   ·   "
                           f"Free {fi} IN · {fo} OUT   ·   {len(self.doc.acts)} act(s)")
        self._update_notify()
        if self.inspector.isVisible():
            self.inspector.refresh()
        self._record()
        self._sync_nav()
        self._update_title()

    def _update_title(self) -> None:
        name = os.path.basename(self.doc.path) if self.doc.path else "unsaved"
        ev = self.doc.ev["name"]
        act = self.doc.state.show_name
        head = f"{ev} · {act}" if len(self.doc.acts) > 1 else act
        self.setWindowTitle(f"{'● ' if self.doc.dirty else ''}{head} — {name} — {APP_NAME}")

    def _rename_show(self) -> None:
        new = self.show_edit.text().strip() or "Untitled Show"
        if new != self.doc.state.show_name:
            self.doc.edit("rename act", lambda s: setattr(s, "show_name", new))

    def _pick_act(self, idx: int) -> None:
        aid = self.act_combo.itemData(idx)
        if aid:
            self.doc.select_act(aid)

    def _refresh_acts(self) -> None:
        doc = self.doc
        self.act_combo.blockSignals(True)
        self.act_combo.clear()
        for a in doc.sorted_acts():
            self.act_combo.addItem(f"{a.name}  ·  {doc.day_label(a.day).split(' · ')[0]} {a.start}", a.id)
        self.act_combo.setCurrentIndex(next((i for i, a in enumerate(doc.sorted_acts()) if a.id == doc.act.id), 0))
        self.act_combo.blockSignals(False)

    # ---- stage box interactions ----
    def toggle_mode(self, box: str, s: int) -> None:
        st = self.doc.state
        owner = st.used_map().get((box, s))
        if owner:
            kind, i = owner
            r = st.rows(kind)[i]
            if QMessageBox.question(self, "Switch socket",
                                    f"{box} S{s:02d} is patched to {tag_of(kind)}{i + 1:02d} “{r['name']}”.\n"
                                    "Switching it will unpatch that channel. Continue?") != QMessageBox.StandardButton.Yes:
                return
        self.doc.edit("switch socket", lambda x: x.toggle_mode(box, s))

    def socket_clicked(self, box: str, s: int) -> None:
        if self.doc.state.used_map().get((box, s)):
            self.socket_menu(box, s, self.cursor().pos())
        else:
            self.pick_channel(box, s)

    def socket_menu(self, box: str, s: int, pos: QPoint) -> None:
        st = self.doc.state
        owner = st.used_map().get((box, s))
        m = QMenu(self)
        if owner:
            kind, i = owner
            r = st.rows(kind)[i]
            m.addAction(f"Go to {tag_of(kind)}{i + 1:02d} {r['name']}", lambda: self.goto(kind, i))
            m.addAction("Replace with another channel…", lambda: self.pick_channel(box, s))
            m.addAction("Unpatch", lambda: self.doc.edit("unpatch", lambda x: x.unpatch(kind, i)))
        else:
            m.addAction("Patch channel…", lambda: self.pick_channel(box, s))
            spare = st.is_spare(box, s)
            m.addAction("Free spare" if spare else "Mark as spare (reserve)",
                        lambda: self.doc.edit("toggle spare", lambda x: x.toggle_spare(box, s)))
        m.exec(pos)

    def pick_channel(self, box: str, s: int) -> None:
        st = self.doc.state
        kind = "in" if st.mode(box, s) == "IN" else "out"
        items, patched = [], []
        for i, r in enumerate(st.rows(kind)):
            base = f"{tag_of(kind)}{i + 1:02d}   {r['name'] or '(unnamed)'}"
            if r["box"] != NO_BOX and r["socket"] > 0:
                patched.append((f"{base}      → {r['box']} S{r['socket']:02d}", (kind, i), True))
            else:
                items.append((base, (kind, i), False))
        dlg = ChannelPicker(self, f"Patch {'input' if kind == 'in' else 'output'} to {box} S{s:02d}", items + patched)
        if dlg.exec() != QDialog.DialogCode.Accepted or dlg.chosen() is None:
            return
        k, i = dlg.chosen()

        def mut(x: State) -> None:
            old = x.used_map().get((box, s))
            if old:
                x.unpatch(*old)
            x.patch(k, i, box, s)
        self.doc.edit("patch", mut)

    # ---- files ----
    def _confirm_discard(self) -> bool:
        if not self.doc.dirty:
            return True
        r = QMessageBox.question(self, APP_NAME, "Save changes to this patch before continuing?",
                                 QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard
                                 | QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Save)
        if r == QMessageBox.StandardButton.Cancel:
            return False
        if r == QMessageBox.StandardButton.Save:
            return self.file_save()
        return True

    def _unlocked(self) -> bool:
        if self.doc.locked:
            self.toast("The patch is locked. Unlock it (Ctrl+Shift+L) first.")
            return False
        return True

    def file_new(self) -> None:
        if self._unlocked() and self._confirm_discard():
            self.doc.new()

    def file_open(self) -> None:
        if not self._unlocked() or not self._confirm_discard():
            return
        path, _f = QFileDialog.getOpenFileName(self, "Open patch", self._last_dir(), "Patch files (*.json);;All files (*)")
        if path:
            self.open_path(path, ask=False)

    def open_path(self, path: str, ask: bool = True) -> None:
        if not self._unlocked() or (ask and not self._confirm_discard()):
            return
        try:
            if os.path.getsize(path) > MAX_OPEN_MB * 1024 * 1024:
                raise ValueError(f"File is larger than {MAX_OPEN_MB} MB — this is not a patch file.")
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            self.doc.load(data, path)
        except Exception as ex:                                     # noqa: BLE001
            QMessageBox.critical(self, "Could not open file", f"{path}\n\n{ex}")
            return
        self._add_recent(path)
        self.toast(f"Opened {os.path.basename(path)}")

    def file_save(self) -> bool:
        return self._save_to(self.doc.path) if self.doc.path else self.file_save_as()

    def file_save_as(self) -> bool:
        start = self.doc.path or os.path.join(self._last_dir(), self.doc.state.show_name.replace(" ", "_") + ".json")
        path, _f = QFileDialog.getSaveFileName(self, "Save patch", start, "Patch files (*.json)")
        if not path:
            return False
        if not path.lower().endswith(".json"):
            path += ".json"
        return self._save_to(path)

    def _save_to(self, path: str) -> bool:
        try:
            if os.path.exists(path):                       # keep the previous version next to it
                shutil.copy2(path, path + ".bak")
            atomic_write(path, json.dumps(self.doc.file_data(), indent=2, ensure_ascii=False))
        except Exception as ex:                                     # noqa: BLE001
            QMessageBox.critical(self, "Could not save", f"{path}\n\n{ex}")
            return False
        self.doc.mark_saved(path)
        self._add_recent(path)
        self._clear_autosave()
        self.toast(f"Saved {os.path.basename(path)}")
        return True

    def _last_dir(self) -> str:
        return os.path.dirname(self.doc.path) if self.doc.path else str(self.settings.value("last_dir", str(Path.home())))

    def _recent(self) -> list:
        v = self.settings.value("recent", [])
        return [v] if isinstance(v, str) else list(v or [])

    def _add_recent(self, path: str) -> None:
        r = [p for p in self._recent() if p != path]
        self.settings.setValue("recent", ([path] + r)[:self.MAX_RECENT])
        self.settings.setValue("last_dir", os.path.dirname(path))
        self._update_recent_menu()

    def _update_recent_menu(self) -> None:
        self.recent_menu.clear()
        files = [p for p in self._recent() if os.path.exists(p)]
        for p in files:
            self.recent_menu.addAction(os.path.basename(p), lambda p=p: self.open_path(p))
        self.recent_menu.setEnabled(bool(files))

    def dragEnterEvent(self, e) -> None:
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e) -> None:
        for u in e.mimeData().urls():
            f = u.toLocalFile()
            if f.lower().endswith(".json"):
                self.open_path(f)
                break
            if f.lower().endswith(".pdf"):                 # a rider dropped on the window
                self.import_rider(f)
                break

    def show_linecheck(self) -> None:
        if not any(r["name"] for r in self.doc.state.inputs + self.doc.state.outputs):
            self.toast("This act has no named channels to check yet")
            return
        LineCheckDialog(self).exec()

    def _toggle_docplot(self) -> None:
        self.settings.setValue("doc_plot", "true" if self.act_docplot.isChecked() else "false")
        self.toast("Stage plots " + ("included in" if self.act_docplot.isChecked() else "left out of") + " documents")

    def import_rider(self, path: str | None = None) -> None:
        if not self._unlocked():
            return
        RiderImportDialog(self, path if isinstance(path, str) else None).exec()

    # ---- autosave / crash recovery ----
    def _autosave_path(self) -> str:
        d = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation)
        os.makedirs(d, exist_ok=True)
        return os.path.join(d, "autosave.json")

    def _write_autosave(self) -> None:
        if not self.doc.dirty:
            return
        try:
            data = self.doc.file_data()
            data["_source_path"] = self.doc.path
            atomic_write(self._autosave_path(), json.dumps(data))
        except Exception:                                           # noqa: BLE001
            pass

    def _clear_autosave(self) -> None:
        try:
            os.unlink(self._autosave_path())
        except OSError:
            pass

    def _maybe_recover(self) -> None:
        p = self._autosave_path()
        if len(sys.argv) > 1 or not os.path.exists(p):
            return
        if QMessageBox.question(self, "Recover unsaved work",
                                "The app closed unexpectedly last time. Restore the unsaved patch?") \
                == QMessageBox.StandardButton.Yes:
            try:
                with open(p, encoding="utf-8") as f:
                    data = json.load(f)
                self.doc.load(data, data.get("_source_path"), dirty=True)
                return
            except Exception as ex:                                 # noqa: BLE001
                QMessageBox.warning(self, "Recovery failed", str(ex))
        self._clear_autosave()

    # ---- exports ----
    def _doc_for_print(self) -> QTextDocument:
        d = QTextDocument()
        _PLOT_REFS.clear()
        html_ = self.labels_page.document_html(PRINT_COLORS)
        if self.settings.value("doc_plot", "true") == "true":
            for key, st in _PLOT_REFS.items():          # every act's stage plot, drawn for paper
                d.addResource(QTextDocument.ResourceType.ImageResource, QUrl(key), render_plot_image(st))
        else:
            html_ = re.sub(r'<h3[^>]*>Stage plot[^<]*</h3><p><img src="plot:\d+"[^>]*></p>', "", html_)
        _PLOT_REFS.clear()
        d.setHtml(html_)
        return d

    def _base_name(self) -> str:
        key = self.labels_page.scope_key()
        if key == "act" and len(self.doc.acts) > 1:
            base = f"{self.doc.ev['name']}_{self.doc.state.show_name}"
        else:
            base = self.doc.ev["name"] if len(self.doc.acts) > 1 else self.doc.state.show_name
        return re.sub(r"[^\w.-]+", "_", base).strip("_") or "patch"

    def _default_name(self, ext: str) -> str:
        return os.path.join(self._last_dir(), self._base_name() + ext)

    def export_pdf(self) -> None:
        path, _f = QFileDialog.getSaveFileName(self, "Export PDF", self._default_name(".pdf"), "PDF (*.pdf)")
        if not path:
            return
        if not path.lower().endswith(".pdf"):
            path += ".pdf"
        w = QPdfWriter(path)
        w.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
        w.setPageMargins(QMarginsF(12, 12, 12, 12), QPageLayout.Unit.Millimeter)
        w.setTitle(self.doc.ev["name"] or self.doc.state.show_name)
        paint_document(self._doc_for_print(), w)
        self.toast(f"Exported {os.path.basename(path)}")

    def print_doc(self) -> None:
        from PySide6.QtPrintSupport import QPrintDialog, QPrinter
        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        printer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
        if QPrintDialog(printer, self).exec() == QDialog.DialogCode.Accepted:
            paint_document(self._doc_for_print(), printer)

    def export_txt(self) -> None:
        path, _f = QFileDialog.getSaveFileName(self, "Export text", self._default_name(".txt"), "Text (*.txt)")
        if path:
            key = self.labels_page.scope_key()
            text = build_txt(self.doc.state, self.doc.state.show_name) if key == "act" else build_project_txt(self.doc)
            atomic_write(path, text)
            self.toast(f"Exported {os.path.basename(path)}")

    def export_csv(self) -> None:
        path, _f = QFileDialog.getSaveFileName(self, "Export CSV", self._default_name(".csv"), "CSV (*.csv)")
        if path:
            atomic_write(path, build_csv(self.doc))
            self.toast(f"Exported {os.path.basename(path)}")

    # ---- appearance ----
    def apply_appearance(self, name: str, custom: dict | None = None, scale: str | None = None) -> None:
        name = theme_name(name)
        pt = FONT_SCALES.get(scale or str(self.settings.value("font_scale", DEFAULT_FONT_SCALE)),
                             FONT_SCALES[DEFAULT_FONT_SCALE])
        apply_theme(QApplication.instance(), name, custom, pt)
        self.settings.setValue("theme", name)
        if scale:
            self.settings.setValue("font_scale", scale)
        if custom is not None:
            self.settings.setValue("custom_theme", json.dumps(custom))
        for (_t, glyph, _p), b in zip(WORKSPACES, self.ws_buttons):      # icons follow the theme colours
            b.setIcon(glyph_icon(glyph))
        for b in self.side.findChildren(QToolButton, "RailBtnSmall"):
            g = {"Setup": "⚙", "Look": "◐", "Keys": "?"}.get(b.text())
            if g:
                b.setIcon(glyph_icon(g, 18))
        for p in self.pages:
            p.mark_stale()
        self.in_page.model.refresh()
        self.out_page.model.refresh()
        self.schedule_page.timeline.update()
        self._refresh()

    def show_appearance(self) -> None:
        AppearanceDialog(self).exec()

    def swap_theme(self) -> None:
        s = self.settings
        cur = theme_name(str(s.value("theme", DEFAULT_THEME)))
        new = theme_counterpart(cur)
        s.setValue("theme", new)
        self.apply_appearance(new)
        self.statusBar().showMessage(f"Theme: {new}", 2500)

    # ---- undo / redo (lock aware) ----
    def _sync_undo(self, *_args) -> None:
        try:
            st, lk = self.doc.stack, self.doc.locked
            st.canUndo()
        except RuntimeError:                      # window is being torn down
            return
        self.act_undo.setEnabled(st.canUndo() and not lk)
        self.act_undo.setText(f"Undo {st.undoText()}" if st.canUndo() else "Undo")
        self.act_redo.setEnabled(st.canRedo() and not lk)
        self.act_redo.setText(f"Redo {st.redoText()}" if st.canRedo() else "Redo")

    def do_undo(self) -> None:
        if self.doc.locked or not self.doc.stack.canUndo():
            return
        text = self.doc.stack.undoText()
        self.doc.stack.undo()
        self.doc.log("Host", f"Undo: {text}")

    def do_redo(self) -> None:
        if self.doc.locked or not self.doc.stack.canRedo():
            return
        text = self.doc.stack.redoText()
        self.doc.stack.redo()
        self.doc.log("Host", f"Redo: {text}")

    # ---- lock ----
    def toggle_lock(self) -> None:
        self.doc.set_locked(not self.doc.locked)

    def _on_lock_changed(self) -> None:
        lk = self.doc.locked
        self.act_lock.blockSignals(True)
        self.act_lock.setChecked(lk)
        self.act_lock.blockSignals(False)
        self.lock_btn.setText("🔒 Locked" if lk else "🔓")
        self.lock_btn.setToolTip("Patch locked — click to unlock (Ctrl+Shift+L)" if lk else "Lock the patch (Ctrl+Shift+L)")
        set_css(self.lock_btn, f"QPushButton#Pill{{color:{T['yellow']};border-color:{T['yellow']};font-weight:700;}}" if lk else "")
        fw = QApplication.focusWidget()
        if lk and fw is not None and fw.parent() is not None and fw is not self.lock_btn:
            fw.clearFocus()                                     # closes any open cell editor
        self._sync_undo()
        self._refresh_timer.start()
        self.toast("Patch locked: no one can edit until you unlock it" if lk else "Patch unlocked")

    # ---- dialogs that stay open next to the main window ----
    def _show_dialog(self, key: str, cls) -> None:
        dlg = self._dialogs.get(key)
        if dlg is None:
            dlg = self._dialogs[key] = cls(self)
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()

    def show_activity(self) -> None:
        self._show_dialog("activity", ActivityDialog)

    def show_history(self) -> None:
        self._show_dialog("history", HistoryDialog)

    def show_snapshots(self) -> None:
        dlg = self._dialogs.get("snapshots")
        if dlg is not None:
            dlg.refresh()
        self._show_dialog("snapshots", SnapshotsDialog)

    def show_revisions(self) -> None:
        RevisionsDialog(self).exec()

    def show_compare(self) -> None:
        CompareActsDialog(self).exec()

    def apply_pins_action(self) -> None:
        if not self._unlocked():
            return
        if not self.doc.ev.get("pins"):
            self.toast("No pinned channels yet. Add them on the Event page.")
            return
        n = self.doc.apply_pins()
        self.toast(f"Applied {n} pinned channel(s) to all {len(self.doc.acts)} act(s)")

    def auto_schedule(self) -> None:
        if not self._unlocked():
            return
        doc = self.doc
        text, ok = QInputDialog.getText(self, "Auto-schedule",
                                        "Day start time (first act), e.g. 18:00:", text="18:00")
        if not ok:
            return
        start0 = parse_hm(text, 18 * 60)
        sim = doc.similarity()

        def mut(d: "Doc") -> None:
            for di in range(len(d.days)):
                by_stage: dict = {}
                for a in d.sorted_acts():
                    if a.day == di:
                        by_stage.setdefault(a.stage, []).append(a)
                for acts in by_stage.values():
                    t = start0
                    prev = None
                    for a in acts:
                        if prev is not None:
                            co = analyse_changeover(prev.state, a.state, sim, 0.75,
                                                    d.ev["co_base"], d.ev["co_per"])["estimate"]
                            t += co
                        dur = a.span()[1] - a.span()[0]
                        a.start, a.end = fmt_hm(t), fmt_hm(t + dur)
                        t += dur
                        prev = a
        doc.edit_project("auto-schedule", mut)
        self.toast("Re-timed every act so changeovers fit. Adjust the first start time or durations as needed.")

    # ---- go to channel ----
    def go_to_channel(self) -> None:
        cur = self.cur_table()
        text, ok = QInputDialog.getText(self, "Go to channel", "Channel (for example 12, I12 or O3):")
        if not ok:
            return
        m = re.fullmatch(r"\s*([IiOo])?\s*(\d{1,3})\s*", text)
        if not m:
            self.toast(f"“{text.strip()}” is not a channel. Try 12, I12 or O3")
            return
        kind = ("out" if m.group(1).lower() == "o" else "in") if m.group(1) else (cur.kind if cur else "in")
        n = int(m.group(2)) - 1
        if not 0 <= n < len(self.doc.state.rows(kind)):
            self.toast(f"There is no {tag_of(kind)}{n + 1:02d} in this show")
            return
        self.goto(kind, n)

    # ---- presets & templates ----
    def _populate_presets(self) -> None:
        self.preset_menu.clear()
        cur = self.cur_table()
        if cur is None:
            return
        for name in PRESETS[cur.kind]:
            self.preset_menu.addAction(name, lambda n=name: cur.insert_preset(n))

    def _templates_dir(self) -> str:
        d = os.path.join(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation), "templates")
        os.makedirs(d, exist_ok=True)
        return d

    def _populate_templates(self) -> None:
        self.tpl_menu.clear()
        for name, cfg in BUILTIN_TEMPLATES.items():
            self.tpl_menu.addAction(name, lambda c=cfg: self.new_from_config(c))
        mine = sorted(f for f in os.listdir(self._templates_dir()) if f.endswith(".json"))
        if mine:
            self.tpl_menu.addSeparator()
            for f in mine:
                self.tpl_menu.addAction(f[:-5], lambda f=f: self.new_from_template_file(os.path.join(self._templates_dir(), f)))

    def new_from_config(self, cfg: dict) -> None:
        if self._unlocked() and self._confirm_discard():
            self.doc.load(State(cfg).to_json(), None)

    def new_from_template_file(self, path: str) -> None:
        if not self._unlocked() or not self._confirm_discard():
            return
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            for a in (data.get("acts") or []):
                if isinstance(a, dict):
                    a.pop("snapshots", None)
            self.doc.load(data, None)
        except Exception as ex:                                     # noqa: BLE001
            QMessageBox.critical(self, "Could not open template", str(ex))

    def save_template(self) -> None:
        name, ok = QInputDialog.getText(self, "Save as template", "Template name:", text=self.doc.ev["name"])
        name = re.sub(r"[^\w .\-]", "", name).strip()
        if not ok or not name:
            return
        data = self.doc.file_data()
        try:
            atomic_write(os.path.join(self._templates_dir(), name + ".json"), json.dumps(data, indent=2, ensure_ascii=False))
        except Exception as ex:                                     # noqa: BLE001
            QMessageBox.critical(self, "Could not save template", str(ex))
            return
        self.toast(f"Saved template “{name}”. Find it under File → New from template")

    # ---- CSV import ----
    def import_csv(self) -> None:
        if not self._unlocked():
            return
        path, _f = QFileDialog.getOpenFileName(self, "Import CSV", self._last_dir(), "CSV (*.csv *.txt);;All files (*)")
        if not path:
            return
        try:
            with open(path, encoding="utf-8-sig", newline="") as f:
                text = f.read()
            try:
                dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t")
            except csv.Error:
                dialect = csv.excel
            rows = list(csv.DictReader(io.StringIO(text), dialect=dialect))
        except Exception as ex:                                     # noqa: BLE001
            QMessageBox.critical(self, "Could not read CSV", str(ex))
            return
        stats = {"rows": 0, "rejected": 0, "outside": 0}
        counters = {"in": 0, "out": 0}

        def mut(s: State) -> None:
            for raw in rows:
                r = {str(k).strip().lower(): (v or "").strip() for k, v in raw.items() if k}
                kind = "out" if r.get("kind", "input")[:1].lower() == "o" else "in"
                try:
                    idx = int(r["ch"]) - 1 if r.get("ch") else counters[kind]
                except ValueError:
                    idx = counters[kind]
                counters[kind] = idx + 1
                if not 0 <= idx < len(s.rows(kind)):
                    stats["outside"] += 1
                    continue
                stats["rows"] += 1
                for key in ("name", "type", "box", "socket", "gear", "location", "note"):
                    if key not in r or (key == "type" and kind == "in"):
                        continue
                    if not ChannelModel._apply_text(s, kind, idx, key, r[key]):
                        stats["rejected"] += 1
        self.doc.edit("import csv", mut)
        msg = f"Imported {stats['rows']} row(s)"
        if stats["rejected"]:
            msg += f" · {stats['rejected']} value(s) skipped (socket busy or invalid)"
        if stats["outside"]:
            msg += f" · {stats['outside']} row(s) beyond the channel count were ignored"
        self.toast(msg)

    def toggle_fullscreen(self) -> None:
        if self.isFullScreen():
            self.showNormal()
        else:
            self.showFullScreen()
        self.act_full.setChecked(self.isFullScreen())

    def show_issues(self) -> None:
        IssuesDialog(self).exec()

    def show_share(self) -> None:
        if self.share_dlg is None:
            self.share_dlg = ShareDialog(self)
        self.share_dlg.show()
        self.share_dlg.raise_()
        self.share_dlg.activateWindow()

    def _update_live_btn(self) -> None:
        if self.live.running:
            n = len(self.live._client_list())
            self.live_btn.setText(f"●  Live · {n} connected" if n else "●  Live")
            set_css(self.live_btn, f"QPushButton#Pill{{color:{T['green']};border-color:{T['green']};font-weight:700;}}")
        else:
            self.live_btn.setText("○  Share")
            set_css(self.live_btn, "")

    def show_setup(self) -> None:
        if not self._unlocked():
            return
        dlg = SetupDialog(self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        cfg = dlg.cfg()
        if clamp_cfg(cfg) == self.doc.state.cfg:
            return
        lost = sum(a.state.resize_impact(cfg)[0] for a in self.doc.acts)
        n_acts = len(self.doc.acts)
        extra = f" across {n_acts} acts" if n_acts > 1 else ""
        if lost and QMessageBox.question(self, "Resize every act?",
                                         f"This resizes all {n_acts} act(s). {lost} channel(s) that contain data "
                                         f"will be removed{extra}. Continue?") != QMessageBox.StandardButton.Yes:
            return
        self.doc.edit_project("show setup", lambda d: [a.state.resize(cfg) for a in d.acts])
        self.toast(f"Setup updated for {n_acts} act(s)")

    def show_help(self) -> None:
        rows = [("Type / F2 / Enter", "Edit the selected cell (Enter then moves down)"),
                ("Tab / Shift+Tab", "Next / previous cell while editing"),
                ("Click CH number", "Select the whole channel row"),
                ("Ctrl+C / Ctrl+V", "Copy / paste cells (works with Excel and Google Sheets)"),
                ("Del", "Clear selected cells"),
                ("Ctrl+K", "Search: jump to any channel, act or page, or run any command"),
                ("Ctrl+\\", "Show / hide the Inspector"),
                ("Ctrl+Shift+I", "Import an artist rider PDF (or drop the PDF on the window)"),
                ("Ctrl+Shift+E", "Equipment list — mics, DIs, wireless, stands, monitors"),
                ("F5", "Line check — Space = OK, X = problem"),
                ("Ctrl+D", "Fill down (names ending in a number count up)"),
                ("Ctrl+Shift+P", "Auto-patch selected channels"),
                ("Ctrl+Shift+U", "Unpatch selected channels"),
                ("Alt+↑ / Alt+↓", "Move channel up / down"),
                ("Ctrl+I", "Insert empty channel (everything below shifts)"),
                ("Ctrl+F", "Filter the channel list  (try “A3”, “drums”, “I12”)"),
                ("Ctrl+Z / Ctrl+Shift+Z", "Undo / redo everything"),
                ("Ctrl+1 … 9", "Pages in tab order: Schedule, Event, Overview, Inputs, Outputs, Boxes, Plot, Changeover, Documents"),
                ("Alt+1 / 2 / 3", "Festival / Patch / Deliver"),
                ("Alt+← / Alt+→", "Back / Forward (pages and acts)"),
                ("Ctrl+Tab", "Jump back to the last page"),
                ("Ctrl+PgUp / Ctrl+PgDn", "Previous / next act in running order (also Ctrl+[ / Ctrl+])"),
                ("Schedule page", "Drag act blocks to move them; drag the right edge to resize"),
                ("Changeover page", "Shows which cables to move between two bands"),
                ("Ctrl+S / Ctrl+E", "Save / export PDF"),
                ("Ctrl+B", "Quick patch: selected channels onto consecutive sockets from e.g. A3"),
                ("Ctrl+G", "Go to a channel (12, I12, O3)"),
                ("Ctrl+Shift+L", "Lock the patch so nobody can change it during the show"),
                ("F6 / F7 / F9", "Undo history / Snapshots / Activity log"),
                ("F11", "Full screen (great for the Overview on a second monitor)"),
                ("Ctrl+L", "Share a live session with phones / other computers"),
                ("Ctrl+,", "Show setup: channel and stage box counts"),
                ("F8", "Check the patch for problems")]
        body = "".join(f"<tr><td style='padding:2px 14px 2px 0'><b>{html.escape(k)}</b></td><td>{html.escape(v)}</td></tr>"
                       for k, v in rows)
        QMessageBox.information(self, "Keyboard shortcuts", f"<table>{body}</table>")

    def closeEvent(self, e) -> None:
        if not self._confirm_discard():
            e.ignore()
            return
        self.live.stop()
        self.settings.setValue("geometry", self.saveGeometry())
        self._clear_autosave()
        e.accept()


# ─────────────────────────────────────────────────────────────────────────────
def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setOrganizationName(ORG_NAME)
    app.setStyle("Fusion")
    settings = QSettings(ORG_NAME, APP_NAME)
    theme = theme_name(str(settings.value("theme", DEFAULT_THEME)))
    custom = load_custom_theme(settings)
    scale = str(settings.value("font_scale", DEFAULT_FONT_SCALE))
    apply_theme(app, theme, custom, FONT_SCALES.get(scale, FONT_SCALES[DEFAULT_FONT_SCALE]))
    win = MainWindow()
    win.show()
    if len(sys.argv) > 1 and os.path.isfile(sys.argv[1]):
        win.open_path(sys.argv[1], ask=False)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
