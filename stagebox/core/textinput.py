"""Turning typed or pasted text into patch values ("Box C", "SB-C", "C7", "S07", "aux")."""
from __future__ import annotations

import re
from typing import TYPE_CHECKING

from stagebox.core.constants import NO_BOX, OUTPUT_TYPES

if TYPE_CHECKING:
    from stagebox.core.state import State

_EMPTY = ("", "-", "—", "---", "none")


def apply_text(s: State, kind: str, i: int, key: str, text: str) -> bool:
    """Set one field from free text. Returns False when the text is not a valid value."""
    t = text.strip()
    if key == "box":
        u = re.sub(r"^(SB-?|BOX\s*)", "", t.upper())
        if u.lower() in _EMPTY:
            return s.set_field(kind, i, "box", NO_BOX)
        return s.set_field(kind, i, "box", u) if u in s.box_ids else False
    if key == "socket":
        if t.lower() in _EMPTY:
            return s.set_field(kind, i, "socket", 0)
        m = re.fullmatch(r"(?:([A-Za-z])\s*)?[Ss]?(\d{1,2})", t)
        if not m:
            return False
        if m.group(1):
            if m.group(1).upper() not in s.box_ids:
                return False
            s.set_field(kind, i, "box", m.group(1).upper())
        return s.set_field(kind, i, "socket", int(m.group(2)))
    if key == "type":
        if t in ("", "-", "—"):
            return s.set_field(kind, i, "type", "---")
        for o in OUTPUT_TYPES:
            if o.lower() == t.lower():
                return s.set_field(kind, i, "type", o)
        return False
    return s.set_field(kind, i, key, t)
