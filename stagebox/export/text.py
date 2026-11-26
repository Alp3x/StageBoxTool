"""Plain-text and CSV exports."""
from __future__ import annotations

import csv
import io
from typing import TYPE_CHECKING

from stagebox.core.constants import NO_BOX
from stagebox.core.state import tag_of

if TYPE_CHECKING:
    from stagebox.core.state import State
    from stagebox.doc.document import Doc


def build_txt(st: State, title: str | None = None) -> str:
    w = 92
    L = [f"PATCH LIST - {title or st.show_name}", "=" * w, "", "STAGE BOXES", "-" * w]
    used = st.used_map()
    for b in st.box_ids:
        L.append(f"[{b}] {st.boxes[b]['name']}")
        for s in range(1, st.n_sockets + 1):
            owner = used.get((b, s))
            if owner:
                kind, i = owner
                r = st.rows(kind)[i]
                what = f"{tag_of(kind)}{i + 1:02d} {r['name']}" + (f"  [{r['location']}]" if r["location"] else "")
            else:
                what = "-"
            L.append(f"   S{s:02d} {st.mode(b, s):<3}  {what}")
        L.append("")
    L += ["INPUTS", "-" * w, f"{'CH':<4} {'NAME':<26} {'PATCH':<8} {'DIR':<4} {'LOCATION':<18} NOTE"]
    for i, r in enumerate(st.inputs):
        p = f"{r['box']}{r['socket']:02d}" if r["box"] != NO_BOX and r["socket"] else "-"
        d = st.mode(r["box"], r["socket"]) if p != "-" else ""
        L.append(f"{i + 1:<4} {r['name']:<26} {p:<8} {d:<4} {r['location']:<18} {r['note']}")
    L += ["", "OUTPUTS", "-" * w, f"{'OUT':<4} {'NAME':<26} {'TYPE':<13} {'PATCH':<8} {'LOCATION':<18} NOTE"]
    for i, r in enumerate(st.outputs):
        p = f"{r['box']}{r['socket']:02d}" if r["box"] != NO_BOX and r["socket"] else "-"
        t = "" if r["type"] == "---" else r["type"]
        L.append(f"{i + 1:<4} {r['name']:<26} {t:<13} {p:<8} {r['location']:<18} {r['note']}")
    return "\n".join(L) + "\n"


def build_project_txt(doc: "Doc") -> str:
    ev = doc.ev
    out = [f"EVENT: {ev['name']}", "=" * 92]
    for f, k in [("venue", "Venue"), ("client", "Client"), ("producer", "Production mgr"), ("foh", "FOH"),
                 ("monitors", "Monitors"), ("prepared_by", "Prepared by"), ("revision", "Revision")]:
        if ev.get(f):
            out.append(f"{k}: {ev[f]}")
    out.append("")
    for di in range(len(doc.days)):
        acts = [a for a in doc.sorted_acts() if a.day == di]
        if not acts:
            continue
        out += [f"--- {doc.day_label(di)} ---"]
        for a in acts:
            out.append(f"  {a.start}-{a.end}  {a.name}  [{a.stage}] ({a.status})")
        out.append("")
    for a in doc.sorted_acts():
        out += ["", "#" * 92, f"ACT: {a.name}  —  {doc.day_label(a.day)}  {a.start}-{a.end}  [{a.stage}]", ""]
        out.append(build_txt(a.state, a.name))
    return "\n".join(out)


def build_csv(doc: "Doc") -> str:
    buf = io.StringIO()
    wr = csv.writer(buf)
    wr.writerow(["Act", "Day", "Stage", "Start", "End", "Kind", "CH", "Name", "Type", "Box", "Socket", "Dir", "Gear", "Location", "Note"])
    for a in doc.sorted_acts():
        st = a.state
        day = doc.days[a.day]["date"] if a.day < len(doc.days) else ""
        for kind, label in (("in", "Input"), ("out", "Output")):
            for i, r in enumerate(st.rows(kind)):
                if not (r["name"] or r["box"] != NO_BOX):
                    continue
                patched = r["box"] != NO_BOX and r["socket"] > 0
                wr.writerow([a.name, day, a.stage, a.start, a.end, label, i + 1, r["name"],
                             "" if r.get("type", "---") == "---" else r.get("type", ""),
                             r["box"] if r["box"] != NO_BOX else "", r["socket"] or "",
                             st.mode(r["box"], r["socket"]) if patched else "", r.get("gear", ""),
                             r["location"], r["note"]])
    return buf.getvalue()
