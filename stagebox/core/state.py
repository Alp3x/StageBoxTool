"""The patch for one act: channels, stage boxes, sockets, validation and auto-patching."""
from __future__ import annotations

import math
import re
from copy import deepcopy
from functools import wraps

from stagebox.core.constants import (
    BOX_SPOTS,
    DEFAULT_CFG,
    DEFAULT_DESK,
    LIMITS,
    NO_BOX,
    OUTPUT_TYPES,
)
from stagebox.core.gear import _WIRELESS
from stagebox.core.stage import GROUP_SPOTS, zone_for
from stagebox.version import FILE_FORMAT, FILE_VERSION


def tag_of(kind: str) -> str:
    return "I" if kind == "in" else "O"


def blank_input() -> dict:
    return {"name": "", "box": NO_BOX, "socket": 0, "location": "", "gear": "", "note": ""}


def blank_output() -> dict:
    return {"name": "", "type": "---", "box": NO_BOX, "socket": 0, "location": "", "gear": "", "note": ""}


def default_box(letter: str, sockets: int) -> dict:
    return {"name": f"Box {letter}", "socket_mode": ["IN"] * sockets, "spare": []}


def norm_desk(d) -> dict:
    out = dict(DEFAULT_DESK)
    if isinstance(d, dict):
        out["on"] = bool(d.get("on", True))
        out["iem"] = bool(d.get("iem", True))
        out["rf"] = bool(d.get("rf", True))
        p = d.get("pos")
        if isinstance(p, (list, tuple)) and len(p) == 2 and all(isinstance(v, (int, float)) for v in p):
            out["pos"] = [min(1.0, max(0.0, float(v))) for v in p]
    out["pos"] = list(out["pos"])
    return out


# How a stage box reaches the desks. "Analog multicore" boxes have no port numbers; the digital ones
# number their sockets from `start` on the console's input list (e.g. a Dante box at 33 -> S01 = input 33).
LINK_TYPES = ["Analog multicore", "Dante", "MADI", "AES50 A", "AES50 B", "SLink", "gigACE", "Optocore", "Other digital"]
RF_KEYS = ("freq", "rfgroup", "batt")      # wireless: frequency (MHz), group / channel, battery note


def norm_link(raw) -> dict:
    """{"type": one of LINK_TYPES, "start": first console input/port, 0 = not numbered}"""
    raw = raw if isinstance(raw, dict) else {}
    t = raw.get("type") if raw.get("type") in LINK_TYPES else LINK_TYPES[0]
    try:
        start = max(0, min(512, int(raw.get("start", 0) or 0)))
    except (TypeError, ValueError):
        start = 0
    return {"type": t, "start": start}


def copy_box(v: dict) -> dict:
    b = {"name": v["name"], "socket_mode": list(v["socket_mode"]), "spare": list(v.get("spare", []))}
    if v.get("pos"):
        b["pos"] = list(v["pos"])
    if v.get("parent"):                      # sub-box: plugged into another box instead of straight to the desk
        b["parent"] = v["parent"]
    if v.get("link"):
        b["link"] = dict(v["link"])
    return b


