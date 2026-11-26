"""The Inspector side panel."""
from __future__ import annotations

import html
from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QCompleter,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from stagebox.core.changeover import analyse_changeover
from stagebox.core.constants import GEAR_HINTS, LOC_HINTS, NO_BOX, PLOT_GROUPS
from stagebox.logs import log
from stagebox.ui.nav import PAGE_CHANGE, PAGE_PLOT
from stagebox.ui.theme import T

if TYPE_CHECKING:
    from stagebox.core.state import State
    from stagebox.ui.main_window import MainWindow


class Inspector(QFrame):
    """Right-hand panel. A channel selected in Inputs / Outputs: everything about it, editable.
    Nothing selected: a summary of the act (patch progress, problems, next changeover)."""

    def __init__(self, win: "MainWindow") -> None:
        super().__init__()
        self.win = win
        self.setObjectName("Inspector")
        self.setMinimumWidth(290)
        self.setMaximumWidth(360)
        self.kind, self.row = None, -1
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(8)
        self.head = QLabel("")
        self.head.setObjectName("InspHead")
        self.head.setWordWrap(True)
        self.sub = QLabel("")
        self.sub.setObjectName("Dim")
        self.sub.setWordWrap(True)
        lay.addWidget(self.head)
        lay.addWidget(self.sub)
        # --- channel editor ---
        self.edit = QWidget()
        form = QFormLayout(self.edit)
        form.setContentsMargins(0, 6, 0, 0)
        form.setVerticalSpacing(7)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        self.f = {}
        for key, label in (("name", "Name"), ("gear", "Mic / DI"), ("group", "Group"), ("location", "Location"),
                           ("player", "Musician"), ("note", "Note")):
            e = QLineEdit()
            e.setObjectName("InspField")
            e.editingFinished.connect(lambda k=key: self._commit(k))
            if key in ("gear", "group", "location"):
                comp = QCompleter({"gear": GEAR_HINTS, "group": PLOT_GROUPS, "location": LOC_HINTS}[key], e)
                comp.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
                e.setCompleter(comp)
            self.f[key] = e
            form.addRow(label, e)
        prow = QHBoxLayout()
        self.box = QComboBox()
        self.box.activated.connect(lambda _i: self._commit_patch())
        self.sock = QSpinBox()
        self.sock.setPrefix("S")
        self.sock.setRange(0, 99)
        self.sock.setSpecialValueText("—")
        self.sock.editingFinished.connect(self._commit_patch)
        prow.addWidget(self.box, 2)
        prow.addWidget(self.sock, 1)
        form.addRow("Patch", prow)
        self.where = QLabel("")
        self.where.setObjectName("Dim")
        self.where.setWordWrap(True)
        form.addRow("", self.where)
        lc = QHBoxLayout()
        self.lc = {}
        for st, text in (("ok", "✓ OK"), ("bad", "✗ Problem"), ("", "Clear")):
            b = QPushButton(text)
            b.setObjectName("Chip")
            b.setCheckable(st != "")
            b.clicked.connect(lambda _c=False, s=st: self._linecheck(s))
            self.lc[st] = b
            lc.addWidget(b)
        form.addRow("Line check", lc)
        lay.addWidget(self.edit)
        self.actions = QWidget()
        al = QGridLayout(self.actions)
        al.setContentsMargins(0, 8, 0, 0)
        al.setSpacing(6)
        for k, (text, fn, tip) in enumerate((
                ("⌖  Patch to nearest box", self._autopatch, "Re-patch this channel by its stage position"),
                ("Unpatch", self._unpatch, "Remove this channel's patch"),
                ("Show on stage plot", lambda: self.win.show_page(PAGE_PLOT), "Open the Stage plot"))):
            b = QPushButton(text)
            b.setToolTip(tip)
            b.clicked.connect(fn)
            if k == 0:
                b.setObjectName("Primary")
                al.addWidget(b, 0, 0, 1, 2)
            else:
                al.addWidget(b, 1, k - 1)
        lay.addWidget(self.actions)
        # --- act summary ---
        self.rename = QWidget()
        rl_ = QHBoxLayout(self.rename)
        rl_.setContentsMargins(0, 4, 0, 4)
        lbl = QLabel("Act name")
        lbl.setObjectName("Dim")
        rl_.addWidget(lbl)
        if getattr(win, "show_edit", None) is not None:
            win.show_edit.setFixedWidth(16777215)
            rl_.addWidget(win.show_edit, 1)
        lay.addWidget(self.rename)
        self.summary = QLabel("")
        self.summary.setObjectName("InspBody")
        self.summary.setWordWrap(True)
        self.summary.setTextFormat(Qt.TextFormat.RichText)
        self.summary.setOpenExternalLinks(False)
        self.summary.linkActivated.connect(self._link)
        lay.addWidget(self.summary)
        lay.addStretch(1)
        self.hint = QLabel("Tip: Ctrl+K finds any channel, act or command.")
        self.hint.setObjectName("Dim")
        self.hint.setWordWrap(True)
        lay.addWidget(self.hint)
        self.show_channel(None, -1)

    # ---- what to show ----
    def show_channel(self, kind, row: int) -> None:
        self.kind, self.row = kind, row
        self.refresh()

    def refresh(self) -> None:
        st = self.win.doc.state
        rows = st.rows(self.kind) if self.kind else []
        if not self.kind or not 0 <= self.row < len(rows):
            self._summary(st)
            return
        r = rows[self.row]
        self.edit.show()
        self.actions.show()
        self.rename.hide()
        self.summary.hide()
        tag = "IN" if self.kind == "in" else "OUT"
        self.head.setText(f"{tag} {self.row + 1:02d}  ·  {r['name'] or 'empty channel'}")
        grp = r.get("group") or ""
        self.sub.setText(" · ".join(x for x in (grp, r.get("player", ""), st.show_name) if x))
        for k, e in self.f.items():
            if not e.hasFocus():
                e.setText(str(r.get(k, "") or ""))
        self.f["group"].setEnabled(self.kind == "in")
        self.box.blockSignals(True)
        self.box.clear()
        self.box.addItem("Not patched", NO_BOX)
        for b in st.box_ids:
            self.box.addItem(f"Box {b} · {st.boxes[b]['name']}", b)
        self.box.addItem("MON desk (local input)", "MON")
        self.box.addItem("FOH desk (local input)", "FOH")
        cur = r.get("direct") or r["box"]
        self.box.setCurrentIndex(max(0, self.box.findData(cur)))
        self.box.blockSignals(False)
        self.sock.blockSignals(True)
        self.sock.setRange(0, st.n_sockets)
        self.sock.setValue(0 if r.get("direct") else r["socket"])
        self.sock.setEnabled(not r.get("direct") and r["box"] != NO_BOX)
        self.sock.blockSignals(False)
        p = st.row_pos(self.kind, self.row) if r["name"] else None
        info = []
        if p:
            near = st.box_order(p)[0]
            info.append(f"Nearest box: {near}")
            if r["box"] not in (NO_BOX, near) and not r.get("direct"):
                info.append("patched to a box farther away")
        if r["box"] != NO_BOX and r["socket"]:
            info.append(f"{st.mode(r['box'], r['socket'])} socket")
        self.where.setText(" · ".join(info))
        lcv = r.get("lc", "")
        for s_, b in self.lc.items():
            if s_:
                b.setChecked(lcv == s_)
        locked = self.win.doc.locked
        for w_ in list(self.f.values()) + [self.box, self.sock] + list(self.lc.values()):
            w_.setEnabled(not locked and (w_ is not self.f["group"] or self.kind == "in")
                          and (w_ is not self.sock or (not r.get("direct") and r["box"] != NO_BOX)))

    def _summary(self, st: "State") -> None:
        doc = self.win.doc
        self.edit.hide()
        self.actions.hide()
        self.rename.show()
        self.summary.show()
        a = doc.act
        self.head.setText(a.name)
        self.sub.setText(f"{doc.day_label(a.day)} · {a.stage} · {a.start}")
        ni = sum(1 for r in st.inputs if r["name"])
        no = sum(1 for r in st.outputs if r["name"])
        pi = sum(1 for r in st.inputs if r["name"] and (r.get("direct") or (r["box"] != NO_BOX and r["socket"])))
        po = sum(1 for r in st.outputs if r["name"] and (r.get("direct") or (r["box"] != NO_BOX and r["socket"])))
        lc_ok = sum(1 for r in st.inputs + st.outputs if r["name"] and r.get("lc") == "ok")
        lc_bad = sum(1 for r in st.inputs + st.outputs if r["name"] and r.get("lc") == "bad")

        def bar(n, total, color):
            pct = 0 if not total else int(100 * n / total)
            return (f"<table width='100%' cellspacing='0' cellpadding='0' style='margin:2px 0 8px 0'><tr>"
                    f"<td width='{max(pct, 1)}%' style='background:{color};height:3px'></td>"
                    f"<td style='background:{T['surface2']};height:3px'></td></tr></table>")
        d = T["dim"]
        out = [f"<p style='margin:0 0 2px 0'><b>{pi}</b><span style='color:{d}'> / {ni} inputs patched</span></p>",
               f"<p style='margin:0 0 8px 0'><b>{po}</b><span style='color:{d}'> / {no} outputs patched</span></p>"]
        if lc_ok or lc_bad:
            out.append(f"<p><b>Line check</b> &nbsp; <span style='color:{T['green']}'>{lc_ok} ✓</span>"
                       + (f" &nbsp; <span style='color:{T['red']}'>{lc_bad} ✗</span>" if lc_bad else "") + "</p>")
        iss = doc.issues
        if iss:
            out.append(f"<p><b>Problems</b> &nbsp; <a href='issues' style='color:{T['yellow']}'>{len(iss)} — show</a></p>"
                       "<ul style='margin-left:-20px'>")
            for lvl, _kind, _i, text in iss[:4]:
                out.append(f"<li style='color:{T['red'] if lvl == 'error' else T['dim']}'>{html.escape(str(text))[:90]}</li>")
            out.append("</ul>")
        else:
            out.append(f"<p style='color:{T['dim']}'>No problems in this patch</p>")
        # next act on the same stage: how many cables to move
        same = [x for x in doc.sorted_acts() if x.day == a.day and x.stage == a.stage]
        if a in same and same.index(a) + 1 < len(same):
            nxt = same[same.index(a) + 1]
            try:
                co = analyse_changeover(a.state, nxt.state, doc.similarity(), 0.75, doc.ev["co_base"], doc.ev["co_per"])
                out.append(f"<p><b>Next</b> &nbsp; {html.escape(nxt.name)} at {nxt.start}<br>"
                           f"<span style='color:{T['dim']}'>{co['needed']} cable(s) to move · "
                           f"<a href='change' style='color:{T['accent']}'>changeover</a></span></p>")
            except Exception:                                   # noqa: BLE001 - the panel must still draw
                log.exception("next changeover summary")
        rf = sum(1 for r in st.inputs if r["name"] and r.get("direct"))
        if rf:
            out.append(f"<p style='color:{T['dim']}'>{rf} input(s) go straight into a desk</p>")
        out.append(f"<p style='color:{T['dim']}'>Select a channel in Inputs or Outputs to edit it here.</p>")
        self.summary.setText("".join(out))

    def _link(self, href: str) -> None:
        if href == "issues":
            self.win.show_issues()
        elif href == "change":
            self.win.show_page(PAGE_CHANGE)

    # ---- edits (all undoable) ----
    def _ok(self) -> bool:
        st = self.win.doc.state
        return bool(self.kind) and 0 <= self.row < len(st.rows(self.kind)) and self.win._unlocked()

    def _commit(self, key: str) -> None:
        if not self._ok():
            return
        val = self.f[key].text().strip()
        r = self.win.doc.state.rows(self.kind)[self.row]
        if str(r.get(key, "") or "") == val:
            return
        kind, row = self.kind, self.row

        def mut(s_: State) -> None:
            if key in ("name", "gear", "location", "note"):
                s_.set_field(kind, row, key, val)
            else:
                rr = s_.rows(kind)[row]
                if val:
                    rr[key] = val[:40]
                else:
                    rr.pop(key, None)
        self.win.doc.edit(f"edit {key}", mut, merge=f"insp-{kind}-{row}-{key}")

    def _commit_patch(self) -> None:
        if not self._ok():
            return
        kind, row = self.kind, self.row
        b = self.box.currentData()
        s = self.sock.value()
        st = self.win.doc.state

        def mut(s_: State) -> None:
            if b in ("MON", "FOH"):
                s_.patch_direct(kind, row, b)
            elif b == NO_BOX:
                s_.unpatch(kind, row)
            else:
                sock = s
                if not sock or not s_.socket_free(kind, b, sock, me=(kind, row)):
                    sock = next((x for x in range(1, s_.n_sockets + 1) if s_.socket_free(kind, b, x, me=(kind, row))), 0)
                if sock:
                    s_.patch(kind, row, b, sock)
        before = (st.rows(kind)[row]["box"], st.rows(kind)[row]["socket"], st.rows(kind)[row].get("direct"))
        self.win.doc.edit("patch", mut)
        r = self.win.doc.state.rows(kind)[row]
        if b not in ("MON", "FOH", NO_BOX) and (r["box"], r["socket"], r.get("direct")) == before:
            self.win.toast(f"Box {b} has no free {'IN' if kind == 'in' else 'OUT'} socket")
        self.refresh()

    def _unpatch(self) -> None:
        if self._ok():
            k, i = self.kind, self.row
            self.win.doc.edit("unpatch", lambda s_: s_.unpatch(k, i))

    def _autopatch(self) -> None:
        if self._ok():
            k, i = self.kind, self.row
            res = {}

            def mut(s_: State) -> None:
                s_.unpatch(k, i)
                res["r"] = s_.auto_patch(k, [i], switch_sockets=True, desk=True)
            self.win.doc.edit("patch by position", mut)
            if res.get("r", (0, 1))[1]:
                self.win.toast("No free socket for this channel")

    def _linecheck(self, state: str) -> None:
        if not self._ok():
            return
        k, i = self.kind, self.row

        def mut(s_: State) -> None:
            if state:
                s_.rows(k)[i]["lc"] = state
            else:
                s_.rows(k)[i].pop("lc", None)
        self.win.doc.edit("line check", mut, merge="linecheck")
