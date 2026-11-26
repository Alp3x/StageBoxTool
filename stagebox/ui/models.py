"""Qt table models for channels, overview, acts and changeovers."""
from __future__ import annotations

import re
from typing import TYPE_CHECKING

from PySide6.QtCore import QAbstractTableModel, QModelIndex, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QFontDatabase, QIcon, QPainter, QPixmap

from stagebox.core.changeover import schedule_analysis
from stagebox.core.constants import (
    ACTION_INFO,
    IN_COLS,
    NO_BOX,
    OUT_COLS,
)
from stagebox.core.textinput import apply_text
from stagebox.ui.i18n import tr
from stagebox.ui.theme import T, box_color

if TYPE_CHECKING:
    from stagebox.core.state import State
    from stagebox.doc.document import Doc


_DOTS: dict = {}


def dot_icon(color: str, size: int = 7) -> QIcon:
    """Small filled circle: the only place a stage box's colour shows in the tables. Drawn inside a 16 px
    transparent square so the view's icon size doesn't blow it up."""
    ic = _DOTS.get((color, size))
    if ic is None:
        pm = QPixmap(32, 32)
        pm.setDevicePixelRatio(2)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(color))
        off = (16 - size) / 2
        p.drawEllipse(QRectF(off, off, size, size))
        p.end()
        ic = _DOTS[(color, size)] = QIcon(pm)
    return ic


def problem_brush(lvl: str) -> QBrush:
    c = QColor(T["red"] if lvl == "error" else T["yellow"])
    c.setAlpha(34)
    return QBrush(c)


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
                return tr(self.cols[section][1])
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
            lvl = self.doc.problem_map.get((self.kind, i))
            if key == "ch":
                return self.brush(T["red"] if lvl == "error" else T["yellow"] if lvl else T["dim"])
            if key in ("note", "gear", "group"):
                return self.brush(T["dim"])
            if key == "dir":
                d = self._dir(r)
                bad = d and d != ("IN" if self.kind == "in" else "OUT")
                return self.brush(T["red"] if bad else (T["dim"] if d == "IN" else T["accent2"]))
            if key in ("box", "socket") and r.get("direct"):
                return self.brush(T["dim"])
            if key in ("box", "socket", "type") and not self.data(index, Qt.ItemDataRole.EditRole):
                return self.brush(T["dim"])
            return None
        if role == Qt.ItemDataRole.DecorationRole and key == "box" and r["box"] != NO_BOX and not r.get("direct"):
            return dot_icon(box_color(r["box"]))
        if role == Qt.ItemDataRole.BackgroundRole:
            lvl = self.doc.problem_map.get((self.kind, i))
            return problem_brush(lvl) if lvl else None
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

    def set_texts(self, items: list, label: str) -> int:
        """items = [(row, col, text)]. Returns how many cells were rejected."""
        rejected = [0]

        def mut(s: State) -> None:
            for r, c, text in items:
                key = self.key(c)
                if key in ("ch", "dir") or r >= len(self.rows()):
                    continue
                if not apply_text(s, self.kind, r, key, text):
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
            return tr(self.COLS[section][1])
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
                return f"{r['box']} {r['socket']:02d}" if patched else "—"
            return r[key]
        if role == Qt.ItemDataRole.ForegroundRole:
            lvl = self.doc.problem_map.get((self.kind, i))
            if key == "ch":
                return ChannelModel.brush(T["red"] if lvl == "error" else T["yellow"] if lvl else T["dim"])
            if key == "location":
                return ChannelModel.brush(T["dim"])
            if key == "patch":
                if not patched:
                    return ChannelModel.brush(T["dim"])
                want = "IN" if self.kind == "in" else "OUT"
                bad = self.doc.state.mode(r["box"], r["socket"]) != want
                return ChannelModel.brush(T["red"]) if bad else None
            return None
        if role == Qt.ItemDataRole.DecorationRole and key == "patch" and patched:
            return dot_icon(box_color(r["box"]))
        if role == Qt.ItemDataRole.BackgroundRole:
            lvl = self.doc.problem_map.get((self.kind, i))
            return problem_brush(lvl) if lvl else None
        if role == Qt.ItemDataRole.TextAlignmentRole:
            return int(Qt.AlignmentFlag.AlignCenter if key == "ch" else Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        if role == Qt.ItemDataRole.FontRole and key == "ch":
            return self._mono
        return None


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
            return tr(self.COLS[s])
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


class ChangeModel(QAbstractTableModel):
    COLS = ["Done", "Box", "Socket", "Action", "Switch", "Note", "Was (previous act)", "Now (this act)"]

    def __init__(self) -> None:
        super().__init__()
        self.rows: list = []
        self.done: set = set()
        self.on_toggle = None          # callback(key "A:3", done) when the Done box is clicked
        self._mono = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)

    def set_rows(self, rows: list, done: set | None = None) -> None:
        self.beginResetModel()
        self.rows = rows
        self.done = set(done or ())
        self.endResetModel()

    @staticmethod
    def key(r: dict) -> str:
        return f"{r['box']}:{r['socket']}"

    def flags(self, index):
        f = super().flags(index)
        return f | Qt.ItemFlag.ItemIsUserCheckable if index.column() == 0 and self.on_toggle else f

    def setData(self, index, value, role=Qt.ItemDataRole.EditRole) -> bool:
        if index.column() == 0 and role == Qt.ItemDataRole.CheckStateRole and self.on_toggle:
            self.on_toggle(self.key(self.rows[index.row()]), Qt.CheckState(value) == Qt.CheckState.Checked)
            return True
        return False

    def rowCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self.COLS)

    def headerData(self, s, o, role=Qt.ItemDataRole.DisplayRole):
        if o == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return tr(self.COLS[s])
        return None

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        r = self.rows[index.row()]
        if index.column() == 0:
            if role == Qt.ItemDataRole.CheckStateRole:
                return Qt.CheckState.Checked if self.key(r) in self.done else Qt.CheckState.Unchecked
            return None
        c = index.column() - 1
        if role == Qt.ItemDataRole.ForegroundRole and self.key(r) in self.done:
            return QBrush(QColor(T["dim"]))
        if role == Qt.ItemDataRole.DisplayRole:
            return [r["box"], f"S{r['socket']:02d}", ACTION_INFO[r["action"]][0], r["switch"] or "",
                    r["note"], r["from"] or "—", r["to"] or "—"][c]
        if role == Qt.ItemDataRole.ForegroundRole:
            if c == 2:
                return QBrush(QColor(T[ACTION_INFO[r["action"]][1]]))
            if c == 3 and r["switch"]:
                return QBrush(QColor(T["yellow"]))
            if c in (1, 4):
                return QBrush(QColor(T["dim"]))
            if c in (5, 6) and r["kind"] == "out":
                return QBrush(QColor(T["accent2"]))
        if role == Qt.ItemDataRole.DecorationRole and c == 0:
            return dot_icon(box_color(r["box"]))
        if role == Qt.ItemDataRole.FontRole and c == 2:
            f = QFont()
            f.setBold(True)
            return f
        if role == Qt.ItemDataRole.TextAlignmentRole and c in (1, 2):
            return int(Qt.AlignmentFlag.AlignCenter)
        return None
