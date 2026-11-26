"""The main window: layout, navigation, menus and file handling."""
from __future__ import annotations

import csv
import html
import json
import os
import re
import shutil
import sys
import time
from pathlib import Path

from PySide6.QtCore import (
    QMarginsF,
    QPoint,
    QSettings,
    QSize,
    QStandardPaths,
    Qt,
    QTimer,
    QUrl,
)
from PySide6.QtGui import (
    QAction,
    QKeySequence,
    QPageLayout,
    QPageSize,
    QPdfWriter,
    QTextDocument,
)
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QSplitter,
    QStackedWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from stagebox.core.changeover import (
    align_to_previous,
    analyse_changeover,
    auto_schedule,
)
from stagebox.core.console import channel_list_csv, x32_scene
from stagebox.core.constants import BUILTIN_TEMPLATES, MAX_OPEN_MB, NO_BOX, PRESETS
from stagebox.core.labels import cable_labels, labels_csv
from stagebox.core.project import atomic_write
from stagebox.core.state import State, clamp_cfg, tag_of
from stagebox.core.timeutil import parse_hm
from stagebox.doc.document import Doc
from stagebox.export.csv_import import import_message, import_rows, read_csv
from stagebox.export.html import PRINT_COLORS, build_label_sheet_html
from stagebox.export.text import build_csv, build_project_txt, build_txt
from stagebox.live.server import LiveServer
from stagebox.logs import log, log_dir
from stagebox.ui.dialogs.about import AboutDialog
from stagebox.ui.dialogs.appearance import AppearanceDialog
from stagebox.ui.dialogs.equipment import EquipmentDialog
from stagebox.ui.dialogs.history import (
    ActivityDialog,
    CompareActsDialog,
    HistoryDialog,
    RevisionsDialog,
    SnapshotsDialog,
)
from stagebox.ui.dialogs.inventory import InventoryDialog
from stagebox.ui.dialogs.library import LibraryDialog, save_current_act
from stagebox.ui.dialogs.linecheck import LineCheckDialog
from stagebox.ui.dialogs.palette import CommandPalette
from stagebox.ui.dialogs.pickers import ChannelPicker, IssuesDialog
from stagebox.ui.dialogs.rf import RFDialog
from stagebox.ui.dialogs.rider import RiderImportDialog
from stagebox.ui.dialogs.setup import SetupDialog
from stagebox.ui.dialogs.share import ShareDialog
from stagebox.ui.i18n import LANGS, tr
from stagebox.ui.inspector import Inspector
from stagebox.ui.nav import (
    PAGE_IN,
    PAGE_NAMES,
    PAGE_OUT,
    PAGE_OVERVIEW,
    TAB_NAMES,
    WORKSPACES,
)
from stagebox.ui.pages.boxes import BoxesPage
from stagebox.ui.pages.changeover import ChangeoverPage
from stagebox.ui.pages.event import EventPage
from stagebox.ui.pages.labels import LabelsPage
from stagebox.ui.pages.overview import OverviewPage
from stagebox.ui.pages.plot import StagePlotPage
from stagebox.ui.pages.schedule import SchedulePage
from stagebox.ui.pages.tables import TablePage
from stagebox.ui.plot import _PLOT_REFS, render_plot_image
from stagebox.ui.printing import paint_document
from stagebox.ui.theme import (
    DEFAULT_FONT_SCALE,
    DEFAULT_THEME,
    FONT_SCALES,
    T,
    apply_theme,
    set_css,
    theme_counterpart,
    theme_name,
)
from stagebox.ui.widgets import NotifyButton, NotifyPanel, glyph_icon
from stagebox.version import APP_NAME, APP_VERSION, ORG_NAME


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
            b.setProperty("glyph", glyph)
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
            b = QPushButton(tr(TAB_NAMES[n]))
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
        search = QPushButton("Search…   Ctrl+K")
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
        self.act_x32 = self._act("X32 / M32 scene (names and colours)…", self.export_x32)
        self.act_chlist = self._act("Console channel list (CSV)…", self.export_console_csv)
        self.act_lbl_csv = self._act("Cable labels for P-touch / DYMO (CSV)…", self.export_labels_csv)
        self.act_lbl_pdf = self._act("Cable label sheet (PDF)…", self.export_labels_pdf)
        self.act_rf = self._act("RF list…", lambda: self._show_dialog("rf", RFDialog), "Ctrl+Shift+R")
        self.act_inventory = self._act("Inventory and shortages…", lambda: self._show_dialog("inv", InventoryDialog))
        self.act_lib_save = self._act("Save act to artist library", lambda: save_current_act(self))
        self.act_library = self._act("Add act from artist library…", lambda: LibraryDialog(self).exec())
        self.act_logs = self._act("Open log folder", self.open_log_folder)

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
        fc = f.addMenu("Export for console")
        fc.addAction(self.act_x32)
        fc.addAction(self.act_chlist)
        fl = f.addMenu("Cable labels")
        fl.addAction(self.act_lbl_pdf)
        fl.addAction(self.act_lbl_csv)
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
        lm = v.addMenu("Language")
        cur = str(self.settings.value("language", "en"))
        for code, (label, _d) in LANGS.items():
            a = lm.addAction(label, lambda c=code: self._set_language(c))
            a.setCheckable(True)
            a.setChecked(code == cur)
        t = mb.addMenu("&Tools")
        for a in (self.act_rider, self.act_equip, self.act_inventory, self.act_rf, self.act_linecheck):
            t.addAction(a)
        t.addSeparator()
        t.addAction(self.act_library)
        t.addAction(self.act_lib_save)
        t.addSeparator()
        for a in (self.act_check, self.act_compare, self.act_autosched):
            t.addAction(a)
        t.addSeparator()
        t.addAction(self.act_docplot)
        h = mb.addMenu("&Help")
        h.addAction(self.act_help)
        h.addAction(self.act_about)
        h.addAction(self.act_logs)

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
        self.crumb.setText(f"{tr(WORKSPACES[ws][0])}  ›  {tr(TAB_NAMES[i])}")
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
            log.exception("%s", ex)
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
            log.exception("%s", ex)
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
            self._autosave_failed = False
        except (OSError, TypeError, ValueError) as ex:
            log.exception("autosave failed")
            if not getattr(self, "_autosave_failed", False):       # say it once, not every 30 s
                self._autosave_failed = True
                self.toast(f"Autosave failed: {ex}. Save the show to keep your changes.")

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
                log.exception("%s", ex)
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

    def _save_text(self, title: str, suffix: str, filt: str, text: str) -> None:
        path, _f = QFileDialog.getSaveFileName(self, title, self._default_name(suffix), filt)
        if not path:
            return
        try:
            atomic_write(path, text)
        except OSError as ex:
            log.exception("export")
            QMessageBox.critical(self, "Could not save", f"{path}\n\n{ex}")
            return
        self.toast(f"Exported {os.path.basename(path)}")

    def export_x32(self) -> None:
        st = self.doc.state
        self._save_text("Export X32 / M32 scene names", "_x32.scn", "X32 scene (*.scn)", x32_scene(st))

    def export_console_csv(self) -> None:
        self._save_text("Export console channel list", "_channels.csv", "CSV (*.csv)", channel_list_csv(self.doc.state))

    def export_labels_csv(self) -> None:
        self._save_text("Export cable labels for P-touch / DYMO", "_labels.csv", "CSV (*.csv)",
                        labels_csv(cable_labels(self.doc.state)))

    def export_labels_pdf(self) -> None:
        path, _f = QFileDialog.getSaveFileName(self, "Cable label sheet", self._default_name("_labels.pdf"), "PDF (*.pdf)")
        if not path:
            return
        if not path.lower().endswith(".pdf"):
            path += ".pdf"
        d = QTextDocument()
        d.setHtml(build_label_sheet_html(self.doc.state, cable_labels(self.doc.state)))
        w = QPdfWriter(path)
        w.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
        w.setPageMargins(QMarginsF(8, 10, 8, 10), QPageLayout.Unit.Millimeter)
        paint_document(d, w)
        self.toast(f"Exported {os.path.basename(path)}")

    def _set_language(self, code: str) -> None:
        self.settings.setValue("language", code)
        QMessageBox.information(self, "Language", "The new language is used the next time you start the app.\n"
                                "O novo idioma é usado da próxima vez que abrir a aplicação.")

    def open_log_folder(self) -> None:
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        QDesktopServices.openUrl(QUrl.fromLocalFile(log_dir()))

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
            g = b.property("glyph")                      # not the text: it may be translated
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
        self.lock_btn.setText("Locked" if lk else "Lock")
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
        doc.edit_project("auto-schedule", lambda d: auto_schedule(d, start0))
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
            log.exception("%s", ex)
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
            log.exception("%s", ex)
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
            rows = read_csv(path)
        except (OSError, csv.Error, UnicodeDecodeError) as ex:
            log.exception("csv import")
            QMessageBox.critical(self, "Could not read CSV", str(ex))
            return
        stats: dict = {}
        self.doc.edit("import csv", lambda s: stats.update(import_rows(s, rows)))
        self.toast(import_message(stats))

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
            self.live_btn.setText("Share")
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
        self.doc.edit_project("show setup", lambda d: [a.state.resize(cfg) for a in d.acts], patches=True)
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
