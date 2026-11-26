"""Changeover analysis between acts, aligning patches and schedule checks."""
from __future__ import annotations

from typing import TYPE_CHECKING

from stagebox.core.constants import NO_BOX
from stagebox.core.state import tag_of
from stagebox.core.timeutil import fmt_hm

if TYPE_CHECKING:
    from stagebox.core.similarity import Similarity
    from stagebox.core.state import State
    from stagebox.doc.document import Doc


def _lbl(st: "State", owner) -> str:
    kind, i = owner
    return f"{tag_of(kind)}{i + 1:02d} {st.rows(kind)[i]['name'] or '(unnamed)'}"


def analyse_changeover(a: "State", b: "State", sim: Similarity, thr: float = 0.75,
                       co_base: float = 10, co_per: float = 1.0) -> dict:
    """What has to happen at the stage boxes to go from patch `a` to patch `b`."""
    ua, ub = a.used_map(), b.used_map()
    ids = sorted(set(a.boxes) | set(b.boxes))
    nsock = max(a.n_sockets, b.n_sockets)
    a_items = [(k, o, a.rows(o[0])[o[1]]["name"]) for k, o in ua.items()]
    b_items = [(k, o, b.rows(o[0])[o[1]]["name"]) for k, o in ub.items()]

    def best(name: str, kind: str, items: list, skip_key):
        top = None
        for k, o, nm in items:
            if k == skip_key or o[0] != kind:
                continue
            sc = sim.score(name, nm)
            if sc >= thr and (top is None or sc > top[0]):
                top = (sc, k)
        return top

    rows, counts = [], {"keep": 0, "change": 0, "plug": 0, "unplug": 0, "switch": 0}
    for bx in ids:
        for s in range(1, nsock + 1):
            key = (bx, s)
            oa, ob = ua.get(key), ub.get(key)
            ma = a.mode(bx, s) if bx in a.boxes and s <= a.n_sockets else None
            mb = b.mode(bx, s) if bx in b.boxes and s <= b.n_sockets else None
            sw = f"{ma} → {mb}" if (ma and mb and ma != mb and (oa or ob)) else ""
            if not oa and not ob:
                continue
            ra = a.rows(oa[0])[oa[1]] if oa else None
            rb = b.rows(ob[0])[ob[1]] if ob else None
            score, note = 0.0, ""
            if oa and ob:
                score = sim.score(ra["name"], rb["name"]) if oa[0] == ob[0] else 0.0
                if score >= thr:
                    action = "keep"
                    if ra["name"].strip().lower() != rb["name"].strip().lower():
                        note = "same source, relabel"
                else:
                    action = "change"
                    if score >= 0.5:
                        note = f"similar but not identical ({int(score * 100)}%)"
            elif oa:
                action = "unplug"
                if mb is None:
                    note = "socket not available in next act's setup"
            else:
                action = "plug"
            if action != "keep":
                if oa:
                    h = best(ra["name"], oa[0], b_items, key)
                    if h:
                        note = (note + "; " if note else "") + f"“{ra['name']}” continues at {h[1][0]} S{h[1][1]:02d} in the next act"
                if ob:
                    h = best(rb["name"], ob[0], a_items, key)
                    if h:
                        note = (note + "; " if note else "") + f"same source was at {h[1][0]} S{h[1][1]:02d} in the previous act"
            counts[action] += 1
            counts["switch"] += bool(sw)
            rows.append({"box": bx, "socket": s, "action": action, "switch": sw,
                         "from": _lbl(a, oa) if oa else "", "to": _lbl(b, ob) if ob else "",
                         "kind": (ob or oa)[0], "score": score, "note": note})
    needed = counts["change"] + counts["plug"] + counts["unplug"]
    return {"rows": rows, "counts": counts, "needed": needed, "estimate": round(co_base + co_per * needed)}


