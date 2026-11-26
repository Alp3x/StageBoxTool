"""TODO"""
from __future__ import annotations

import html
from typing import TYPE_CHECKING

from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
)

from stagebox.rider_support import RI
from stagebox.ui.theme import T
from stagebox.version import APP_NAME, APP_VERSION, CHANGELOG, FILE_VERSION

if TYPE_CHECKING:
    from stagebox.ui.main_window import MainWindow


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
