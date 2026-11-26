"""Stage plot view and rendering the plot to an image."""
from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPen
from PySide6.QtWidgets import QWidget

from stagebox.core.stage import compute_plot, plot_boxes
from stagebox.ui.theme import THEMES, T

if TYPE_CHECKING:
    from stagebox.core.state import State


def render_plot_image(st: "State", w: int = 1400, h: int = 820, light: bool = True) -> QImage:
    """The stage plot as a picture (for PDFs / printing), drawn with print-friendly light colours."""
    mode = "Stage positions" if any(r.get("pos") for r in st.inputs if r["name"]) else \
        ("Location" if any(r["location"] for r in st.inputs if r["name"]) else "Instrument group")
    saved = dict(T)
    try:
        if light and T.get("mode") != "light":
            T.update(THEMES["GitHub Light"])
        groups, mem = compute_plot(st, mode, True, T)
        v = StagePlotView()
        v.editable = False
        v.resize(w, h)
        v.set_data(st.show_name, groups, *plot_boxes(st, mem, T))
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
