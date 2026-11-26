"""Wireless (RF) list: radio mics, IEM transmitters and their frequencies, with clash checks."""
from __future__ import annotations

import re
from typing import TYPE_CHECKING

from stagebox.core.gear import _WIRELESS
from stagebox.core.state import tag_of

if TYPE_CHECKING:
    from stagebox.core.state import State

_IEM = re.compile(r"\b(iem\d*|in[\s-]?ears?|psm\s?\d*|g[234]|ew\s?\d*|p\d+t|sr\s?\d{4})\b", re.I)
MIN_SPACING_MHZ = 0.3         # closer than this on the same day / time counts as a clash


def is_wireless(kind: str, r: dict) -> bool:
    text = f"{r.get('name', '')} {r.get('gear', '')}"
    return bool(r.get("freq") or (_WIRELESS.search(text) if kind == "in" else (_IEM.search(text) or _WIRELESS.search(text))))


def rf_rows(st: State) -> list:
    """[(kind, index)] of the act's wireless channels (detected from name / gear, or with a frequency)."""
    return [(k, i) for k in ("in", "out") for i, r in enumerate(st.rows(k)) if r["name"] and is_wireless(k, r)]


def mhz(text) -> float | None:
    m = re.search(r"\d{2,4}(?:[.,]\d+)?", str(text or ""))
    return float(m.group(0).replace(",", ".")) if m else None


def rf_clashes(doc) -> list:
    """[(text, act id)] frequencies closer than MIN_SPACING_MHZ that are on air at the same time: within one act,
    or in acts on the same day whose times overlap (different stages)."""
    res = []
    items = []      # (day, start, end, act, label, MHz)
    for a in doc.acts:
        if a.status == "Cancelled":
            continue
        s, e = a.span()
        for k, i in rf_rows(a.state):
            f = mhz(a.state.rows(k)[i].get("freq"))
            if f:
                items.append((a.day, s, e, a, f"{tag_of(k)}{i + 1:02d} {a.state.rows(k)[i]['name']}", f))
    for x in range(len(items)):
        for y in range(x + 1, len(items)):
            d1, s1, e1, a1, l1, f1 = items[x]
            d2, s2, e2, a2, l2, f2 = items[y]
            same_time = a1 is a2 or (d1 == d2 and s1 < e2 and s2 < e1)
            if same_time and abs(f1 - f2) < MIN_SPACING_MHZ:
                where = a1.name if a1 is a2 else f"{a1.name} and {a2.name}"
                res.append((f"{f1:.3f} / {f2:.3f} MHz: {l1} and {l2} ({where})", a2.id))
    return res
