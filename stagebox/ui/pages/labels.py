"""TODO"""
from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
)

from stagebox.export.html import build_html, build_project_html
from stagebox.ui.pages.base import Page
from stagebox.ui.printing import screen_doc_colors

if TYPE_CHECKING:
    from stagebox.ui.main_window import MainWindow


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
