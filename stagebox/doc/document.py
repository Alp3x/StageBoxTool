"""The open show: acts, event info, undo stack, lock and activity log."""
from __future__ import annotations

import time
from copy import deepcopy

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QUndoStack

from stagebox.core.constants import MAX_ACTS, MAX_SNAPSHOTS, NO_BOX
from stagebox.core.event import Act, default_event, parse_project
from stagebox.core.similarity import Similarity
from stagebox.core.state import State
from stagebox.core.timeutil import fmt_date, fmt_hm, parse_hm, today_iso
from stagebox.doc.commands import MetaCommand, StateCommand
from stagebox.version import APP_VERSION, FILE_FORMAT, FILE_VERSION

UNDO_LIMIT = 300          # steps kept; each holds two snapshots of a patch


class Doc(QObject):
    changed = Signal()
    dirtyChanged = Signal()
    lockChanged = Signal()
    blocked = Signal()
    activityAdded = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.ev = default_event()
        self.days = [{"date": today_iso(), "label": ""}]
        self.acts = [Act()]
        self.cur = 0
        self.path: str | None = None
        self.stack = QUndoStack(self)
        self.stack.setUndoLimit(UNDO_LIMIT)
        self.stack.cleanChanged.connect(self._on_clean_changed)
        self.issues: list = []
        self.problem_map: dict = {}
        self.rev = 0
        self.locked = False
        self.activity: list = []          # [(timestamp, who, text)]
        self.revisions: list = []         # festival-wide revision history
        self._sim = None
        self._recompute()

    # ---- current act ----
    @property
    def act(self) -> Act:
        return self.acts[self.cur]

    @property
    def state(self) -> "State":
        return self.acts[self.cur].state

    @property
    def snapshots(self) -> list:
        return self.act.snapshots

    def act_by_id(self, aid) -> Act | None:
        return next((a for a in self.acts if a.id == aid), None)

    def sorted_acts(self) -> list:
        return sorted(self.acts, key=lambda a: (a.day, parse_hm(a.start), a.stage, a.name.lower()))

    def select_act(self, ident) -> None:
        idx = ident if isinstance(ident, int) else next((i for i, a in enumerate(self.acts) if a.id == ident), -1)
        if 0 <= idx < len(self.acts) and idx != self.cur:
            self.cur = idx
            self.notify()

    def day_label(self, i: int) -> str:
        d = self.days[min(max(i, 0), len(self.days) - 1)]
        return fmt_date(d["date"]) + (f" · {d['label']}" if d["label"] else "")

    def similarity(self) -> "Similarity":
        key = self.ev.get("aliases", "")
        if self._sim is None or self._sim.key != key:
            self._sim = Similarity(key)
        return self._sim

    def _on_clean_changed(self, _clean: bool) -> None:
        self.dirtyChanged.emit()

    @property
    def dirty(self) -> bool:
        return not self.stack.isClean()

    def mark_dirty(self) -> None:
        self.stack.resetClean()
        self.dirtyChanged.emit()

    def _recompute(self) -> None:
        self.issues = self.state.issues()
        pm: dict = {}
        for lvl, kind, i, _t in self.issues:
            if pm.get((kind, i)) != "error":
                pm[(kind, i)] = lvl
        self.problem_map = pm

    def notify(self) -> None:
        self.rev += 1
        self._recompute()
        self.changed.emit()

    # ---- lock / activity log ----
    def set_locked(self, value: bool) -> None:
        if value != self.locked:
            self.locked = value
            self.log("Host", "locked the patch" if value else "unlocked the patch")
            self.lockChanged.emit()

    def log(self, who: str, text: str) -> None:
        self.activity.append((time.time(), who, text))
        del self.activity[:-1000]
        self.activityAdded.emit()

    # ---- editing one act's patch ----
    def edit(self, text: str, mutator, merge=None, who: str = "Host", log: bool = True, act_id: str | None = None) -> bool:
        if self.locked:
            self.blocked.emit()
            return False
        act = self.act_by_id(act_id) if act_id else self.act
        if act is None:
            return False
        st = act.state
        before = st.snapshot()
        mutator(st)
        st.invalidate()
        after = st.snapshot()
        if before == after:
            return False
        mid = (hash((act.id, merge)) & 0x7FFFFFFF) if merge is not None else -1
        self.stack.push(StateCommand(self, act.id, before, after, text, mid))
        if log:
            self.log(who, text[:1].upper() + text[1:])
        self.notify()
        return True

    def restore_act(self, act_id: str, snap: dict) -> None:
        act = self.act_by_id(act_id)
        if act is None:
            return
        act.state.restore(snap)
        self.cur = self.acts.index(act)
        self.notify()

    def restore(self, snap: dict) -> None:
        self.restore_act(self.act.id, snap)

    # ---- editing the project (event info, days, schedule, acts) ----
    def meta_snapshot(self, patches: bool = False) -> dict:
        """Event, days and act metadata. patches=True also captures every act's patch, for project-wide
        edits that change patches (pinned channels, show setup)."""
        snap = {"event": deepcopy(self.ev), "days": [dict(d) for d in self.days],
                "acts": [(a, a.meta()) for a in self.acts], "cur": self.act.id}
        if patches:
            snap["patches"] = {a.id: a.state.snapshot() for a in self.acts}
        return snap

    def restore_meta(self, snap: dict) -> None:
        self.ev = deepcopy(snap["event"])
        self.days = [dict(d) for d in snap["days"]]
        self.acts = [a for a, _m in snap["acts"]]
        for a, m in snap["acts"]:
            a.set_meta(m)
        for a in self.acts:
            if a.id in snap.get("patches", {}):
                a.state.restore(snap["patches"][a.id])
        self.cur = next((i for i, a in enumerate(self.acts) if a.id == snap["cur"]), min(self.cur, len(self.acts) - 1))
        self.notify()

    def edit_project(self, text: str, mutator, merge=None, who: str = "Host", log: bool = True,
                     patches: bool = False) -> bool:
        if self.locked:
            self.blocked.emit()
            return False
        before = self.meta_snapshot(patches)
        mutator(self)
        for a in self.acts:
            a.state.invalidate()
        after = self.meta_snapshot(patches)
        if before == after:
            return False
        mid = (hash(("meta", merge)) & 0x7FFFFFFF) if merge is not None else -1
        self.stack.push(MetaCommand(self, before, after, text, mid))
        if log:
            self.log(who, text[:1].upper() + text[1:])
        self.notify()
        return True

    def add_act(self, fields: dict, state: "State | None" = None) -> str | None:
        if len(self.acts) >= MAX_ACTS:
            return None
        new = Act(state=state if state is not None else State(self.state.cfg))
        new.state.show_name = "New act"
        new.set_meta(fields)
        self.edit_project(f"add act “{new.name}”", lambda d: d.acts.append(new))
        return new.id if new in self.acts else None

    def update_act(self, aid: str, fields: dict, merge=None, text: str | None = None) -> bool:
        a = self.act_by_id(aid)
        if a is None:
            return False
        return self.edit_project(text or f"edit act “{a.name}”", lambda d: a.set_meta(fields), merge)

    def duplicate_act(self, aid: str) -> str | None:
        a = self.act_by_id(aid)
        if a is None or len(self.acts) >= MAX_ACTS:
            return None
        st = State()
        st.restore(a.state.snapshot())
        new = Act(state=st)
        new.set_meta(a.meta())
        new.state.show_name = f"{a.name} (copy)"
        s, e = a.span()
        new.start, new.end = fmt_hm(e + 30), fmt_hm(e + 30 + (e - s))
        self.edit_project(f"duplicate act “{a.name}”", lambda d: d.acts.insert(d.acts.index(a) + 1, new))
        return new.id

    def delete_act(self, aid: str) -> bool:
        a = self.act_by_id(aid)
        if a is None or len(self.acts) <= 1:
            return False
        return self.edit_project(f"delete act “{a.name}”", lambda d: d.acts.remove(a))

    # ---- files ----
    def file_data(self) -> dict:
        return {"format": FILE_FORMAT, "version": FILE_VERSION, "app_version": APP_VERSION, "event": self.ev, "days": self.days,
                "current": self.act.id, "acts": [a.to_json() for a in self.acts], "revisions": self.revisions}

    def load(self, data: dict, path: str | None, dirty: bool = False) -> None:
        self.ev, self.days, self.acts, cur_id = parse_project(data)
        self.cur = next((i for i, a in enumerate(self.acts) if a.id == cur_id), 0)
        raw = data.get("revisions") if isinstance(data, dict) else None
        self.revisions = [r for r in (raw or []) if isinstance(r, dict) and isinstance(r.get("data"), dict)][:MAX_SNAPSHOTS]
        self.activity.clear()
        self.path = path
        self.stack.clear()
        if dirty:
            self.stack.resetClean()
        else:
            self.stack.setClean()
        self.notify()
        self.dirtyChanged.emit()
        self.activityAdded.emit()

    def new(self, cfg: dict | None = None) -> None:
        a = Act(state=State(cfg))
        self.load({"acts": [a.to_json()], "event": default_event(), "days": [{"date": today_iso(), "label": ""}],
                   "current": a.id}, None)

    def mark_saved(self, path: str) -> None:
        self.path = path
        self.stack.setClean()
        self.dirtyChanged.emit()

    # ---- snapshots (of the current act's patch) ----
    def add_snapshot(self, name: str) -> None:
        self.snapshots.insert(0, {"name": name, "time": time.strftime("%Y-%m-%d %H:%M:%S"),
                                  "data": deepcopy(self.state.to_json())})
        del self.snapshots[MAX_SNAPSHOTS:]
        self.mark_dirty()
        self.log("Host", f"saved snapshot “{name}”")

    def delete_snapshot(self, index: int) -> None:
        if 0 <= index < len(self.snapshots):
            self.snapshots.pop(index)
            self.mark_dirty()

    def snapshot_state(self, index: int) -> "State":
        st = State()
        st.load_json(self.snapshots[index]["data"])
        return st

    # ---- festival-wide revision history ----
    def add_revision(self, name: str) -> None:
        data = {k: v for k, v in self.file_data().items() if k != "revisions"}
        self.revisions.insert(0, {"name": name, "time": time.strftime("%Y-%m-%d %H:%M:%S"), "data": data})
        del self.revisions[MAX_SNAPSHOTS:]
        self.mark_dirty()
        self.log("Host", f"saved revision “{name}”")

    def delete_revision(self, index: int) -> None:
        if 0 <= index < len(self.revisions):
            self.revisions.pop(index)
            self.mark_dirty()

    def restore_revision(self, index: int) -> None:
        if not 0 <= index < len(self.revisions):
            return
        self.add_revision("Before restore")
        data = deepcopy(self.revisions[index]["data"])
        revs = self.revisions
        self.load(data, self.path, dirty=True)
        self.revisions = revs

    # ---- pins: channels locked to the same socket across every act ----
    def apply_pins(self) -> int:
        pins = self.ev.get("pins") or []
        if not pins:
            return 0

        def mut_project(d: "Doc") -> None:
            for a in d.acts:
                st = a.state
                for pin in pins:
                    if pin["box"] not in st.boxes or not 1 <= pin["socket"] <= st.n_sockets:
                        continue
                    kind = pin["kind"]
                    want = "IN" if kind == "in" else "OUT"
                    bx, sk = pin["box"], pin["socket"]
                    if sk > st.fixed_in and st.mode(bx, sk) != want:
                        st.boxes[bx]["socket_mode"][sk - 1] = want
                    # free whoever holds the socket
                    owner = st.used_map().get((bx, sk))
                    if owner and owner[0] == kind:
                        st.rows(kind)[owner[1]]["box"], st.rows(kind)[owner[1]]["socket"] = NO_BOX, 0
                    # find a channel with the pinned name, else first empty, and patch it
                    idx = next((i for i, r in enumerate(st.rows(kind))
                                if r["name"].strip().lower() == pin["name"].strip().lower()), None)
                    if idx is None:
                        idx = next((i for i, r in enumerate(st.rows(kind)) if not r["name"]
                                    and r["box"] == NO_BOX), None)
                    if idx is not None:
                        r = st.rows(kind)[idx]
                        if not r["name"]:
                            r["name"] = pin["name"]
                        r["box"], r["socket"] = bx, sk
                st.invalidate()
        self.edit_project("apply pinned channels", mut_project, patches=True)
        return len(pins)