def default_box_pos(index: int) -> list:
    if index < len(BOX_SPOTS):
        return list(BOX_SPOTS[index])
    k = index - len(BOX_SPOTS)
    return [round(0.1 + (k * 0.17) % 0.8, 3), round(0.3 + (k // 5) * 0.2 % 0.6, 3)]


def box_letters(n: int) -> list:
    return [chr(65 + i) for i in range(n)]


def clamp_cfg(cfg: dict) -> dict:
    out = {}
    for k, (lo, hi) in LIMITS.items():
        try:
            v = int(cfg.get(k, DEFAULT_CFG[k]))
        except (TypeError, ValueError):
            v = DEFAULT_CFG[k]
        out[k] = max(lo, min(hi, v))
    out["fixed"] = min(out["fixed"], out["sockets"])
    return out


def mutates(fn):
    """Marks a State method that changes patch data, so the used-socket cache is dropped."""
    @wraps(fn)
    def wrapper(self, *a, **k):
        self._used = None
        try:
            return fn(self, *a, **k)
        finally:
            self._used = None
    return wrapper


class State:
    """Pure data + patch logic. Whether a socket is used is always *derived* from the
    channel lists, so there is no second copy of that information to keep in sync."""

    def __init__(self, cfg: dict | None = None) -> None:
        self._used: dict | None = None
        self.cfg = clamp_cfg(cfg or DEFAULT_CFG)
        self.show_name = "Untitled Show"
        self.info = {"venue": "", "date": "", "engineer": ""}
        self.inputs = [blank_input() for _ in range(self.cfg["inputs"])]
        self.outputs = [blank_output() for _ in range(self.cfg["outputs"])]
        self.boxes = {b: default_box(b, self.cfg["sockets"]) for b in self.box_ids}
        self.desk = norm_desk(None)

    # ---- configuration ----
    @property
    def box_ids(self) -> list:
        return box_letters(self.cfg["boxes"])

    @property
    def n_sockets(self) -> int:
        return self.cfg["sockets"]

    @property
    def fixed_in(self) -> int:
        return self.cfg["fixed"]

    # ---- snapshots (used by undo/redo, autosave and the live view) ----
    def snapshot(self) -> dict:
        return {"show": self.show_name, "cfg": dict(self.cfg), "info": dict(self.info),
                "inputs": [dict(r) for r in self.inputs],
                "outputs": [dict(r) for r in self.outputs],
                "boxes": {k: copy_box(v) for k, v in self.boxes.items()}, "desk": norm_desk(self.desk)}

    @mutates
    def restore(self, snap: dict) -> None:
        self.show_name = snap["show"]
        self.cfg = dict(snap["cfg"])
        self.info = dict(snap.get("info") or {"venue": "", "date": "", "engineer": ""})
        self.inputs = [dict(r) for r in snap["inputs"]]
        self.outputs = [dict(r) for r in snap["outputs"]]
        self.boxes = {k: copy_box(v) for k, v in snap["boxes"].items()}
        self.desk = norm_desk(snap.get("desk"))

    # ---- file format (reads v1/v2 files from earlier versions as well) ----
    def to_json(self) -> dict:
        return {"format": FILE_FORMAT, "version": FILE_VERSION, "show_name": self.show_name,
                "config": self.cfg, "info": self.info, "inputs": self.inputs, "outputs": self.outputs, "boxes": self.boxes,
                "desk": self.desk}

    def load_json(self, d: dict) -> None:
        if not isinstance(d, dict):
            raise ValueError("Not a patch file")
        raw_boxes = d.get("boxes") if isinstance(d.get("boxes"), dict) else {}
        guess = {}
        if isinstance(d.get("inputs"), list) and d["inputs"]:
            guess["inputs"] = len(d["inputs"])
        if isinstance(d.get("outputs"), list):
            guess["outputs"] = len(d["outputs"])
        letters = [k for k in raw_boxes if isinstance(k, str) and len(k) == 1 and "A" <= k <= "Z"]
        if letters:
            guess["boxes"] = ord(max(letters)) - 64
            first = raw_boxes[max(letters)]
            if isinstance(first, dict) and isinstance(first.get("socket_mode"), list) and first["socket_mode"]:
                guess["sockets"] = len(first["socket_mode"])
        raw_cfg = d.get("config") if isinstance(d.get("config"), dict) else {}
        fresh = State({**DEFAULT_CFG, **guess, **raw_cfg})
        cfg = fresh.cfg
        fresh.show_name = str(d.get("show_name") or "Untitled Show")
        raw_info = d.get("info") if isinstance(d.get("info"), dict) else {}
        fresh.info = {k: str(raw_info.get(k, "") or "")[:80] for k in ("venue", "date", "engineer")}
        ids = fresh.box_ids

        def norm(raw, n, blank):
            out = []
            for i in range(n):
                row = blank()
                src = raw[i] if isinstance(raw, list) and i < len(raw) and isinstance(raw[i], dict) else {}
                for k in ("name", "location", "note", "gear"):
                    row[k] = str(src.get(k, "") or "")[:80]
                for k in ("group", "player"):            # optional, filled by the rider importer
                    if src.get(k):
                        row[k] = str(src[k])[:40]
                for k in RF_KEYS:                            # wireless details (RF list)
                    if src.get(k):
                        row[k] = str(src[k])[:40]
                if src.get("lc") in ("ok", "bad"):           # line check result
                    row["lc"] = src["lc"]
                if src.get("direct") in ("MON", "FOH"):       # plugged straight into a desk, no stage box
                    row["direct"] = src["direct"]
                pos = src.get("pos")
                if isinstance(pos, (list, tuple)) and len(pos) == 2 and all(isinstance(v, (int, float)) for v in pos):
                    row["pos"] = [min(1.0, max(0.0, float(v))) for v in pos]
                if "type" in row:
                    row["type"] = src.get("type") if src.get("type") in OUTPUT_TYPES else "---"
                box = src.get("box", NO_BOX)
                try:
                    sock = int(src.get("socket", 0) or 0)
                except (TypeError, ValueError):
                    sock = 0
                if box not in ids:
                    box, sock = NO_BOX, 0
                elif not 1 <= sock <= cfg["sockets"]:
                    sock = 0
                row["box"], row["socket"] = box, sock
                out.append(row)
            return out

        fresh.inputs = norm(d.get("inputs"), cfg["inputs"], blank_input)
        fresh.outputs = norm(d.get("outputs"), cfg["outputs"], blank_output)
        S, F = cfg["sockets"], cfg["fixed"]
        for b in ids:
            rb = raw_boxes.get(b) if isinstance(raw_boxes.get(b), dict) else {}
            modes = list(rb.get("socket_mode") or [])
            modes = (modes + ["IN"] * S)[:S]
            modes = ["OUT" if m == "OUT" else "IN" for m in modes]
            modes[:F] = ["IN"] * F
            spare = [int(x) for x in (rb.get("spare") or []) if isinstance(x, (int, float)) and 1 <= int(x) <= S]
            fresh.boxes[b] = {"name": str(rb.get("name") or f"Box {b}"), "socket_mode": modes, "spare": sorted(set(spare))}
            if isinstance(rb.get("parent"), str) and rb["parent"] in ids and rb["parent"] != b:
                fresh.boxes[b]["parent"] = rb["parent"]
            if isinstance(rb.get("link"), dict):
                fresh.boxes[b]["link"] = norm_link(rb["link"])
            bp = rb.get("pos")
            if isinstance(bp, (list, tuple)) and len(bp) == 2 and all(isinstance(v, (int, float)) for v in bp):
                fresh.boxes[b]["pos"] = [min(1.0, max(0.0, float(v))) for v in bp]
        fresh.desk = norm_desk(d.get("desk"))
        self.restore(fresh.snapshot())

    # ---- queries ----
    def rows(self, kind: str) -> list:
        return self.inputs if kind == "in" else self.outputs

    def mode(self, box: str, s: int) -> str:
        if box not in self.boxes or not 1 <= s <= self.n_sockets:
            return "IN"
        return self.boxes[box]["socket_mode"][s - 1]

    def invalidate(self) -> None:
        self._used = None

    def clone(self) -> "State":
        st = State()
        st.restore(self.snapshot())
        return st

    def used_map(self) -> dict:
        """(box, socket) -> (kind, index). Cached; treat the result as read-only (copy it to modify)."""
        if self._used is None:
            used: dict = {}
            for kind in ("in", "out"):
                for i, r in enumerate(self.rows(kind)):
                    if r["box"] != NO_BOX and r["socket"] > 0:
                        used.setdefault((r["box"], r["socket"]), (kind, i))
            self._used = used
        return self._used

    def is_spare(self, box: str, s: int) -> bool:
        return box in self.boxes and s in self.boxes[box].get("spare", [])

    @mutates
    def toggle_spare(self, box: str, s: int) -> None:
        if box not in self.boxes or not 1 <= s <= self.n_sockets:
            return
        sp = self.boxes[box].setdefault("spare", [])
        if s in sp:
            sp.remove(s)
        else:
            sp.append(s)
            sp.sort()

    def socket_free(self, kind: str, box: str, s: int, used: dict | None = None, me=None,
                    respect_spare: bool = True) -> bool:
        if box not in self.boxes or not 1 <= s <= self.n_sockets:
            return False
        if self.mode(box, s) != ("IN" if kind == "in" else "OUT"):
            return False
        if respect_spare and self.is_spare(box, s):
            return False
        owner = (used if used is not None else self.used_map()).get((box, s))
        return owner is None or owner == me

    def free_counts(self) -> tuple[int, int]:
        used = self.used_map()
        fi = fo = 0
        for b in self.box_ids:
            for s in range(1, self.n_sockets + 1):
                if (b, s) not in used:
                    if self.mode(b, s) == "IN":
                        fi += 1
                    else:
                        fo += 1
        return fi, fo

    def patched_count(self, kind: str) -> int:
        return sum(1 for r in self.rows(kind) if r["box"] != NO_BOX and r["socket"] > 0)

    def is_blank(self, kind: str, i: int) -> bool:
        blank = blank_input() if kind == "in" else blank_output()
        row = self.rows(kind)[i]
        return all(row.get(k) == v for k, v in blank.items())

    def issues(self) -> list:
        """[(level, kind, index, text)] with level 'error' or 'warn'."""
        res, seen = [], {}
        for kind in ("in", "out"):
            want = "IN" if kind == "in" else "OUT"
            names: dict = {}
            for i, r in enumerate(self.rows(kind)):
                label = f"{tag_of(kind)}{i + 1:02d} {r['name'] or '(unnamed)'}"
                nm = r["name"].strip().lower()
                if nm:
                    if nm in names:
                        res.append(("warn", kind, i, f"{label}: same name as {names[nm]}"))
                    else:
                        names[nm] = f"{tag_of(kind)}{i + 1:02d}"
                if r["box"] != NO_BOX and r["socket"] == 0:
                    res.append(("warn", kind, i, f"{label}: box {r['box']} selected but no socket"))
                if r["box"] != NO_BOX and r["socket"] > 0:
                    key = (r["box"], r["socket"])
                    if key in seen:
                        res.append(("error", kind, i,
                                    f"{label}: {key[0]} S{key[1]:02d} is already used by {seen[key]}"))
                    else:
                        seen[key] = label
                    if self.mode(*key) != want:
                        res.append(("error", kind, i,
                                    f"{label}: {key[0]} S{key[1]:02d} is set to {self.mode(*key)}"))
                    if not r["name"]:
                        res.append(("warn", kind, i, f"{label}: patched but has no name"))
        return res

    # ---- mutations (always called inside Doc.edit) ----
    @mutates
    def resize(self, cfg: dict) -> None:
        """Change channel / box / socket counts. Anything that no longer fits is dropped
        (channels) or unpatched (sockets that disappeared or changed direction)."""
        new = clamp_cfg(cfg)
        for key, n, blank in (("inputs", new["inputs"], blank_input), ("outputs", new["outputs"], blank_output)):
            lst = getattr(self, key)
            if len(lst) > n:
                del lst[n:]
            else:
                lst.extend(blank() for _ in range(n - len(lst)))
        ids = box_letters(new["boxes"])
        S, F = new["sockets"], new["fixed"]
        boxes = {}
        for b in ids:
            bd = self.boxes.get(b) or default_box(b, S)
            modes = (list(bd["socket_mode"]) + ["IN"] * S)[:S]
            modes[:F] = ["IN"] * F
            spare = [x for x in bd.get("spare", []) if x <= S]
            boxes[b] = {"name": bd["name"], "socket_mode": modes, "spare": sorted(set(spare))}
            for k in ("pos", "link"):                  # keep where the box sits and how it is connected
                if bd.get(k):
                    boxes[b][k] = deepcopy(bd[k])
            if bd.get("parent") in ids and bd.get("parent") != b:
                boxes[b]["parent"] = bd["parent"]
        self.boxes, self.cfg = boxes, new
        for kind in ("in", "out"):
            want = "IN" if kind == "in" else "OUT"
            for i, r in enumerate(self.rows(kind)):
                if r["box"] != NO_BOX and (r["box"] not in ids or r["socket"] > S
                                           or (r["socket"] > 0 and self.mode(r["box"], r["socket"]) != want)):
                    self.unpatch(kind, i)

    def resize_impact(self, cfg: dict) -> tuple[int, int]:
        """(channels with data that would be removed, patched channels that would be unpatched)."""
        new = clamp_cfg(cfg)
        lost = removed_patched = 0
        for kind, key in (("in", "inputs"), ("out", "outputs")):
            for i in range(new[key], len(self.rows(kind))):
                r = self.rows(kind)[i]
                if not self.is_blank(kind, i):
                    lost += 1
                if r["box"] != NO_BOX and r["socket"] > 0:
                    removed_patched += 1
        tmp = self.clone()
        before = tmp.patched_count("in") + tmp.patched_count("out")
        tmp.resize(new)
        after = tmp.patched_count("in") + tmp.patched_count("out")
        return lost, max(0, before - removed_patched - after)

    @mutates
    def set_field(self, kind: str, i: int, key: str, value) -> bool:
        row = self.rows(kind)[i]
        if key == "name" and not str(value).strip():
            for k in ("group", "player", "pos", "lc") + RF_KEYS:   # extras belong to the channel that was there
                row.pop(k, None)
        if key == "box":
            if value != NO_BOX and value not in self.boxes:
                return False
            row.pop("direct", None)
            row["box"] = value
            if value == NO_BOX:
                row["socket"] = 0
            elif row["socket"] and not self.socket_free(kind, value, row["socket"], me=(kind, i)):
                row["socket"] = 0
            return True
        if key == "socket":
            s = int(value)
            if s == 0:
                row["socket"] = 0
                return True
            if row["box"] == NO_BOX or not self.socket_free(kind, row["box"], s, me=(kind, i)):
                return False
            row["socket"] = s
            return True
        if key == "type":
            if value not in OUTPUT_TYPES:
                return False
            row["type"] = value
            return True
        row[key] = str(value)
        return True

    @mutates
    def patch(self, kind: str, i: int, box: str, s: int) -> None:
        row = self.rows(kind)[i]
        row.pop("direct", None)
        row["box"], row["socket"] = box, s

    @mutates
    def unpatch(self, kind: str, i: int) -> None:
        row = self.rows(kind)[i]
        row.pop("direct", None)
        row["box"], row["socket"] = NO_BOX, 0

    @mutates
    def patch_direct(self, kind: str, i: int, desk: str) -> None:
        row = self.rows(kind)[i]
        row["box"], row["socket"] = NO_BOX, 0
        row["direct"] = desk

    # ---- stage positions (for patching by where things are) ----
    FAR = 0.42                      # beyond this (in stage widths) a box counts as "far" from a source
    FAR_NOTE = re.compile(r"\s*(?:·\s*)?⚠ far patch[^·]*")
    DESK_NOTE = re.compile(r"\s*(?:·\s*)?↳ direct to [^·]*")
    DESK_REACH = 0.32               # a channel this close to the monitor desk may go straight into it
    FOH_RE = re.compile(r"\b(foh|front\s+of\s+house|frente|régie|regie)\b", re.I)
    MON_TB_RE = re.compile(r"\b(tb|talk\s?back)\b.*\b(mon|monitor\w*)\b|\b(mon|monitor\w*)\b.*\b(tb|talk\s?back)\b", re.I)
    IEM_RE = re.compile(r"\b(iem\d*|in[\s-]?ears?|psm\d*)\b", re.I)
    IEM_GEAR = re.compile(r"\b(g[234]|ew\s?\d*|psm\s?\d*|p\d+t|sr\s?\d{4}|beltpacks?)\b", re.I)

    def _desk_choice(self, kind: str, i: int, p, order: list, used: dict) -> str:
        """'FOH', 'MON' or '' — whether this channel should skip the stage boxes."""
        r = self.rows(kind)[i]
        text = f"{r['name']} {r.get('location', '')}"
        if kind == "in" and self.FOH_RE.search(text):
            return "FOH"                              # FOH talkback, FOH ambience feeds, playback at FOH…
        if not self.desk.get("on"):
            return ""
        if kind == "in" and self.MON_TB_RE.search(r["name"]):
            return "MON"
        if kind == "out" and self.desk.get("iem") and (self.IEM_RE.search(r["name"]) or
                                                        self.IEM_RE.search(r.get("gear", "")) or
                                                        self.IEM_GEAR.search(r.get("gear", ""))):
            return "MON"                              # IEM transmitters live in the racks at monitor world
        if kind == "in" and self.desk.get("rf") and (_WIRELESS.search(r.get("gear", "")) or _WIRELESS.search(r["name"])):
            return "MON"                              # so do wireless mic receivers, wherever the singer stands
        if p is None:
            return ""
        # only sources that really live at monitor world: playback rigs, talkback, wireless receivers,
        # line-level things — never a drum or amp mic
        gear = r.get("gear", "")
        movable = (r.get("group") in ("Playback", "Talkback")
                   or _WIRELESS.search(gear) or _WIRELESS.search(r["name"])
                   or (kind == "in" and re.fullmatch(r"\s*(xlr|line|jack|di)?\s*", gear, re.I) and r.get("group") in ("Other", "", None))
                   or kind == "out")
        if not movable:
            return ""
        d_desk = math.sqrt(self.stage_dist(p, self.desk["pos"]))
        if d_desk > self.DESK_REACH:
            return ""
        want = "IN" if kind == "in" else "OUT"
        best = None
        for b in order:                               # the box the channel would otherwise land in
            if any(self.socket_free(kind, b, x, used) for x in range(1, self.n_sockets + 1)) or \
                    any(self.mode(b, x) != want and (b, x) not in used for x in range(self.fixed_in + 1, self.n_sockets + 1)):
                best = b
                break
        d_box = math.sqrt(self.stage_dist(p, self.box_pos(best))) if best else 9
        return "MON" if d_desk + 0.06 < d_box else ""

    def box_pos(self, b: str) -> list:
        p = self.boxes[b].get("pos")
        if p:
            return list(p)
        auto = self.auto_box_positions()
        return list(auto.get(b) or default_box_pos(self.box_ids.index(b)))

    def box_is_auto(self, b: str) -> bool:
        return not self.boxes[b].get("pos")

    def auto_box_positions(self) -> dict:
        """Where unplaced boxes should go: at the centres of where the channels actually are.
        Channels are clustered (weighted k-means on their stage positions, k = boxes the act needs);
        a big group like a drum kit gets more than one box. Boxes you placed by hand stay put and
        their sockets count against the channels near them."""
        pts, orders = [], []
        for kind in ("in", "out"):
            for i, r in enumerate(self.rows(kind)):
                if r["name"]:
                    p = self.row_pos(kind, i)
                    if p:
                        pts.append(tuple(p))
                        orders.append(i if kind == "in" else 10000 + i)     # inputs first, in channel order
        free = [b for b in self.box_ids if not self.boxes[b].get("pos")]
        held: dict = {}                                 # channels already patched into a box (e.g. the rider's own patch)
        for kind in ("in", "out"):
            for i, r in enumerate(self.rows(kind)):
                if r["name"] and r["box"] in free and r["socket"] > 0 and not r.get("direct"):
                    p = self.row_pos(kind, i)
                    if p:
                        held.setdefault(r["box"], []).append(tuple(p))
        sig = (tuple(pts), tuple(free), tuple(tuple(self.boxes[b].get("pos") or ()) for b in self.box_ids),
               self.n_sockets, tuple(sorted((b, tuple(v)) for b, v in held.items())))
        cache = getattr(self, "_autobox", None)
        if cache and cache[0] == sig:
            return cache[1]
        out: dict = {}
        for b, ps in held.items():                       # a box that already holds channels sits among them
            out[b] = [round(sum(q[0] for q in ps) / len(ps), 3), round(sum(q[1] for q in ps) / len(ps), 3)]
        free = [b for b in free if b not in out]
        if pts and free:
            cap = max(1, int(self.n_sockets * 0.85))             # leave a little room in every box
            # channels already covered by hand-placed boxes
            fixed = [self.boxes[b]["pos"] for b in self.box_ids if self.boxes[b].get("pos")] + list(out.values())
            remaining = list(range(len(pts)))
            if fixed:
                load = {k: 0 for k in range(len(fixed))}
                rest = []
                for j in sorted(remaining, key=lambda j: min(self.stage_dist(pts[j], f) for f in fixed)):
                    k = min(range(len(fixed)), key=lambda k: self.stage_dist(pts[j], fixed[k]))
                    if load[k] < cap and math.sqrt(self.stage_dist(pts[j], fixed[k])) < self.FAR:
                        load[k] += 1
                    else:
                        rest.append(j)
                remaining = rest
            k = min(len(free), -(-len(remaining) // cap)) if remaining else 0
            clusters = self._kmeans([pts[j] for j in remaining], k) if k else []
            # letters follow channel order: the cluster holding the first channels (often the drums,
            # ch 1…) gets the first free letter, the next cluster by channel number the next one…
            clusters.sort(key=lambda c: min(orders[remaining[m]] for m in c[1]) if c[1] else 1e9)
            for b, (c, _members) in zip(free, clusters):
                out[b] = [round(c[0], 3), round(c[1], 3)]
            spare = [b for b in free if b not in out]
            taken = [tuple(v) for v in out.values()] + [tuple(f) for f in fixed]
            spots = [sp for sp in BOX_SPOTS if all(self.stage_dist(sp, t) > 0.02 for t in taken)]
            for b, sp in zip(spare, spots + [tuple(default_box_pos(len(BOX_SPOTS) + n)) for n in range(len(spare))]):
                out[b] = list(sp)
        self._autobox = (sig, out)
        return out

    def _kmeans(self, pts: list, k: int) -> list:
        """Deterministic capacity-aware k-means. -> [(centre, [member indices])]. Coincident centres
        (a 16-channel kit at one spot) are nudged apart so the boxes don't sit on top of each other."""
        uniq = sorted(set(pts))
        centres = [max(uniq, key=lambda u: pts.count(u))]
        while len(centres) < k:                                 # farthest-first, weighted by how busy a spot is
            cand = max(uniq, key=lambda u: min(self.stage_dist(u, c) for c in centres) * (1 + 0.15 * pts.count(u))
                       + (1e-9 if u not in centres else -1))
            centres.append(cand if cand not in centres else (cand[0] + 0.06, cand[1]))
        cap = max(1, -(-len(pts) // k))
        groups: list = [[] for _ in centres]
        for _ in range(12):
            groups = [[] for _ in centres]
            # capacity-aware assignment: nearest centre that still has room
            for j in sorted(range(len(pts)), key=lambda j: min(self.stage_dist(pts[j], c) for c in centres)):
                for c in sorted(range(len(centres)), key=lambda c: self.stage_dist(pts[j], centres[c])):
                    if len(groups[c]) < cap:
                        groups[c].append(j)
                        break
            new = [(sum(pts[j][0] for j in g) / len(g), sum(pts[j][1] for j in g) / len(g)) if g else c
                   for g, c in zip(groups, centres)]
            if new == centres:
                break
            centres = new
        placed: list = []
        out = []
        for c, g in zip(centres, groups):
            x, y = c
            n = 0
            while any(abs(x - px) < 0.05 and abs(y - py) < 0.05 for px, py in placed) and n < 8:
                x, y = x + (0.07 if n % 2 == 0 else -0.14), y + 0.03 * (n // 2)        # side by side
                n += 1
            x, y = min(0.97, max(0.03, x)), min(0.97, max(0.03, y))
            placed.append((x, y))
            out.append(((x, y), g))
        return out

    def row_pos(self, kind: str, i: int):
        """Where this channel's source is on stage: dragged/imported position, then Location, then group."""
        r = self.rows(kind)[i]
        if r.get("pos"):
            return list(r["pos"])
        if r.get("location"):
            x, y, label = zone_for(r["location"])
            if label != "Unplaced":
                return [x, y]
        g = r.get("group")
        if g:
            return list(GROUP_SPOTS.get(g, GROUP_SPOTS["Other"]))
        return None

    @staticmethod
    def stage_dist(a, b) -> float:
        return ((a[0] - b[0]) * 1.4) ** 2 + (a[1] - b[1]) ** 2           # stages are wider than deep

    NEAR_TIE = 0.08                 # boxes this much farther than the nearest still count as "equally close"
    NEAR_ABS = 0.25                 # …as long as they are this near the source at all

    def box_order(self, p) -> list:
        """Boxes to try for a source at p: every box about as close as the nearest one, in letter order
        (so A beats a G that is equally near), then the rest by distance."""
        d = {b: math.sqrt(self.stage_dist(p, self.box_pos(b))) for b in self.box_ids}
        best = min(d.values())
        close = [b for b in self.box_ids if d[b] <= best + self.NEAR_TIE and (d[b] <= self.NEAR_ABS or d[b] == best)]
        return close + sorted((b for b in self.box_ids if b not in close), key=d.get)

    def _switch_free_socket(self, kind: str, b: str, used: dict) -> int:
        """Turn the last free switchable socket of box b around (IN<->OUT) for this kind. -> socket or 0."""
        want = "IN" if kind == "in" else "OUT"
        for s_ in range(self.n_sockets, self.fixed_in, -1):
            if (b, s_) in used or self.is_spare(b, s_) or self.mode(b, s_) == want:
                continue
            self.boxes[b]["socket_mode"][s_ - 1] = want
            self.last_switched += 1
            return s_
        return 0

    @mutates
    def auto_patch(self, kind: str, rows: list, box: str | None = None, by_position: bool = True,
                   switch_sockets: bool = False, desk: bool = False) -> tuple[int, int]:
        """Patch rows to free sockets. With stage positions known, each channel goes to the nearest box
        that still has room; if it had to go to a box that is really farther away, the channel gets a
        "⚠ far patch" note. switch_sockets: a free switchable socket may be turned to OUT (or IN) when
        no box nearby has the right kind of socket left."""
        used = dict(self.used_map())
        done = missing = 0
        self.last_far = 0
        self.last_switched = 0
        self.last_direct = 0
        for i in sorted(rows):
            r = self.rows(kind)[i]
            if (r["box"] != NO_BOX and r["socket"] > 0) or r.get("direct"):
                continue
            p = self.row_pos(kind, i) if (by_position and not box) else None
            order = [box] if box else (self.box_order(p) if p else self.box_ids)
            r["note"] = self.DESK_NOTE.sub("", r.get("note", "")).strip(" ·")
            if desk and not box:
                dk = self._desk_choice(kind, i, p, order, used)
                if dk:
                    self.patch_direct(kind, i, dk)
                    label = "FOH desk" if dk == "FOH" else "monitor desk"
                    r["note"] = (self.FAR_NOTE.sub("", r["note"]).strip(" ·") + " · " if r["note"] else "") + \
                        f"↳ direct to {label} (local input)"
                    r["note"] = r["note"].strip(" ·")[:120]
                    self.last_direct += 1
                    done += 1
                    continue
            placed = None
            for b in order:
                for s_ in range(1, self.n_sockets + 1):
                    if self.socket_free(kind, b, s_, used):
                        self.patch(kind, i, b, s_)
                        used[(b, s_)] = (kind, i)
                        placed = b
                        break
                if placed:
                    break
                if switch_sockets and p and math.sqrt(self.stage_dist(p, self.box_pos(b))) <= self.FAR:
                    s_ = self._switch_free_socket(kind, b, used)    # nearby box, wrong socket type: flip one
                    if s_:
                        self.patch(kind, i, b, s_)
                        used[(b, s_)] = (kind, i)
                        placed = b
                        break
            if not placed and switch_sockets:                       # nothing near: any box with a free switchable socket
                for b in order:
                    s_ = self._switch_free_socket(kind, b, used)
                    if s_:
                        self.patch(kind, i, b, s_)
                        used[(b, s_)] = (kind, i)
                        placed = b
                        break
            note = self.FAR_NOTE.sub("", r.get("note", "")).strip(" ·")
            if placed and p:
                nearest = min(order, key=lambda b: self.stage_dist(p, self.box_pos(b)))
                d_placed = math.sqrt(self.stage_dist(p, self.box_pos(placed)))
                d_near = math.sqrt(self.stage_dist(p, self.box_pos(nearest)))
                # only flag a box that is really farther: overflowing into a box right beside it is fine
                if d_placed > self.FAR or (placed != nearest and d_placed - d_near > 0.15):
                    nearest_full = not any(self.socket_free(kind, nearest, x, used) for x in range(1, self.n_sockets + 1))
                    why = (f"nearest box {nearest} full" if placed != nearest and nearest_full else
                           f"nearest box {nearest}" if placed != nearest else "no box near this position")
                    note = (note + " · " if note else "") + f"⚠ far patch: box {placed}, {why}"
                    self.last_far += 1
            r["note"] = note[:120]
            done, missing = done + bool(placed), missing + (not placed)
        return done, missing

    def first_free(self, kind: str):
        used = self.used_map()
        for b in self.box_ids:
            for s in range(1, self.n_sockets + 1):
                if self.socket_free(kind, b, s, used):
                    return b, s
        return None

    @mutates
    def patch_sequence(self, kind: str, rows: list, box: str, start: int) -> tuple[int, int]:
        """Patch rows in order onto consecutive matching sockets starting at box/start,
        flowing on into the next box when one is full. Selected rows are re-patched."""
        for i in rows:
            self.unpatch(kind, i)
        ids, used = self.box_ids, dict(self.used_map())
        bi, s, done, missing = ids.index(box), start, 0, 0
        for i in rows:
            placed = False
            while bi < len(ids):
                if s > self.n_sockets:
                    bi, s = bi + 1, 1
                    continue
                if self.socket_free(kind, ids[bi], s, used):
                    self.patch(kind, i, ids[bi], s)
                    used[(ids[bi], s)] = (kind, i)
                    s += 1
                    placed = True
                    break
                s += 1
            done, missing = done + placed, missing + (not placed)
        return done, missing

    @mutates
    def move_rows(self, kind: str, rows: list, delta: int) -> list:
        lst, cur = self.rows(kind), set(rows)
        for r in (sorted(cur) if delta < 0 else sorted(cur, reverse=True)):
            t = r + delta
            if 0 <= t < len(lst) and t not in cur:
                lst[r], lst[t] = lst[t], lst[r]
                cur.discard(r)
                cur.add(t)
        return sorted(cur)

    @mutates
    def insert_row(self, kind: str, at: int) -> bool:
        if not self.is_blank(kind, len(self.rows(kind)) - 1):
            return False
        lst = self.rows(kind)
        lst.insert(at, blank_input() if kind == "in" else blank_output())
        lst.pop()
        return True

    @mutates
    def delete_rows(self, kind: str, rows: list) -> None:
        lst = self.rows(kind)
        for r in sorted(rows, reverse=True):
            lst.pop(r)
            lst.append(blank_input() if kind == "in" else blank_output())

    # ---- sub-boxes and digital links ----
    def box_parent(self, b: str) -> str:
        p = self.boxes[b].get("parent", "")
        return p if p in self.boxes and p != b else ""

    def box_chain(self, b: str) -> list:
        """[b, parent, grandparent, ...] up to the box that goes to the desk (loops are cut)."""
        out = [b]
        while self.box_parent(out[-1]) and self.box_parent(out[-1]) not in out:
            out.append(self.box_parent(out[-1]))
        return out

    def box_link(self, b: str) -> dict:
        return norm_link(self.boxes[b].get("link"))

    def console_port(self, kind: str, i: int) -> int:
        """Console input / output number this channel arrives on, from its box's digital link:
        start + its position among the box's sockets of the same direction. 0 = analog / not numbered."""
        r = self.rows(kind)[i]
        if r["box"] == NO_BOX or not r["socket"] or r["box"] not in self.boxes:
            return 0
        link = self.box_link(r["box"])
        if not link["start"]:
            return 0
        want = "IN" if kind == "in" else "OUT"
        same = [x for x in range(1, self.n_sockets + 1) if self.mode(r["box"], x) == want]
        return link["start"] + same.index(r["socket"]) if r["socket"] in same else 0

    @mutates
    def toggle_mode(self, box: str, s: int) -> None:
        if s <= self.fixed_in or s > self.n_sockets or box not in self.boxes:
            return
        modes = self.boxes[box]["socket_mode"]
        modes[s - 1] = "OUT" if modes[s - 1] == "IN" else "IN"
        for kind in ("in", "out"):                       # a flipped socket can't keep its old channel
            for i, r in enumerate(self.rows(kind)):
                if r["box"] == box and r["socket"] == s and self.mode(box, s) != ("IN" if kind == "in" else "OUT"):
                    self.unpatch(kind, i)
