"""Printing helpers for QTextDocument."""
from __future__ import annotations

from PySide6.QtCore import QRectF, QSizeF
from PySide6.QtGui import QPainter, QTextDocument

from stagebox.ui.theme import T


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
