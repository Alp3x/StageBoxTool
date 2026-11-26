"""TODO"""
from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import QEvent, Qt, QTimer
from PySide6.QtWidgets import (
    QDialog,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QVBoxLayout,
)

from stagebox.export.html import _patch
from stagebox.ui.nav import TAB_NAMES

if TYPE_CHECKING:
    from stagebox.ui.main_window import MainWindow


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
