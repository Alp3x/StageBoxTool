"""Small reusable widgets."""
from __future__ import annotations

import html
from typing import TYPE_CHECKING

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemDelegate,
    QAbstractItemView,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QScrollArea,
    QTableView,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from stagebox.ui.theme import T

if TYPE_CHECKING:
    from stagebox.ui.main_window import MainWindow
    from stagebox.ui.models import OverviewModel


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
