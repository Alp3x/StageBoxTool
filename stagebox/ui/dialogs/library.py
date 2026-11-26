"""Artist library: acts saved once (patch, stage plot, notes) and added to any festival."""
from __future__ import annotations

import os
from typing import TYPE_CHECKING

from PySide6.QtCore import QStandardPaths, Qt
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)

from stagebox.core.library import list_artists, load_artist, save_artist
from stagebox.logs import log

if TYPE_CHECKING:
    from stagebox.ui.main_window import MainWindow


def library_dir() -> str:
    base = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation) or os.path.expanduser("~")
    return os.path.join(base, "artists")


def save_current_act(win: MainWindow) -> None:
    try:
        save_artist(library_dir(), win.doc.act)
    except OSError as ex:
        log.exception("save artist")
        QMessageBox.critical(win, "Could not save to the artist library", str(ex))
        return
    win.toast(f"Saved “{win.doc.act.name}” to the artist library")


class LibraryDialog(QDialog):
    def __init__(self, win: MainWindow) -> None:
        super().__init__(win)
        self.win = win
        self.setWindowTitle("Artist library")
        self.resize(520, 560)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 16, 20, 14)
        lay.setSpacing(10)
        head = QLabel("Artist library")
        head.setObjectName("PageTitle")
        sub = QLabel("Acts you saved with “Save act to library”. Adding one copies its patch, stage plot and notes "
                     "into this festival as a new act on the current day.")
        sub.setObjectName("Dim")
        sub.setWordWrap(True)
        self.q = QLineEdit()
        self.q.setPlaceholderText("Search artists")
        self.q.textChanged.connect(self.refresh)
        self.list = QListWidget()
        self.list.itemDoubleClicked.connect(lambda _i: self.add())
        btns = QHBoxLayout()
        self.b_del = QPushButton("Delete")
        self.b_del.clicked.connect(self.delete)
        b_folder = QPushButton("Open folder")
        b_folder.clicked.connect(self.open_folder)
        self.b_add = QPushButton("Add to festival")
        self.b_add.setObjectName("Primary")
        self.b_add.clicked.connect(self.add)
        btns.addWidget(self.b_del)
        btns.addWidget(b_folder)
        btns.addStretch(1)
        btns.addWidget(self.b_add)
        for w in (head, sub, self.q, self.list):
            lay.addWidget(w)
        lay.setStretchFactor(self.list, 1)
        lay.addLayout(btns)
        self.refresh()

    def refresh(self) -> None:
        self.list.clear()
        q = self.q.text().strip().lower()
        for name, path in list_artists(library_dir()):
            if q and q not in name.lower():
                continue
            it = QListWidgetItem(name)
            it.setData(Qt.ItemDataRole.UserRole, path)
            self.list.addItem(it)
        if not self.list.count():
            self.list.addItem(QListWidgetItem("No artists saved yet." if not q else "No match."))
        self.list.setCurrentRow(0)

    def _path(self) -> str:
        it = self.list.currentItem()
        return it.data(Qt.ItemDataRole.UserRole) if it else ""

    def add(self) -> None:
        path = self._path()
        if not path:
            return
        try:
            act = load_artist(path)
        except (OSError, ValueError) as ex:
            QMessageBox.critical(self, "Could not read this artist", str(ex))
            return
        doc = self.win.doc
        act.day, act.stage = doc.act.day, doc.act.stage
        aid = doc.add_act({"name": act.name, "day": act.day, "stage": act.stage, "notes": act.notes,
                           "contact": act.contact, "tech": act.tech}, state=act.state)
        if aid:
            doc.select_act(aid)
            self.win.toast(f"Added “{act.name}”. Set its time on the Schedule page.")
            self.accept()

    def delete(self) -> None:
        path = self._path()
        if path and QMessageBox.question(self, "Delete artist", f"Delete “{os.path.basename(path)[:-5]}” from the "
                                         "library? Festivals that already use it keep their copy.") \
                == QMessageBox.StandardButton.Yes:
            os.remove(path)
            self.refresh()

    def open_folder(self) -> None:
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        os.makedirs(library_dir(), exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(library_dir()))
