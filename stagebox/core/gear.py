"""Classifying microphones, DIs and wireless gear, and the equipment list."""
from __future__ import annotations

import re
from typing import TYPE_CHECKING

from stagebox.core.constants import CAT_ORDER

if TYPE_CHECKING:
    from stagebox.core.state import State


_BRANDS = re.compile(r"\b(shure|sennheiser|audix|akg|audio[\s-]?technica|neumann|beyer\w*|electro[\s-]?voice|ev|"
                     r"radial|bss|klark|countryman|dpa|rode|telefunken|heil|avalon)\b", re.I)


_WIRELESS = re.compile(r"\b(wireless|wir|ur\d|ulx\w*|qlx\w*|axient|ad\d|slx\w*|ew\s?\d+|skm|psm|rf)\b", re.I)


_DI = re.compile(r"\b(d\.?i\.?|di\s?box|j48|ar[\s-]?133|pro\s?di|pro\s?48|dn100|adb|radial|stereo\s?di|passive\s?di|"
                 r"active\s?di)\b", re.I)


_LINE = re.compile(r"^\s*(xlr|line|jack|cable|cabo|direct\w*|directo)\s*$", re.I)


_ARTIST = re.compile(r"artist|artista|\(\*\)|band\s?own", re.I)


_STANDS = [("Tall boom stand", re.compile(r"\b(tall|gra(nde)?|grande|big|high|alto)\b", re.I)),
           ("Short boom stand", re.compile(r"\b(short|peq(ueno)?|pequeno|small|low|baixo)\b", re.I)),
           ("Clip / drum mount", re.compile(r"\b(clip|clamp|mount|garra)\b", re.I))]


def gear_kind(g: str) -> tuple:
    """-> (category, display name) for one Mic / DI cell."""
    g = (g or "").strip()
    if not g:
        return ("", "")
    if _ARTIST.search(g):
        return ("Provided by artist", "Artist's own")
    if _LINE.match(g):
        return ("Lines", "XLR / line")
    if _WIRELESS.search(g):
        model = re.sub(r"\s+", " ", _BRANDS.sub("", re.sub(r"\(.*?\)", "", g))).strip(" –-*")
        return ("Wireless", model or g)
    if _DI.search(g) and not re.search(r"\b(sm|beta|e\d{3}|md|km|c\d{3})", g, re.I):
        return ("DI boxes", re.sub(r"\s+", " ", _BRANDS.sub("", g)).strip() or "DI")
    model = re.sub(r"\(.*?\)", "", g)
    model = re.sub(r"\s+", " ", _BRANDS.sub("", model)).strip(" –-*/")
    return ("Microphones", model or g)


def _out_count(name: str) -> tuple:
    """Monitor outputs -> (category, units). '4 x MON' counts four wedges."""
    low = name.lower()
    m = re.search(r"(\d+)\s*x\s*(mon|wedge|sub|fill)", low)
    n = int(m.group(1)) if m else 1
    if re.search(r"\b(iem|in[\s-]?ear|ear)\b", low):
        return ("In-ear mixes", 1)
    if re.search(r"\bsub\b|sub-?grave", low):
        return ("Subs", n)
    if "fill" in low or re.search(r"\bsf\b", low):
        return ("Side / drum fills", n)
    if re.search(r"\b(mon|wedge|monitor|cunha)\b", low):
        return ("Wedges", n)
    if re.search(r"\b(xlr|line|out)\b", low):
        return ("Line outputs", n)
    return ("Other outputs", 1)


def equipment_for(st: "State") -> dict:
    """{(category, item): count} for one act."""
    out: dict = {}

    def bump(cat, item, n=1):
        out[(cat, item)] = out.get((cat, item), 0) + n
    for r in st.inputs:
        if not r["name"]:
            continue
        cat, item = gear_kind(r.get("gear", ""))
        if cat:
            # the same model written differently ("SM58", "Shure Sm58") counts as one
            bump(cat, item.upper() if cat == "Microphones" and len(item) <= 12 else item)
        text = f"{r.get('note', '')} {r.get('gear', '')}"
        if re.search(r"\b48\s?v\b|phantom", text, re.I) and not re.search(r"\b(no|sem|without|off)\s*48\s?v", text, re.I):
            bump("Power", "48V phantom channels")
        stand = next((lbl for lbl, pat in _STANDS if re.search(r"stand|trip|tripé", r.get("note", ""), re.I)
                      and pat.search(r.get("note", ""))), "")
        if stand:
            bump("Stands", stand)
    seen_pairs = set()
    for r in st.outputs:
        if not r["name"]:
            continue
        base = re.sub(r"\s+[LR]$", "", r["name"]).strip()
        cat, n = _out_count(base)
        if (cat, base) in seen_pairs:              # a stereo pair is one mix / one set of boxes
            continue
        seen_pairs.add((cat, base))
        bump(cat, "count", n)
    return out


