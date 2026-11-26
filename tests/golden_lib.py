"""Builds a realistic sample festival and records what the logic produces.

`compute(m)` takes any namespace that exposes the app's names (the original single file
module, or `tests.compat` for the package) so both can be compared against the same golden file.
"""
from __future__ import annotations

import json

BANDS = {
    "The Loud Ones": {
        "in": [("Kick In", "Beta 91", "Drums", "Drums"), ("Kick Out", "Beta 52", "Drums", "Drums"),
               ("Snare Top", "SM57", "Drums", "Drums"), ("Snare Bottom", "e604", "Drums", "Drums"),
               ("Hi-Hat", "SM81", "Drums", "Drums"), ("Tom 1", "e604", "Drums", "Drums"),
               ("Floor Tom", "e604", "Drums", "Drums"), ("OH L", "KM184", "Drums", "Drums"),
               ("OH R", "KM184", "Drums", "Drums"), ("Bass DI", "Radial DI", "Stage R", "Bass"),
               ("Gtr L", "SM57", "Stage L", "Guitars"), ("Gtr R", "e906", "Stage L", "Guitars"),
               ("Keys L", "DI", "Stage L", "Keys"), ("Keys R", "DI", "Stage L", "Keys"),
               ("Lead Vox", "ULXD wireless", "Center", "Vocals"), ("BV 1", "SM58", "Stage R", "Vocals"),
               ("BV 2", "SM58 48V", "Stage L", "Vocals"), ("TB Mon", "SM58", "Monitor World", "Talkback"),
               ("FOH Talkback", "SM58", "FOH", "Talkback")],
        "out": [("IEM 1", "PSM1000", "Center", "Aux"), ("IEM 2", "PSM1000", "Stage L", "Aux"),
                ("Wedge 1", "", "Center", "Aux"), ("Wedge 2", "", "Stage R", "Aux"),
                ("Drum Fill", "", "Drums", "Aux"), ("Side Fill L", "", "Stage L", "Aux"),
                ("Side Fill R", "", "Stage R", "Aux"), ("Record L", "", "FOH", "Record")],
    },
    "Quiet Duo": {
        "in": [("Acoustic DI", "Radial DI", "Stage L", "Guitars"), ("Acoustic Mic", "KM184", "Stage L", "Guitars"),
               ("Vox 1", "SM58", "Center", "Vocals"), ("Vox 2", "SM58", "Center", "Vocals"),
               ("Bass Drum", "D112", "Drums", "Drums"), ("Playback L", "DI", "Stage R", "Playback")],
        "out": [("Wedge 1", "", "Center", "Aux"), ("Wedge 2", "", "Center", "Aux"), ("IEM 3", "G4", "Stage L", "Aux")],
    },
    "Brass Machine": {
        "in": [("Kick", "Beta 91", "Drums", "Drums"), ("Snare", "SM57", "Drums", "Drums"),
               ("Trumpet", "MD421", "Stage L", "Brass/Wind"), ("Trombone", "MD421", "Stage L", "Brass/Wind"),
               ("Sax", "Beta 98 wireless", "Stage R", "Brass/Wind"), ("Lead Vocal", "SM58", "Center", "Vocals"),
               ("Guitar Left", "SM57", "Stage R", "Guitars")],
        "out": [("Wedge 1", "", "Center", "Aux"), ("Wedge 2", "", "Stage L", "Aux"), ("Wedge 3", "", "Stage R", "Aux")],
    },
}


def fill(m, st, band: str) -> None:
    spec = BANDS[band]
    st.show_name = band
    for i, (name, gear, loc, group) in enumerate(spec["in"]):
        r = st.inputs[i]
        r.update(name=name, gear=gear, location=loc, group=group)
    for i, (name, gear, loc, typ) in enumerate(spec["out"]):
        r = st.outputs[i]
        r.update(name=name, gear=gear, location=loc, type=typ)
    st.inputs[2]["pos"] = [0.48, 0.18]
    st.invalidate()


def build_doc(m):
    doc = m.Doc()
    doc.ev.update(name="Summer Fest", venue="Riverside Park", co_base=10, co_per=1.0,
                  stages=["Main Stage", "Second Stage"], aliases="bd, kick drum, bass drum")
    doc.days = [{"date": "2026-07-10", "label": "Friday"}, {"date": "2026-07-11", "label": "Saturday"}]
    slots = [("The Loud Ones", 0, "Main Stage", "18:00", "19:00"), ("Quiet Duo", 0, "Main Stage", "19:15", "19:45"),
             ("Brass Machine", 0, "Main Stage", "20:00", "21:00"), ("Quiet Duo", 1, "Second Stage", "17:00", "17:40")]
    acts = []
    for band, day, stage, start, end in slots:
        st = m.State()
        fill(m, st, band)
        a = m.Act(state=st, day=day, stage=stage, start=start, end=end, status="Confirmed")
        acts.append(a)
    doc.acts = acts
    doc.cur = 0
    for idx, a in enumerate(doc.acts):
        st = a.state
        st.auto_patch("in", [i for i, r in enumerate(st.inputs) if r["name"]], desk=True, switch_sockets=True)
        st.auto_patch("out", [i for i, r in enumerate(st.outputs) if r["name"]], desk=True, switch_sockets=True)
        a.id = f"acade{idx:03d}"
    doc.notify()
    return doc


def compute(m) -> dict:
    doc = build_doc(m)
    sim = doc.similarity()
    out: dict = {}
    out["file"] = json.loads(json.dumps(strip_volatile(doc.file_data())))
    out["issues"] = [[list(x) for x in a.state.issues()] for a in doc.acts]
    out["auto_boxes"] = [a.state.auto_box_positions() for a in doc.acts]
    out["changeover"] = {f"{k[0]}>{k[1]}": v for k, v in m.schedule_analysis(doc).items()}
    out["problems"] = [list(p) for p in m.schedule_problems(doc)]
    pairs = [("Kick", "BD"), ("Gtr L", "Guitar Left"), ("Kick In", "Kick Out"), ("Snare", "Snare Top"),
             ("Vox 1", "Vox 2"), ("OH L", "Overhead Left"), ("Lead Vox", "Lead Vocal"), ("Bass Drum", "Kick")]
    out["similarity"] = {f"{a}|{b}": round(sim.score(a, b), 4) for a, b in pairs}
    st2 = m.State()
    st2.restore(doc.acts[2].state.snapshot())
    m.align_to_previous(doc.acts[0].state, st2, sim)
    out["aligned"] = json.loads(json.dumps(st2.to_json()))
    out["equipment"] = [sorted([list(k) + [v] for k, v in m.equipment_for(a.state).items()]) for a in doc.acts]
    out["txt"] = m.build_project_txt(doc)
    out["csv"] = m.build_csv(doc)
    out["diff"] = m.diff_states(doc.acts[0].state, doc.acts[1].state)
    # load/save round trip
    d2 = m.Doc()
    d2.load(json.loads(json.dumps(doc.file_data())), None)
    out["roundtrip_equal"] = strip_volatile(d2.file_data()) == strip_volatile(doc.file_data())
    return out


def strip_volatile(data: dict) -> dict:
    data = json.loads(json.dumps(data))
    data.pop("app_version", None)
    return data
