"""TODO"""
from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import QEvent, Qt
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QPushButton,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from stagebox.core.constants import NO_BOX
from stagebox.core.state import tag_of
from stagebox.export.html import box_route
from stagebox.ui.dialogs.boxlink import BoxLinkDialog
from stagebox.ui.pages.base import Page
from stagebox.ui.theme import T, box_color, mix, set_css
from stagebox.ui.widgets import CardGrid

if TYPE_CHECKING:
    from stagebox.core.state import State
    from stagebox.ui.main_window import MainWindow


class BoxCard(QFrame):
    def __init__(self, win: "MainWindow", box: str, n_sockets: int, fixed: int) -> None:
        super().__init__()
        self.win, self.box, self.clr = win, box, box_color(box)
        self.n_sockets, self.fixed = n_sockets, fixed
        self.setObjectName("Card")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 8)
        lay.setSpacing(0)

        head = QFrame()
        hl = QHBoxLayout(head)
        hl.setContentsMargins(12, 8, 6, 4)
        dot = QLabel("●")
        dot.setStyleSheet(f"color:{self.clr};font-size:11pt;")
        hl.addWidget(dot)
        self.name = QLineEdit()
        self.name.setObjectName("BoxName")
        self.name.editingFinished.connect(self._rename)
        letter = self.letter = QLabel(box)
        letter.setObjectName("Dim")
        menu_btn = QToolButton()
        menu_btn.setText("⋯")
        menu_btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        m = QMenu(menu_btn)
        m.addAction("Fill free sockets with unpatched named channels", self._fill)
        m.addAction("Unpatch everything in this box", self._clear)
        m.addAction("Set switchable sockets back to IN", self._reset_modes)
        m.addSeparator()
        m.addAction("Connection (sub-box, digital link)…", lambda: BoxLinkDialog(self.win, self.box).exec())
        menu_btn.setMenu(m)
        hl.addWidget(self.name, 1)
        hl.addWidget(letter)
        hl.addWidget(menu_btn)
        lay.addWidget(head)

        self.usage = QLabel("")
        self.usage.setObjectName("Dim")
        self.usage.setContentsMargins(14, 0, 12, 6)
        lay.addWidget(self.usage)

        self.badges, self.modes, self.slots = {}, {}, {}
        for s in range(1, n_sockets + 1):
            row = QWidget()
            rl = QHBoxLayout(row)
            rl.setContentsMargins(10, 1, 8, 1)
            rl.setSpacing(6)
            badge = QLabel(f"{s:02d}")
            badge.setFixedWidth(26)
            badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
            if s > fixed:
                mode = QPushButton()
                mode.setCursor(Qt.CursorShape.PointingHandCursor)
                mode.setToolTip("Click to switch this socket between IN and OUT")
                mode.clicked.connect(lambda _c=False, n=s: win.toggle_mode(self.box, n))
            else:
                mode = QLabel("IN")
            mode.setFixedWidth(44)
            slot = QPushButton()
            slot.setCursor(Qt.CursorShape.PointingHandCursor)
            slot.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            slot.setFixedHeight(28)
            slot.clicked.connect(lambda _c=False, n=s: win.socket_clicked(self.box, n))
            slot.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            slot.customContextMenuRequested.connect(
                lambda p, n=s, b=slot: win.socket_menu(self.box, n, b.mapToGlobal(p)))
            rl.addWidget(badge)
            rl.addWidget(mode)
            rl.addWidget(slot, 1)
            lay.addWidget(row)
            self.badges[s], self.modes[s], self.slots[s] = badge, mode, slot

    def _rename(self) -> None:
        new = self.name.text().strip() or f"Box {self.box}"
        if new != self.win.doc.state.boxes[self.box]["name"]:
            self.win.doc.edit("rename box", lambda s: s.boxes[self.box].__setitem__("name", new))

    def _fill(self) -> None:
        def mut(s: State) -> None:
            used = dict(s.used_map())
            for kind in ("in", "out"):
                todo = [i for i, r in enumerate(s.rows(kind))
                        if r["name"] and (r["box"] == NO_BOX or r["socket"] == 0)]
                for sock in range(1, s.n_sockets + 1):
                    if todo and s.socket_free(kind, self.box, sock, used):
                        i = todo.pop(0)
                        s.patch(kind, i, self.box, sock)
                        used[(self.box, sock)] = (kind, i)
        self.win.doc.edit("fill box", mut)

    def _clear(self) -> None:
        def mut(s: State) -> None:
            for kind in ("in", "out"):
                for i, r in enumerate(s.rows(kind)):
                    if r["box"] == self.box:
                        s.unpatch(kind, i)
        self.win.doc.edit("unpatch box", mut)

    def _reset_modes(self) -> None:
        def mut(s: State) -> None:
            for sock in range(s.fixed_in + 1, s.n_sockets + 1):
                if s.mode(self.box, sock) == "OUT":
                    s.toggle_mode(self.box, sock)
        self.win.doc.edit("reset sockets", mut)

    def refresh(self, st: State, used: dict) -> None:
        b = self.box
        self.letter.setVisible(st.boxes[b]["name"] != f"Box {b}")
        if not self.name.hasFocus() and self.name.text() != st.boxes[b]["name"]:
            self.name.setText(st.boxes[b]["name"])
        n_used = fi = fo = 0
        for s in range(1, self.n_sockets + 1):
            mode = st.mode(b, s)
            clr = T["dim"] if mode == "IN" else T["accent2"]
            set_css(self.badges[s], f"color:{T['dim']};font-family:monospace;font-size:8.5pt;")
            w = self.modes[s]
            if s > self.fixed:
                w.setText(mode)
                set_css(w, f"QPushButton{{background:transparent;color:{clr};border:1px solid {T['border']};"
                           f"border-radius:5px;font-size:7.5pt;font-weight:600;padding:2px 0;}}"
                           f"QPushButton:hover{{border-color:{T['text']};color:{T['text']};}}")
            else:
                set_css(w, f"color:{T['dim']};font-size:7.5pt;font-weight:600;")
                w.setAlignment(Qt.AlignmentFlag.AlignCenter)
            owner = used.get((b, s))
            slot = self.slots[s]
            base = ("QPushButton{{text-align:left;padding:2px 8px;background:transparent;border:none;"
                    "border-radius:5px;color:{c};{x}}}QPushButton:hover{{background:" + T["surface2"] + ";}}")
            if owner:
                kind, i = owner
                r = st.rows(kind)[i]
                n_used += 1
                port = st.console_port(kind, i)
                slot.setText(f"{tag_of(kind)}{i + 1:02d}  {r['name'] or '(unnamed)'}" + (f"   → {port}" if port else ""))
                slot.setToolTip("\n".join(x for x in (r["name"], r["location"], r["note"]) if x) or "Patched")
                set_css(slot, base.format(c=T["text"] if kind == "in" else T["accent2"], x=""))
            elif st.is_spare(b, s):
                slot.setText("spare")
                slot.setToolTip("Reserved as a spare. Right-click to free it. Auto-patch skips spares.")
                set_css(slot, base.format(c=T["yellow"], x="font-style:italic;"))
            else:
                if mode == "IN":
                    fi += 1
                else:
                    fo += 1
                slot.setText("free")
                slot.setToolTip("Click to patch a channel to this socket · right-click to mark spare")
                set_css(slot, base.format(c=mix(T["dim"], T["surface"], 0.45), x=""))
        n_spare = len(st.boxes[b].get("spare", []))
        self.usage.setText(f"{n_used}/{self.n_sockets} used  ·  {fi} IN free  ·  {fo} OUT free"
                           + (f"  ·  {n_spare} spare" if n_spare else "") + box_route(st, b))