def align_to_previous(prev: "State", nxt: "State", sim: Similarity, thr: float = 0.75) -> dict:
    """Re-patch `nxt` so sources that also exist in `prev` sit on the same sockets, and new sources
    reuse sockets that `prev` no longer needs. Mutates `nxt` (call it inside Doc.edit)."""
    prev_used = prev.used_map()
    chans = [(k, i) for k in ("in", "out") for i, r in enumerate(nxt.rows(k)) if r["box"] != NO_BOX and r["socket"] > 0]
    orig = {(k, i): (nxt.rows(k)[i]["box"], nxt.rows(k)[i]["socket"]) for k, i in chans}
    for k, i in chans:
        nxt.unpatch(k, i)
    edges = []
    for k, i in chans:
        name = nxt.rows(k)[i]["name"]
        for (bx, s), (pk, pi) in prev_used.items():
            if pk != k or bx not in nxt.boxes or s > nxt.n_sockets:
                continue
            sc = sim.score(name, prev.rows(pk)[pi]["name"])
            if sc >= thr:
                edges.append((sc + (0.001 if orig[(k, i)] == (bx, s) else 0.0), k, i, bx, s))
    edges.sort(reverse=True)
    done_ch: set = set()
    taken: set = set()
    for _sc, k, i, bx, s in edges:
        if (k, i) in done_ch or (bx, s) in taken:
            continue
        want = "IN" if k == "in" else "OUT"
        if nxt.mode(bx, s) != want:
            if s <= nxt.fixed_in:
                continue
            nxt.boxes[bx]["socket_mode"][s - 1] = want
        nxt.patch(k, i, bx, s)
        done_ch.add((k, i))
        taken.add((bx, s))
    used = dict(nxt.used_map())
    unplaced = 0
    for k, i in chans:
        if (k, i) in done_ch:
            continue
        want = "IN" if k == "in" else "OUT"
        cand = [(bx, s) for bx in nxt.box_ids for s in range(1, nxt.n_sockets + 1) if nxt.socket_free(k, bx, s, used)]
        cand.sort(key=lambda c: (0 if c in prev_used else (1 if c == orig[(k, i)] else 2), nxt.box_ids.index(c[0]), c[1]))
        if not cand:                                            # last resort: flip an unused switchable socket
            for bx in nxt.box_ids:
                for s in range(nxt.fixed_in + 1, nxt.n_sockets + 1):
                    if (bx, s) not in used and nxt.mode(bx, s) != want:
                        nxt.boxes[bx]["socket_mode"][s - 1] = want
                        cand = [(bx, s)]
                        break
                if cand:
                    break
        if cand:
            bx, s = cand[0]
            nxt.patch(k, i, bx, s)
            used[(bx, s)] = (k, i)
        else:
            unplaced += 1
    nxt.invalidate()
    final = nxt.used_map()
    for bx in set(nxt.boxes) & set(prev.boxes):                 # unused switchable sockets: copy the previous mode
        for s in range(nxt.fixed_in + 1, min(nxt.n_sockets, prev.n_sockets) + 1):
            if (bx, s) not in final:
                nxt.boxes[bx]["socket_mode"][s - 1] = prev.mode(bx, s)
    return {"placed": len(chans) - unplaced, "unplaced": unplaced}


def schedule_analysis(doc: "Doc") -> dict:
    """{(from_id, to_id): analysis} for every pair of neighbouring acts on the same stage and day."""
    out: dict = {}
    sim, ev = doc.similarity(), doc.ev
    groups: dict = {}
    for a in doc.sorted_acts():
        groups.setdefault((a.day, a.stage), []).append(a)
    for acts in groups.values():
        for p, n in zip(acts, acts[1:]):
            res = analyse_changeover(p.state, n.state, sim, 0.75, ev["co_base"], ev["co_per"])
            res["gap"] = n.span()[0] - p.span()[1]
            out[(p.id, n.id)] = res
    return out


def schedule_problems(doc: "Doc", analysis: dict | None = None) -> list:
    """[(level, act_id, text)] overlaps and changeovers that do not fit in the gap."""
    res = []
    analysis = analysis if analysis is not None else schedule_analysis(doc)
    byid = {a.id: a for a in doc.acts}
    for (pid, nid), r in analysis.items():
        p, n = byid[pid], byid[nid]
        if r["gap"] < 0:
            res.append(("error", nid, f"{n.name} starts {-r['gap']} min before {p.name} ends ({n.stage}, {doc.day_label(n.day)})"))
        elif r["gap"] < r["estimate"]:
            res.append(("warn", nid, f"{p.name} → {n.name}: gap {r['gap']} min but the changeover needs about {r['estimate']} min"))
    return res


def auto_schedule(doc, start0: int) -> None:
    """Re-time every act: per day and stage, the first act starts at start0 (minutes) and each next act
    starts when the previous one ends plus its estimated changeover. Durations are kept.
    `doc` is anything with .days, .acts, .ev, .similarity() and .sorted_acts() (the Doc)."""
    sim = doc.similarity()
    for di in range(len(doc.days)):
        by_stage: dict = {}
        for a in doc.sorted_acts():
            if a.day == di:
                by_stage.setdefault(a.stage, []).append(a)
        for acts in by_stage.values():
            t = start0
            prev = None
            for a in acts:
                if prev is not None:
                    t += analyse_changeover(prev.state, a.state, sim, 0.75, doc.ev["co_base"], doc.ev["co_per"])["estimate"]
                dur = a.span()[1] - a.span()[0]
                a.start, a.end = fmt_hm(t), fmt_hm(t + dur)
                t += dur
                prev = a
