"""Event details, days, acts and loading a project file."""
from __future__ import annotations

import re
import uuid
import zlib

from stagebox.core.constants import ACT_STATUSES, MAX_ACTS, MAX_SNAPSHOTS, STAGE_PALETTE
from stagebox.core.state import State
from stagebox.core.timeutil import fmt_hm, parse_hm, today_iso, valid_iso


def default_event() -> dict:
    return {"name": "Untitled event", "client": "", "venue": "", "address": "", "producer": "", "contact": "",
            "foh": "", "monitors": "", "loadin": "", "curfew": "", "prepared_by": "", "revision": "1.0",
            "notes": "", "stages": ["Main Stage"], "aliases": "", "co_base": 10, "co_per": 1.0, "logo": "",
            "stage_colors": {}, "pins": [], "inventory": ""}


def stage_color(ev: dict, stage: str) -> str:
    sc = ev.get("stage_colors") or {}
    if stage in sc:
        return sc[stage]
    stages = ev.get("stages") or ["Main Stage"]
    idx = stages.index(stage) if stage in stages else zlib.crc32(stage.encode()) % len(STAGE_PALETTE)
    return STAGE_PALETTE[idx % len(STAGE_PALETTE)]


def normalize_event(raw) -> dict:
    ev = default_event()
    if isinstance(raw, dict):
        for k in ev:
            if k in raw and k not in ("stages", "co_base", "co_per"):
                ev[k] = str(raw[k] or "")[:20000 if k in ("logo", "notes", "aliases", "inventory") else 200]
        stages = [str(x).strip()[:40] for x in (raw.get("stages") or []) if str(x).strip()]
        ev["stages"] = stages[:20] or ["Main Stage"]
        try:
            ev["co_base"] = max(0, min(240, int(float(raw.get("co_base", 10)))))
            ev["co_per"] = max(0.0, min(30.0, float(raw.get("co_per", 1.0))))
        except (TypeError, ValueError):
            pass
        sc = raw.get("stage_colors") if isinstance(raw.get("stage_colors"), dict) else {}
        ev["stage_colors"] = {str(k)[:40]: str(v).strip().lower() for k, v in sc.items()
                              if isinstance(v, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", str(v).strip())}
        pins = []
        for pin in (raw.get("pins") or []) if isinstance(raw.get("pins"), list) else []:
            if not isinstance(pin, dict):
                continue
            kind = "out" if str(pin.get("kind")) == "out" else "in"
            box = str(pin.get("box", ""))[:1]
            try:
                sock = int(pin.get("socket", 0))
            except (TypeError, ValueError):
                sock = 0
            name = str(pin.get("name", "") or "")[:80]
            if name and "A" <= box <= "Z" and sock > 0:
                pins.append({"kind": kind, "name": name, "box": box, "socket": sock})
        ev["pins"] = pins[:64]
    return ev


def normalize_days(raw) -> list:
    days = []
    for d in (raw or []) if isinstance(raw, list) else []:
        if isinstance(d, dict):
            days.append({"date": d["date"] if valid_iso(d.get("date")) else today_iso(),
                         "label": str(d.get("label", "") or "")[:60]})
    return days[:60] or [{"date": today_iso(), "label": ""}]


class Act:
    """One band / performance: schedule slot + its own complete patch (a State)."""
    FIELDS = ("name", "day", "stage", "start", "end", "status", "contact", "notes", "tech")

    def __init__(self, state: "State | None" = None, **kw) -> None:
        self.id = uuid.uuid4().hex[:8]
        self.state = state or State()
        self.day, self.stage, self.start, self.end = 0, "Main Stage", "18:00", "19:00"
        self.status, self.contact, self.notes, self.tech = "Planned", "", "", ""
        self.snapshots: list = []
        # changeover checklist into this act: {previous act id: ["A:3", ...] sockets ticked off}
        self.co_done: dict = {}
        for k, v in kw.items():
            setattr(self, k, v)

    @property
    def name(self) -> str:
        return self.state.show_name

    @name.setter
    def name(self, v: str) -> None:
        self.state.show_name = v

    def meta(self) -> dict:
        return {k: getattr(self, k) for k in self.FIELDS}

    def set_meta(self, m: dict) -> None:
        for k, v in m.items():
            setattr(self, k, v)

    def span(self) -> tuple[int, int]:
        s = parse_hm(self.start, 18 * 60)
        e = parse_hm(self.end, s + 60)
        return s, (e if e > s else e + 1440)

    def to_json(self) -> dict:
        d = {k: getattr(self, k) for k in self.FIELDS if k != "name"}
        d["id"], d["snapshots"], d["patch"] = self.id, self.snapshots, self.state.to_json()
        if self.co_done:
            d["co_done"] = {k: sorted(v) for k, v in self.co_done.items() if v}
        return d

    @staticmethod
    def from_json(d: dict) -> "Act":
        st = State()
        st.load_json(d.get("patch") if isinstance(d.get("patch"), dict) else {})
        a = Act(state=st)
        if re.fullmatch(r"[0-9a-f]{4,16}", str(d.get("id", ""))):
            a.id = str(d["id"])
        try:
            a.day = max(0, int(d.get("day", 0)))
        except (TypeError, ValueError):
            a.day = 0
        a.stage = str(d.get("stage") or "Main Stage")[:40]
        a.start = fmt_hm(parse_hm(d.get("start"), 18 * 60))
        a.end = fmt_hm(parse_hm(d.get("end"), parse_hm(a.start) + 60))
        a.status = d.get("status") if d.get("status") in ACT_STATUSES else "Planned"
        a.contact, a.notes, a.tech = (str(d.get(k, "") or "")[:5000] for k in ("contact", "notes", "tech"))
        raw = d.get("snapshots")
        a.snapshots = [x for x in (raw or []) if isinstance(x, dict) and isinstance(x.get("data"), dict)][:MAX_SNAPSHOTS]
        co = d.get("co_done") if isinstance(d.get("co_done"), dict) else {}
        a.co_done = {str(k)[:16]: sorted({str(x)[:8] for x in v if re.fullmatch(r"[A-Z]:\d{1,2}", str(x))})
                     for k, v in co.items() if isinstance(v, list)}
        return a


def parse_project(data) -> tuple:
    """-> (event, days, acts, current_act_id). Accepts festival files and old single-patch files."""
    if not isinstance(data, dict):
        raise ValueError("Not a patch file")
    if isinstance(data.get("acts"), list) and data["acts"]:
        ev, days = normalize_event(data.get("event")), normalize_days(data.get("days"))
        acts = [Act.from_json(a) for a in data["acts"][:MAX_ACTS] if isinstance(a, dict)] or [Act()]
        seen: set = set()
        for a in acts:
            while a.id in seen:
                a.id = uuid.uuid4().hex[:8]
            seen.add(a.id)
            a.day = min(a.day, len(days) - 1)
        return ev, days, acts, str(data.get("current") or "")
    st = State()
    st.load_json(data)
    ev = default_event()
    ev["name"] = st.show_name
    legacy_info = data.get("info") if isinstance(data.get("info"), dict) else {}
    ev["venue"] = str(legacy_info.get("venue", "") or "")[:200]
    ev["prepared_by"] = str(legacy_info.get("engineer", "") or "")[:200]
    act = Act(state=st)
    raw = data.get("snapshots")
    act.snapshots = [x for x in (raw or []) if isinstance(x, dict) and isinstance(x.get("data"), dict)][:MAX_SNAPSHOTS]
    iso = str(legacy_info.get("date", "") or "")
    return ev, [{"date": iso if valid_iso(iso) else today_iso(), "label": ""}], [act], act.id
