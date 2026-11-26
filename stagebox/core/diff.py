"""Human-readable differences between two patches."""
from __future__ import annotations

from typing import TYPE_CHECKING

from stagebox.core.constants import NO_BOX
from stagebox.core.state import tag_of

if TYPE_CHECKING:
    from stagebox.core.state import State


def patch_str(r: dict) -> str:
    return f"{r['box']} S{r['socket']:02d}" if r["box"] != NO_BOX and r["socket"] > 0 else "—"


def diff_states(old: State, new: State, limit: int = 400) -> list:
    """Human-readable list of what differs between two shows."""
    out: list = []
    if old.show_name != new.show_name:
        out.append(f"Show name: “{old.show_name}” → “{new.show_name}”")
    if old.cfg != new.cfg:
        out.append("Setup: " + ", ".join(f"{k} {old.cfg[k]} → {new.cfg[k]}" for k in new.cfg if old.cfg.get(k) != new.cfg[k]))
    for b in sorted(set(old.boxes) | set(new.boxes)):
        ob, nb = old.boxes.get(b), new.boxes.get(b)
        if ob is None or nb is None:
            out.append(f"Box {b} {'added' if ob is None else 'removed'}")
            continue
        if ob["name"] != nb["name"]:
            out.append(f"Box {b} renamed: “{ob['name']}” → “{nb['name']}”")
        for s, (a, c) in enumerate(zip(ob["socket_mode"], nb["socket_mode"]), start=1):
            if a != c:
                out.append(f"Box {b} S{s:02d} switched {a} → {c}")
    for kind, label in (("in", "Input"), ("out", "Output")):
        o, n = old.rows(kind), new.rows(kind)
        for i in range(max(len(o), len(n))):
            tag = f"{tag_of(kind)}{i + 1:02d}"
            if i >= len(o):
                out.append(f"{tag} added ({n[i]['name'] or 'unnamed'})")
                continue
            if i >= len(n):
                out.append(f"{tag} removed ({o[i]['name'] or 'unnamed'})")
                continue
            a, c = o[i], n[i]
            parts = [f"{k} “{a.get(k, '')}” → “{c.get(k, '')}”" for k in ("name", "type", "location", "note")
                     if a.get(k, "") != c.get(k, "")]
            if patch_str(a) != patch_str(c):
                parts.append(f"patch {patch_str(a)} → {patch_str(c)}")
            if parts:
                out.append(f"{tag} {c['name'] or a['name'] or ''}: " + "; ".join(parts))
    if len(out) > limit:
        out = out[:limit] + [f"… and {len(out) - limit} more"]
    return out
