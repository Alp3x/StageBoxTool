"""Getting channel names, colours and patch onto the mixing console.

- x32_scene(): a Behringer X32 / Midas M32 scene snippet that names and colours input channels 1-32
  and mix buses 1-16. Load it in X32-Edit / M32-Edit (Scene > Import) or on the console's scene library.
  Routing is not changed: the console keeps its own input routing.
- channel_list_csv(): one row per channel with the 12-character name, colour, group, stage box socket and
  console port, for any console or editor that imports a channel list, or to type in by hand.
"""
from __future__ import annotations

import csv
import io
import re
from typing import TYPE_CHECKING

from stagebox.core.constants import NO_BOX
from stagebox.core.gear import guess_group

if TYPE_CHECKING:
    from stagebox.core.state import State

X32_NAME_LEN = 12
X32_INPUTS = 32
X32_BUSES = 16
# instrument group -> X32 colour code (OFF RD GN YE BL MG CY WH; an "i" suffix inverts)
GROUP_X32 = {"Drums": "RD", "Percussion": "RDi", "Bass": "BL", "Guitars": "GN", "Keys": "CY", "Vocals": "YE",
             "Brass/Wind": "MG", "Strings": "MGi", "Playback": "WH", "Ambience": "WHi", "Talkback": "OFF",
             "Other": "WH"}
GROUP_NAME = {"RD": "Red", "RDi": "Red (inverted)", "GN": "Green", "YE": "Yellow", "BL": "Blue", "MG": "Magenta",
              "MGi": "Magenta (inverted)", "CY": "Cyan", "WH": "White", "WHi": "White (inverted)", "OFF": "Off"}


def short_name(name: str, n: int = X32_NAME_LEN) -> str:
    """Fit a name in n characters: drop spaces in long names first, then cut."""
    t = re.sub(r"\s+", " ", name or "").strip()
    if len(t) > n:
        t = t.replace(" ", "")
    return t[:n].replace('"', "'")


def group_of(r: dict) -> str:
    return r.get("group") or guess_group(r.get("name", ""))


def x32_scene(st: State, title: str = "") -> str:
    lines = [f'#4.0# "{short_name(title or st.show_name, 32)}" "Stage Box Manager" %000000000 1']
    for i, r in enumerate(st.inputs[:X32_INPUTS]):
        name = short_name(r["name"])
        color = GROUP_X32.get(group_of(r), "WH") if name else "OFF"
        lines.append(f'/ch/{i + 1:02d}/config "{name}" 1 {color} {i + 1}')
    buses = [r for r in st.outputs if r["name"] and r.get("type", "---") in ("Aux", "---")][:X32_BUSES]
    for i, r in enumerate(buses):
        lines.append(f'/bus/{i + 1:02d}/config "{short_name(r["name"])}" 1 {"GN" if "iem" in r["name"].lower() else "CY"}')
    return "\n".join(lines) + "\n"


def channel_list_csv(st: State) -> str:
    buf = io.StringIO()
    wr = csv.writer(buf)
    wr.writerow(["Kind", "Ch", "Name", "Short name (12)", "Group", "Colour", "Stage box", "Socket", "Console port",
                 "Mic / DI", "48V", "Note"])
    for kind, label in (("in", "Input"), ("out", "Output")):
        for i, r in enumerate(st.rows(kind)):
            if not r["name"]:
                continue
            patched = r["box"] != NO_BOX and r["socket"] > 0
            g = group_of(r) if kind == "in" else ""
            text = f"{r.get('gear', '')} {r.get('note', '')}"
            p48 = "yes" if re.search(r"\b48\s?v\b|phantom|condenser|\bkm\d|\bc\d{3}|\bdi\b", text, re.I) else ""
            wr.writerow([label, i + 1, r["name"], short_name(r["name"]), g,
                         GROUP_NAME.get(GROUP_X32.get(g, ""), "") if g else "",
                         r["box"] if patched else (f"direct to {r['direct']}" if r.get("direct") else ""),
                         r["socket"] if patched else "", st.console_port(kind, i) or "", r.get("gear", ""), p48,
                         r.get("note", "")])
    return buf.getvalue()
