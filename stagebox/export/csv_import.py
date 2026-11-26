"""Importing channel lists from CSV (comma, semicolon or tab separated; Excel / Google Sheets exports)."""
from __future__ import annotations

import csv
import io
from typing import TYPE_CHECKING

from stagebox.core.textinput import apply_text

if TYPE_CHECKING:
    from stagebox.core.state import State

FIELDS = ("name", "type", "box", "socket", "gear", "location", "note")


def read_csv(path: str) -> list:
    """-> list of dict rows. Raises OSError / csv.Error / UnicodeDecodeError."""
    with open(path, encoding="utf-8-sig", newline="") as f:
        text = f.read()
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    return list(csv.DictReader(io.StringIO(text), dialect=dialect))


def import_rows(s: State, rows: list) -> dict:
    """Write rows into a patch. A 'Kind' column (Input/Output) and a 'CH' column are optional.
    -> {"rows": imported, "rejected": values skipped, "outside": rows beyond the channel count}"""
    stats = {"rows": 0, "rejected": 0, "outside": 0}
    counters = {"in": 0, "out": 0}
    for raw in rows:
        r = {str(k).strip().lower(): (v or "").strip() for k, v in raw.items() if k}
        kind = "out" if r.get("kind", "input")[:1].lower() == "o" else "in"
        try:
            idx = int(r["ch"]) - 1 if r.get("ch") else counters[kind]
        except ValueError:
            idx = counters[kind]
        counters[kind] = idx + 1
        if not 0 <= idx < len(s.rows(kind)):
            stats["outside"] += 1
            continue
        stats["rows"] += 1
        for key in FIELDS:
            if key not in r or (key == "type" and kind == "in"):
                continue
            if not apply_text(s, kind, idx, key, r[key]):
                stats["rejected"] += 1
    return stats


def import_message(stats: dict) -> str:
    msg = f"Imported {stats['rows']} row(s)"
    if stats["rejected"]:
        msg += f" · {stats['rejected']} value(s) skipped (socket busy or invalid)"
    if stats["outside"]:
        msg += f" · {stats['outside']} row(s) beyond the channel count were ignored"
    return msg