class BoxesPage(Page):
    def __init__(self, win: "MainWindow") -> None:
        super().__init__()
        self.win = win
        outer = QVBoxLayout(self)
        outer.setContentsMargins(22, 18, 22, 8)
        top = QHBoxLayout()
        title = QLabel("Stage Boxes")
        title.setObjectName("PageTitle")
        self.hint = QLabel("")
        self.hint.setObjectName("Dim")
        top.addWidget(title)
        top.addSpacing(10)
        top.addWidget(self.hint)
        top.addStretch(1)
        outer.addLayout(top)
        self.cg = CardGrid(self, 300, 4)
        outer.addWidget(self.cg.scroll, 1)
        self._sig = None

    def eventFilter(self, obj, ev) -> bool:
        if obj is self.cg.scroll.viewport() and ev.type() == QEvent.Type.Resize:
            self.cg.on_resize(ev.size().width())
        return super().eventFilter(obj, ev)

    def refresh(self) -> None:
        st = self.win.doc.state
        sig = (tuple(st.box_ids), st.n_sockets, st.fixed_in)
        if sig != self._sig:
            self._sig = sig
            self.cg.set_cards([BoxCard(self.win, b, st.n_sockets, st.fixed_in) for b in st.box_ids])
            f, n = st.fixed_in, st.n_sockets
            self.hint.setText(f"Sockets 1-{f} are fixed inputs · sockets {f + 1}-{n} can be switched IN / OUT · "
                              "click a socket to patch" if f < n else
                              f"All {n} sockets are fixed inputs · click a socket to patch")
        used = st.used_map()
        for c in self.cg.cards:
            c.refresh(st, used)