# ---- instrument group from a channel name (for console colours when the rider gave none) ----
_GROUP_WORDS = [
    ("Drums", r"kick|bd|bass\s?drum|snare|snr|sn|tom|hi-?hat|hh|oh|overhead|ride|crash|cymbal|drum|room"),
    ("Percussion", r"perc|conga|bongo|cajon|shaker|timbal|cowbell|tamb"),
    ("Bass", r"bass|bs|baixo|bajo"),
    ("Guitars", r"gtr|guitar|git|guit|acoustic|ac\s?gtr|guitarra"),
    ("Keys", r"keys?|kbd|piano|synth|organ|rhodes|wurli|teclado"),
    ("Vocals", r"vox|vocals?|voc|voice|bv|bgv|singer|mc|voz|coro"),
    ("Brass/Wind", r"sax|trumpet|tpt|trombone|tbn|brass|horn|flute|clarinet"),
    ("Strings", r"violin|vln|viola|cello|string"),
    ("Playback", r"playback|pb|track|click|laptop|stems"),
    ("Talkback", r"tb|talk\s?back"),
    ("Ambience", r"amb|audience|crowd"),
]
_GROUP_RES = [(g, re.compile(rf"\b({w})\b", re.I)) for g, w in _GROUP_WORDS]


def guess_group(name: str) -> str:
    low = name or ""
    if re.search(r"\b(tb|talk\s?back)\b", low, re.I):          # "TB Vox" is talkback, not a vocal
        return "Talkback"
    for g, rx in _GROUP_RES:
        if rx.search(low):
            return g
    return "Other"


# ---- equipment: what changes between two acts, and what the event owns ----
def equipment_delta(prev: "State", nxt: "State") -> list:
    """Gear to swap at a changeover: [(category, item, count before, count after)] where they differ,
    sorted by category order then item."""
    a, b = equipment_for(prev), equipment_for(nxt)
    rows = [(k[0], k[1], a.get(k, 0), b.get(k, 0)) for k in set(a) | set(b) if a.get(k, 0) != b.get(k, 0)]
    order = {c: i for i, c in enumerate(CAT_ORDER)}
    return sorted(rows, key=lambda r: (order.get(r[0], 99), r[1].lower()))


def parse_inventory(text: str) -> dict:
    """'SM58 = 12' / 'SM58: 12' / '12 x SM58' / '12 SM58' lines -> {item (as equipment_for names it): count}."""
    out: dict = {}
    for line in (text or "").splitlines():
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        m = re.fullmatch(r"(.+?)\s*[=:]\s*(\d+)", line) or re.fullmatch(r"(\d+)\s*[x×]?\s+(.+)", line)
        if not m:
            continue
        item, n = (m.group(1), m.group(2)) if not m.group(1).isdigit() else (m.group(2), m.group(1))
        cat, name = gear_kind(item.strip())
        key = name.upper() if cat == "Microphones" and len(name) <= 12 else name
        out[key] = out.get(key, 0) + int(n)
    return out


def peak_need(doc) -> dict:
    """{item: (count, where)} the most of each item needed at one time. Acts on one stage are sequential, so a
    stage needs the maximum over its acts; stages on the same day run at once, so their needs add up."""
    best: dict = {}
    for di in range(len(doc.days)):
        per_stage: dict = {}
        for a in doc.acts:
            if a.day != di or a.status == "Cancelled":
                continue
            for (_cat, item), n in equipment_for(a.state).items():
                if item == "count":
                    continue
                cur = per_stage.setdefault(a.stage, {}).get(item, (0, ""))
                if n > cur[0]:
                    per_stage[a.stage][item] = (n, a.name)
        total: dict = {}
        for stage, items in per_stage.items():
            for item, (n, who) in items.items():
                t = total.setdefault(item, [0, []])
                t[0] += n
                t[1].append(f"{who} ({stage})")
        for item, (n, where) in total.items():
            if n > best.get(item, (0, ""))[0]:
                best[item] = (n, f"{doc.day_label(di)}: " + ", ".join(where))
    return best


def shortages(doc, inventory: dict) -> list:
    """[(item, needed, owned, where)] for items the inventory lists but has too few of."""
    need = peak_need(doc)
    return sorted([(item, n, inventory[item], where) for item, (n, where) in need.items()
                   if item in inventory and n > inventory[item]], key=lambda r: r[0].lower())
