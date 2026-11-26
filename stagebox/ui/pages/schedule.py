"""TODO"""
from __future__ import annotations

from datetime import date
from typing import TYPE_CHECKING

from PySide6.QtCore import QPoint, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSplitter,
    QTableView,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from stagebox.core.changeover import schedule_analysis, schedule_problems
from stagebox.core.constants import BOX_COLORS
from stagebox.core.event import stage_color
from stagebox.core.timeutil import fmt_hm, valid_iso
from stagebox.ui.dialogs.act import ActDialog
from stagebox.ui.models import ActTableModel
from stagebox.ui.nav import PAGE_CHANGE, PAGE_OVERVIEW
from stagebox.ui.pages.base import Page
from stagebox.ui.theme import T

if TYPE_CHECKING:
    from stagebox.core.event import Act
    from stagebox.ui.main_window import MainWindow


def act_color(index: int) -> str:
    return BOX_COLORS[index % len(BOX_COLORS)]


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
            p.fillRect(0, y, self.width(), self.LANE, QColor(T["bg"]))
            p.setPen(QPen(QColor(T["border"]), 1))
            p.drawLine(0, y + self.LANE - 1, self.width(), y + self.LANE - 1)
            p.setPen(QColor(T["dim"]))
            f = p.font()
            f.setBold(False)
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
            if it["status"] == "Cancelled":
                col = QColor(T["dim"])
            fill = QColor(col)
            fill.setAlpha(46 if it["status"] != "Tentative" else 26)
            p.setBrush(fill)
            pen = QPen(QColor(T["text"]), 1.5) if it["id"] == self.sel else QPen(QColor(T["red"]), 1.5) if it["conflict"] \
                else QPen(Qt.PenStyle.NoPen)
            if it["id"] == self.current and it["id"] != self.sel:
                pen = QPen(QColor(T["dim"]), 1, Qt.PenStyle.DashLine)
            p.setPen(pen)
            p.drawRoundedRect(r, 6, 6)
            p.fillRect(QRectF(r.left(), r.top() + 4, 3, r.height() - 8), col)          # stage colour as an edge
            p.setPen(QColor(T["text"]))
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
            p.setPen(QColor(T["dim"]))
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
            col = QColor(T["dim"] if g["min"] >= g["need"] else T["red"])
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
