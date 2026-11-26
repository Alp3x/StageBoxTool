"""TODO"""
from __future__ import annotations

import os
import re
from typing import TYPE_CHECKING

from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QToolButton,
    QVBoxLayout,
)

from stagebox.core.constants import PLOT_MODES
from stagebox.core.stage import compute_plot, plot_boxes
from stagebox.ui.pages.base import Page
from stagebox.ui.plot import StagePlotView
from stagebox.ui.theme import T

if TYPE_CHECKING:
    from stagebox.core.state import State
    from stagebox.ui.main_window import MainWindow


class StagePlotPage(Page):
    def save_image(self) -> None:
        name = re.sub(r"[^\w\- ]", "", self.win.doc.state.show_name).strip().replace(" ", "_") or "stage_plot"
        start = os.path.join(self.win._last_dir(), f"{name}_stage_plot.png")
        path, _f = QFileDialog.getSaveFileName(self, "Save stage plot", start, "PNG image (*.png)")
        if not path:
            return
        if not path.lower().endswith(".png"):
            path += ".png"
        v = self.view
        old = v.size()
        v.resize(1600, 1000)                         # render at a fixed, print-friendly size
        img = QImage(v.size() * 2, QImage.Format.Format_ARGB32)
        img.setDevicePixelRatio(2)
        img.fill(QColor(T["surface"]))
        v.render(img)
        v.resize(old)
        if img.save(path):
            self.win.toast(f"Saved {os.path.basename(path)}")
        else:
            QMessageBox.warning(self, "Save image", f"Could not write {path}")

    def __init__(self, win: "MainWindow") -> None:
        super().__init__()
        self.win = win
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 18, 22, 14)
        top = QHBoxLayout()
        title = QLabel("Stage Plot")
        title.setObjectName("PageTitle")
        self.mode = QComboBox()
        self.mode.addItems(PLOT_MODES)
        self.mode.setToolTip("Stage positions: where each channel sits — read from the rider's plot, "
                             "or wherever you drag it.\nLocation: each channel's Location column.\n"
                             "Instrument group: a standard band layout.\nDragging a box in any view saves positions.")
        self.mode.currentIndexChanged.connect(lambda _i: self.refresh())
        self.show_out = QCheckBox("Show monitors")
        self.show_out.setChecked(True)
        self.show_out.toggled.connect(lambda _b: self.refresh())
        self.show_boxes = QCheckBox("Stage boxes")
        self.show_boxes.setChecked(True)
        self.show_boxes.setToolTip("Show the stage boxes; drag them to where they really sit")
        self.show_boxes.toggled.connect(lambda _b: self.refresh())
        self.hint = QLabel("")
        self.hint.setObjectName("Dim")
        top.addWidget(title)
        top.addSpacing(10)
        top.addWidget(QLabel("Arrange by"))
        top.addWidget(self.mode)
        top.addWidget(self.show_out)
        top.addWidget(self.show_boxes)
        top.addSpacing(8)
        top.addWidget(self.hint, 1)
        b_rider = QPushButton("Import rider…")
        b_rider.setToolTip("Read channels and positions from an artist rider PDF (Ctrl+Shift+I)")
        b_rider.clicked.connect(lambda: self.win.import_rider())
        b_img = QPushButton("Save image…")
        b_img.setToolTip("Save this stage plot as a PNG")
        b_img.clicked.connect(self.save_image)
        self.b_reset = QPushButton("Reset positions")
        self.b_reset.setToolTip("Forget dragged / imported positions for this act (can be undone)")
        self.b_reset.clicked.connect(self.reset_positions)
        b_patch = QToolButton()
        b_patch.setText("Patch by position")
        b_patch.setToolTip("Patch every channel to the nearest stage box with room")
        b_patch.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)
        b_patch.clicked.connect(lambda: self.patch_by_position(False))
        pm = QMenu(b_patch)
        pm.addAction("Patch unpatched channels (keep existing patch)", lambda: self.patch_by_position(False))
        pm.addAction("Re-patch everything by position…", lambda: self.patch_by_position(True))
        pm.addSeparator()
        pm.addAction("Place boxes automatically (keep this layout)", self.place_boxes)
        pm.addAction("Forget box positions (auto-place again)", self.forget_boxes)
        pm.addSeparator()
        self.a_desk = pm.addAction("Monitor desk on stage (channels next to it go straight in)")
        self.a_desk.setCheckable(True)
        self.a_desk.toggled.connect(lambda on: self._desk_opt("on", on))
        self.a_iem = pm.addAction("IEM transmitters at the monitor desk")
        self.a_iem.setCheckable(True)
        self.a_iem.toggled.connect(lambda on: self._desk_opt("iem", on))
        self.a_rf = pm.addAction("Wireless mic receivers at the monitor desk")
        self.a_rf.setCheckable(True)
        self.a_rf.toggled.connect(lambda on: self._desk_opt("rf", on))
        pm.aboutToShow.connect(self._sync_desk_menu)
        b_patch.setMenu(pm)
        top.addWidget(b_patch)
        top.addWidget(self.b_reset)
        top.addWidget(b_rider)
        top.addWidget(b_img)
        lay.addLayout(top)
        self.view = StagePlotView()
        self.view.moved.connect(self._moved)
        self.view.boxMoved.connect(self._box_moved)
        self._members: list = []
        wrap = QScrollArea()
        wrap.setWidgetResizable(True)
        wrap.setObjectName("Card")
        wrap.setWidget(self.view)
        lay.addWidget(wrap, 1)
        self._auto = True

    def reset_positions(self) -> None:
        st = self.win.doc.state
        if not any(r.get("pos") for r in st.inputs + st.outputs):
            self.win.toast("No saved positions in this act")
            return

        def mut(s_: State) -> None:
            for r in s_.inputs + s_.outputs:
                r.pop("pos", None)
        self.win.doc.edit("reset stage positions", mut)
        self.win.toast("Positions cleared · Ctrl+Z to undo")

    def _box_moved(self, letter: str, x: float, y: float) -> None:
        if not self.win._unlocked():
            self.refresh()
            return

        def mut(s_: State) -> None:
            if letter == "MON":
                s_.desk["pos"] = [round(x, 3), round(y, 3)]
            elif letter in s_.boxes:
                s_.boxes[letter]["pos"] = [round(x, 3), round(y, 3)]
        self.win.doc.edit("move monitor desk" if letter == "MON" else f"move box {letter} on stage", mut)

    def _sync_desk_menu(self) -> None:
        d = self.win.doc.state.desk
        for a, k in ((self.a_desk, "on"), (self.a_iem, "iem"), (self.a_rf, "rf")):
            a.blockSignals(True)
            a.setChecked(bool(d.get(k)))
            a.blockSignals(False)

    def _desk_opt(self, key: str, on: bool) -> None:
        if not self.win._unlocked() or bool(self.win.doc.state.desk.get(key)) == on:
            return

        def mut(s_: State) -> None:
            s_.desk[key] = on
        what = {"on": "monitor desk ", "iem": "IEMs at monitor desk ", "rf": "wireless at monitor desk "}[key]
        self.win.doc.edit(what + ("on" if on else "off"), mut)
        self.win.toast("Applies the next time you patch by position")

    def place_boxes(self) -> None:
        """Turn the automatic box layout into saved positions you can then fine-tune by dragging."""
        st = self.win.doc.state
        auto = {b: st.box_pos(b) for b in st.box_ids if st.box_is_auto(b)}
        if not auto:
            self.win.toast("Every box already has a position — use “Forget box positions” to start over")
            return

        def mut(s_: State) -> None:
            for b, p_ in auto.items():
                s_.boxes[b]["pos"] = list(p_)
        self.win.doc.edit("place stage boxes", mut)
        self.win.toast(f"Placed {len(auto)} box(es) — drag any of them to adjust")

    def forget_boxes(self) -> None:
        def mut(s_: State) -> None:
            for b in s_.box_ids:
                s_.boxes[b].pop("pos", None)
        self.win.doc.edit("auto-place stage boxes", mut)

    def patch_by_position(self, everything: bool) -> None:
        if not self.win._unlocked():
            return
        if everything and QMessageBox.question(
                self, "Re-patch by position", "Clear the patch of every named channel in this act and patch them "
                "again to the nearest stage boxes?\n\nYou can undo this with Ctrl+Z.") != QMessageBox.StandardButton.Yes:
            return
        res = {}

        def mut(s_: State) -> None:
            far = 0
            for kind in ("in", "out"):
                rows = [i for i, r in enumerate(s_.rows(kind)) if r["name"]]
                if everything:
                    for i in rows:
                        s_.unpatch(kind, i)
                d, mi = s_.auto_patch(kind, rows, switch_sockets=True, desk=True)
                far += s_.last_far
                res["direct"] = res.get("direct", 0) + s_.last_direct
                res["sw"] = res.get("sw", 0) + s_.last_switched
                res[kind] = (d, mi)
            res["far"] = far
        self.win.doc.edit("patch by stage position", mut)
        done = sum(v[0] for k, v in res.items() if k in ("in", "out"))
        missing = sum(v[1] for k, v in res.items() if k in ("in", "out"))
        msg = f"Patched {done} channel(s) by position"
        if res.get("direct"):
            msg += f" · {res['direct']} straight into a desk (↳ in Note)"
        if res.get("sw"):
            msg += f" · switched {res['sw']} socket(s) IN/OUT"
        if res.get("far"):
            msg += f" · {res['far']} sent to a farther box (marked ⚠ in Note)"
        if missing:
            msg += f" · {missing} had no free socket"
        self.win.toast(msg)

    def _moved(self, idx: int, x: float, y: float) -> None:
        """A box was dropped: it gets the new spot; every other box keeps where it is now."""
        if not (0 <= idx < len(self._members)) or not self.win._unlocked():
            self.refresh()
            return
        boxes = [(g[0], g[1], m) for g, m in zip(self.view.groups, self._members)]

        def mut(s_: State) -> None:
            for k, (bx, by, members) in enumerate(boxes):
                nx, ny = (x, y) if k == idx else (bx, by)
                for kind, i, dy in members:
                    rows = s_.rows(kind)
                    if i < len(rows) and rows[i]["name"] and (k == idx or not rows[i].get("pos")):
                        rows[i]["pos"] = [round(nx, 3), round(min(1.0, max(0.0, ny - dy)), 3)]
        self.win.doc.edit("move on stage plot", mut)
        if self.mode.currentIndex() != 0:
            self.mode.setCurrentIndex(0)                 # positions now exist: show them

    def refresh(self) -> None:
        st = self.win.doc.state
        named = [(i, r) for i, r in enumerate(st.inputs) if r["name"]]
        has_pos = any(r.get("pos") for _, r in named)
        if self._auto:                              # pick a sensible default the first time
            self._auto = False
            self.mode.blockSignals(True)
            self.mode.setCurrentIndex(0 if has_pos else
                                      1 if any(r["location"] for _, r in named) else 2)
            self.mode.blockSignals(False)
        mode = PLOT_MODES[self.mode.currentIndex()]
        hints = {"Stage positions": "Positions from the rider's plot or where you dragged them." if has_pos else
                 "No positions yet — drag boxes to place them, or import a rider with a stage plot.",
                 "Location": "Built from each channel's Location (Stage L, Drums, Center…).",
                 "Instrument group": "A standard layout by instrument group."}
        self.hint.setText(hints[mode])
        self.b_reset.setEnabled(any(r.get("pos") for r in st.inputs + st.outputs))
        self.view.editable = not self.win.doc.locked
        groups, self._members = compute_plot(st, mode, self.show_out.isChecked(), T)
        markers, links = plot_boxes(st, self._members, T) if self.show_boxes.isChecked() else ([], [])
        self.view.set_data(st.show_name, groups, markers, links)
