"""Stage zones, group positions and grouping channels for the stage plot."""
from __future__ import annotations

import re
from typing import TYPE_CHECKING

from stagebox.core.constants import BOX_COLORS, NO_BOX, PLOT_GROUPS

# Colours used when the caller passes none (the UI passes its live theme palette).
PLOT_COLORS = {"dim": "#8a8a8a", "accent": "#4f7cff"}


def box_color(box: str, fallback: str = PLOT_COLORS["dim"]) -> str:
    """Fixed colour per box letter, so box A looks the same on every page and document."""
    return BOX_COLORS[(ord(box) - 65) % len(BOX_COLORS)] if len(box) == 1 and "A" <= box <= "Z" else fallback

if TYPE_CHECKING:
    from stagebox.core.state import State


# Known stage positions mapped to a grid cell (col, row) on a 4x3 stage, upstage at the back.
STAGE_ZONES = [
    ("Drums", "Drums / riser", 1, 0), ("Riser", "Drums / riser", 1, 0),
    # Stage left/right are the performer's sides: stage LEFT is on the RIGHT of a plot drawn with the
    # audience at the bottom (the way riders draw them).
    ("Downstage Stage L", "Downstage left", 3, 2), ("Downstage Stage R", "Downstage right", 0, 2),
    ("Stage L", "Stage left", 3, 1), ("Stage R", "Stage right", 0, 1),
    ("Center", "Centre", 1.5, 1), ("Centre", "Centre", 1.5, 1),
    ("Keys", "Keys", 3, 0), ("Pit", "Pit", 1.5, 2), ("DI", "DI world", 2.5, 0),
    ("Downstage", "Downstage", 1.5, 2), ("FOH", "FOH (off stage)", 1.5, 2.6),
    ("Monitor World", "Monitors", 0, 2.4),
]


# Where an instrument group goes when nothing says otherwise (x across, y back -> front, 0..1).
GROUP_SPOTS = {"Drums": (0.5, 0.16), "Percussion": (0.28, 0.16), "Playback": (0.72, 0.12), "Bass": (0.2, 0.42),
               "Keys": (0.8, 0.36), "Guitars": (0.78, 0.6), "Brass/Wind": (0.84, 0.82), "Strings": (0.18, 0.7),
               "Vocals": (0.5, 0.82), "Ambience": (0.5, 0.97), "Talkback": (0.07, 0.97), "Other": (0.42, 0.55)}


def zone_for(location: str) -> tuple:
    """-> (x, y, label) with x, y in 0..1."""
    loc = (location or "").strip().lower()
    if not loc:
        return (0.5, 0.5, "Unplaced")
    for key, label, col, row in STAGE_ZONES:
        if key.lower() in loc:
            return ((col + 0.5) / 4.0, (row + 0.5) / 3.3, label)
    return (0.5, 0.5, location.strip())


def compute_plot(st: "State", mode: str, show_out: bool = True, colors: dict | None = None) -> tuple:
    """-> (groups for StagePlotView, members per box). Shared by the page, PDF export and the web view."""
    named = [(i, r) for i, r in enumerate(st.inputs) if r["name"]]
    clusters: dict = {}

    def add(key, x, y, label, item, member, group="", dashed=False, dy=0.0):
        c = clusters.setdefault(key, {"xy": [], "label": label, "items": [], "dashed": dashed,
                                      "members": [], "groups": {}})
        c["xy"].append((x, y))
        c["items"].append(item)
        c["members"].append((*member, dy))
        c["groups"][group] = c["groups"].get(group, 0) + 1

    for i, r in named:
        item = f"{i + 1:02d} {r['name']}" + (f" ({r['gear']})" if r.get("gear") else "")
        group = r.get("group") or ""
        if mode == "Stage positions" and r.get("pos"):
            x, y = r["pos"]
            who = r.get("player") or ""
            key = ("p", who or group, round(x, 2), round(y, 2))
            label = f"{who} · {group}" if who and group and who.lower() != group.lower() else (who or group or "Channels")
            add(key, x, y, label, item, ("in", i), group)
        elif mode == "Instrument group" or (mode == "Stage positions" and not r["location"]):
            g = group or "Other"
            x, y = GROUP_SPOTS.get(g, GROUP_SPOTS["Other"])
            add(("g", g), x, y, g, item, ("in", i), g)
        else:
            x, y, label = zone_for(r["location"])
            if label == "Unplaced" and group:
                x, y = GROUP_SPOTS.get(group, GROUP_SPOTS["Other"])
                label = group
            add(("z", label), x, y, label, item, ("in", i), group)
    if show_out:
        for i, r in enumerate(st.outputs):
            if not r["name"]:
                continue
            item = f"OUT {i + 1:02d} {r['name']}"
            if mode == "Stage positions" and r.get("pos"):
                x, y = r["pos"]
                who = r.get("player") or re.sub(r"\s+[LR]$", "", r["name"])
                add(("o", who, round(x, 2), round(y, 2)), x, min(1.0, y + 0.06), f"Monitor · {who}", item,
                    ("out", i), "", True, 0.06)
            elif r.get("location"):
                x, y, label = zone_for(r["location"])
                add(("oz", label), x, min(1.0, y + 0.08), f"Monitors · {label}", item, ("out", i), "", True, 0.08)
    groups, members_out = [], []
    for c in sorted(clusters.values(), key=lambda c: (c["dashed"], c["label"])):
        x = sum(p_[0] for p_ in c["xy"]) / len(c["xy"])
        y = sum(p_[1] for p_ in c["xy"]) / len(c["xy"])
        main = max(c["groups"], key=c["groups"].get) if c["groups"] else ""
        color = ((colors or PLOT_COLORS)["dim"] if c["dashed"] else
                 BOX_COLORS[PLOT_GROUPS.index(main) % len(BOX_COLORS)] if main in PLOT_GROUPS else (colors or PLOT_COLORS)["accent"])
        groups.append((x, y, c["label"], c["items"], color, c["dashed"]))
        members_out.append(c["members"])

    return groups, members_out


def plot_boxes(st: "State", members: list, colors: dict | None = None) -> tuple:
    """-> (markers [(letter, x, y, colour, "used/total")], links [set of box letters per plot group])."""
    used = st.used_map()
    markers = []
    for b in st.box_ids:
        x, y = st.box_pos(b)
        n = sum(1 for (bb, _s) in used if bb == b)
        markers.append((b, x, y, box_color(b, (colors or PLOT_COLORS)["dim"]), f"{n}/{st.n_sockets}", st.box_is_auto(b)))
    if st.desk.get("on"):
        n = sum(1 for r in st.inputs + st.outputs if r.get("direct") == "MON")
        x, y = st.desk["pos"]
        markers.append(("MON", x, y, (colors or PLOT_COLORS)["accent"], f"{n} local", False))
    links = []
    for mem in members:
        letters = set()
        for kind, i, _dy in mem:
            r = st.rows(kind)[i]
            if r.get("direct") == "MON":
                letters.add("MON")
            elif r["box"] != NO_BOX and r["socket"] > 0:
                letters.add(r["box"])
        links.append(letters)
    return markers, links
