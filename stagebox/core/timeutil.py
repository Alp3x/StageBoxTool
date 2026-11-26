"""Date and time helpers (ISO dates, HH:MM parsing and formatting)."""
from __future__ import annotations

import re
from datetime import date


def today_iso() -> str:
    return date.today().isoformat()


def valid_iso(s) -> bool:
    try:
        date.fromisoformat(str(s))
        return True
    except ValueError:
        return False


def fmt_date(iso: str, long: bool = False) -> str:
    try:
        d = date.fromisoformat(iso)
    except ValueError:
        return iso
    return d.strftime("%A %d %B %Y") if long else d.strftime("%a %d %b")


def parse_hm(s, default: int = 0) -> int:
    m = re.fullmatch(r"\s*(\d{1,2}):?(\d{2})\s*", str(s or ""))
    if not m:
        return default
    h, mi = int(m.group(1)), int(m.group(2))
    return h * 60 + mi if h < 48 and mi < 60 else default


def fmt_hm(minutes: int) -> str:
    minutes %= 1440
    return f"{minutes // 60:02d}:{minutes % 60:02d}"
