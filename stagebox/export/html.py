"""HTML documents (patch sheets, event documents) used for print and PDF."""
from __future__ import annotations

import html
import time
from typing import TYPE_CHECKING

from stagebox.core.changeover import analyse_changeover, schedule_analysis
from stagebox.core.constants import ACTION_INFO, NO_BOX
from stagebox.core.rf import rf_rows
from stagebox.core.stage import box_color
from stagebox.core.state import tag_of
from stagebox.core.timeutil import fmt_date
from stagebox.ui.plot import _PLOT_REFS
from stagebox.version import APP_NAME, APP_VERSION

if TYPE_CHECKING:
    from stagebox.core.state import State
    from stagebox.doc.document import Doc


PRINT_COLORS = dict(bg="#ffffff", text="#1a1a1a", border="#b9b9b9", head="#f0f0f0", dim="#6b6b6b",
                    inbg="#cfe38a", outbg="#ffc58c", accent="#2b6a7a", soft="#f6f6f4")


SCREEN_COLORS_KEY = ("bg", "text", "border", "head", "dim", "inbg", "outbg", "accent", "soft")


def esc(x) -> str:
    return html.escape(str(x))


def _doc_css(c: dict) -> str:
    return f"""<style>
      body {{ background-color:{c['bg']}; color:{c['text']}; font-family:'Helvetica','Arial',sans-serif; font-size:9pt; }}
      h1 {{ font-size:20pt; margin:0 0 2pt 0; color:{c['accent']}; }}
      h2 {{ font-size:13pt; margin:16pt 0 6pt 0; color:{c['accent']}; }}
      h3 {{ font-size:11pt; margin:12pt 0 4pt 0; }}
      th {{ background-color:{c['head']}; text-align:left; font-size:8pt; padding:3pt; }}
      td {{ padding:3pt; }}
      .dim {{ color:{c['dim']}; }}
      .small {{ font-size:8pt; }}
    </style>"""


def _patch(r: dict) -> str:
    if r.get("direct"):
        return f"{r['direct']} desk (local)"
    return f"{r['box']} S{r['socket']:02d}" if r["box"] != NO_BOX and r["socket"] > 0 else "–"


def box_route(st: State, b: str) -> str:
    """' · into Box A · Dante from 33' — how a box reaches the desk."""
    parts = []
    if st.box_parent(b):
        parts.append(f"into {st.boxes[st.box_parent(b)]['name']}")
    link = st.box_link(b)
    if link["start"] or link["type"] != "Analog multicore":
        parts.append(link["type"] + (f" from {link['start']}" if link["start"] else ""))
    return "".join(" · " + p for p in parts)


def rf_table_html(st: State, c: dict) -> str:
    rows = rf_rows(st)
    if not rows:
        return ""
    out = ["<h3>RF list</h3>", f'<table width="100%" cellspacing="0" cellpadding="3" border="1" bordercolor="{c["border"]}" '
           'style="border-collapse:collapse;"><tr><th>Ch</th><th>Name</th><th>System</th><th>MHz</th>'
           '<th>Group / ch</th><th>Batteries</th></tr>']
    for k, i in rows:
        r = st.rows(k)[i]
        out.append(f"<tr><td>{tag_of(k)}{i + 1:02d}</td><td>{esc(r['name'])}</td><td>{esc(r.get('gear', ''))}</td>"
                   f"<td><b>{esc(r.get('freq', ''))}</b></td><td>{esc(r.get('rfgroup', ''))}</td><td>{esc(r.get('batt', ''))}</td></tr>")
    return "".join(out) + "</table>"


def box_tables_html(st: State, c: dict, ink: str = "#1d2021") -> str:
    used = st.used_map()

    def cell_box(b: str) -> str:
        bd = st.boxes[b]
        rows = [f'<tr><td colspan="4" bgcolor="{box_color(b)}" style="padding:5pt;color:{ink};">'
                f'<b style="font-size:11pt;">{esc(bd["name"])}</b> &nbsp;({b}){esc(box_route(st, b))}</td></tr>']
        for s in range(1, st.n_sockets + 1):
            mode = st.mode(b, s)
            bg = c["inbg"] if mode == "IN" else c["outbg"]
            owner = used.get((b, s))
            if owner:
                kind, i = owner
                r = st.rows(kind)[i]
                chan = f"<b>{tag_of(kind)}{i + 1:02d}</b> {esc(r['name'] or '(unnamed)')}"
                loc = esc(r["location"])
            else:
                chan, loc = '<span class="dim">–</span>', ""
            rows.append(f'<tr><td width="13%" bgcolor="{bg}" style="color:{ink};"><b>S{s:02d}</b></td>'
                        f'<td width="10%" bgcolor="{bg}" style="color:{ink};font-size:7pt;">{mode}</td>'
                        f'<td width="47%">{chan}</td><td width="30%" class="dim">{loc}</td></tr>')
        return (f'<table width="100%" cellspacing="0" cellpadding="3" border="1" bordercolor="{c["border"]}" '
                f'style="border-collapse:collapse;">{"".join(rows)}</table>')

    out = []
    for g in range(0, len(st.box_ids), 2):
        grp = st.box_ids[g:g + 2]
        out.append("<table width='100%' cellspacing='8' cellpadding='0'><tr>"
                   + "".join(f'<td width="50%" valign="top">{cell_box(b)}</td>' for b in grp)
                   + ("<td></td>" if len(grp) == 1 else "") + "</tr></table>")
    return "".join(out)


def channel_lists_html(st: State, c: dict) -> str:
    bc = c["border"]
    plot = ""
    if c is PRINT_COLORS and any(r["name"] for r in st.inputs):
        key = f"plot:{len(_PLOT_REFS) + 1}"
        _PLOT_REFS[key] = st
        plot = f'<h3 style="page-break-before:always;">Stage plot — {esc(st.show_name)}</h3><p><img src="{key}" width="680"></p>'

    out = [f'<table width="100%" cellspacing="0" cellpadding="3" border="1" bordercolor="{bc}" '
           'style="border-collapse:collapse;"><tr><th>CH</th><th>Name</th><th>Patch</th><th>Dir</th>'
           '<th>Mic / DI</th><th>Location</th><th>Note</th></tr>']
    for i, r in enumerate(st.inputs):
        if not (r["name"] or r["note"] or r["location"] or r.get("gear") or r["box"] != NO_BOX):
            continue
        d = st.mode(r["box"], r["socket"]) if r["box"] != NO_BOX and r["socket"] > 0 else ""
        out.append(f"<tr><td><b>{i + 1:02d}</b></td><td>{esc(r['name'])}</td><td>{_patch(r)}</td><td>{d}</td>"
                   f"<td>{esc(r.get('gear', ''))}</td><td>{esc(r['location'])}</td><td class='dim'>{esc(r['note'])}</td></tr>")
    out.append("</table>")
    out.append(f'<h3>Outputs</h3><table width="100%" cellspacing="0" cellpadding="3" border="1" bordercolor="{bc}" '
               'style="border-collapse:collapse;"><tr><th>OUT</th><th>Name</th><th>Type</th><th>Patch</th>'
               '<th>Gear</th><th>Location</th><th>Note</th></tr>')
    for i, r in enumerate(st.outputs):
        if not (r["name"] or r["note"] or r["location"] or r.get("gear") or r["box"] != NO_BOX):
            continue
        out.append(f"<tr><td><b>{i + 1:02d}</b></td><td>{esc(r['name'])}</td>"
                   f"<td>{'' if r['type'] == '---' else esc(r['type'])}</td><td>{_patch(r)}</td>"
                   f"<td>{esc(r.get('gear', ''))}</td><td>{esc(r['location'])}</td><td class='dim'>{esc(r['note'])}</td></tr>")
    out.append("</table>")
    out.append(plot)
    return "".join(out)


def build_html(st: State, c: dict) -> str:
    """Single-act patch document (used by the live preview and single-act export)."""
    parts = [f"<html><head>{_doc_css(c)}</head><body>",
             f"<h1>{esc(st.show_name)}</h1><div class='dim'>Patch list &amp; stage box labels</div>",
             "<h2>Stage box labels</h2>", box_tables_html(st, c),
             '<h2 style="page-break-before:always;">Input &amp; output list</h2>', channel_lists_html(st, c),
             "</body></html>"]
    return "".join(parts)


def _info_table(pairs: list, c: dict) -> str:
    body = ""
    for n in range(0, len(pairs), 2):
        row = pairs[n:n + 2]
        body += "<tr>" + "".join(f'<td width="16%" class="dim">{esc(k)}</td><td width="34%"><b>{esc(v)}</b></td>'
                                 for k, v in row)
        if len(row) == 1:
            body += '<td></td><td></td>'
        body += "</tr>"
    return f'<table width="100%" cellspacing="0" cellpadding="4">{body}</table>'


def build_project_html(doc: "Doc", c: dict, opts: dict | None = None) -> str:
    """The full, professional, client-ready document: cover, schedule per day,
    then for every act its patch sheet, with changeover sheets between consecutive acts."""
    opts = opts or {}
    ev = doc.ev
    show_client = opts.get("client", False)       # client version hides internal/tech notes
    include_patches = opts.get("patches", True)
    include_changeovers = opts.get("changeovers", True)
    sim = doc.similarity()
    P = [f"<html><head>{_doc_css(c)}</head><body>"]

    # ---- cover ----
    logo = ev.get("logo", "")
    if logo.startswith("data:image"):
        P.append(f'<div align="right"><img src="{logo}" height="70"></div>')
    P.append(f"<h1>{esc(ev['name'] or 'Untitled event')}</h1>")
    tagline = " · ".join(x for x in (ev["venue"], ev["client"]) if x)
    if tagline:
        P.append(f"<div class='dim' style='font-size:11pt'>{esc(tagline)}</div>")
    days_span = ""
    if doc.days:
        ds = [fmt_date(d["date"], True) for d in doc.days]
        days_span = ds[0] if len(ds) == 1 else f"{fmt_date(doc.days[0]['date'], True)} – {fmt_date(doc.days[-1]['date'], True)}"
    P.append(f"<div style='font-size:11pt;margin-top:4pt'>{esc(days_span)}</div>")
    info = [(k, ev[f]) for f, k in [("address", "Address"), ("client", "Client"), ("producer", "Production mgr"),
            ("contact", "Contact"), ("foh", "FOH engineer"), ("monitors", "Monitor engineer"),
            ("loadin", "Load-in"), ("curfew", "Curfew")] if ev.get(f)]
    stages = ", ".join(ev["stages"])
    info.append(("Stages", stages))
    info.append(("Acts", str(len(doc.acts))))
    P.append("<br>" + _info_table(info, c))
    if ev.get("notes"):
        P.append(f"<h3>Notes</h3><div>{esc(ev['notes']).replace(chr(10), '<br>')}</div>")
    foot = " · ".join(x for x in (f"Prepared by {ev['prepared_by']}" if ev.get("prepared_by") else "",
                                  f"Revision {ev['revision']}" if ev.get("revision") else "",
                                  f"Generated {time.strftime('%Y-%m-%d %H:%M')} with {APP_NAME} {APP_VERSION}") if x)
    P.append(f"<div class='dim small' style='margin-top:10pt'>{esc(foot)}</div>")

    # ---- schedule per day ----
    analysis = schedule_analysis(doc)
    for di, d in enumerate(doc.days):
        acts = [a for a in doc.sorted_acts() if a.day == di]
        if not acts:
            continue
        P.append(f'<h2 style="page-break-before:always;">Schedule — {esc(doc.day_label(di))}</h2>')
        P.append(f'<table width="100%" cellspacing="0" cellpadding="4" border="1" bordercolor="{c["border"]}" '
                 'style="border-collapse:collapse;"><tr><th>Time</th><th>Act</th><th>Stage</th><th>Status</th>'
                 '<th>Changeover before</th></tr>')
        for a in acts:
            co = ""
            for (pid, nid), r in analysis.items():
                if nid == a.id:
                    co = f"{r['needed']} changes · ~{r['estimate']} min"
                    if r["gap"] < r["estimate"]:
                        co += f' · <span style="color:{"#b00" if r["gap"] < 0 else "#a60"}">gap {r["gap"]}′</span>'
            P.append(f'<tr><td><b>{esc(a.start)}–{esc(a.end)}</b></td><td><b>{esc(a.name)}</b></td>'
                     f'<td>{esc(a.stage)}</td><td>{esc(a.status)}</td><td class="small">{co or "—"}</td></tr>')
        P.append("</table>")

    # ---- per-act patch sheets + changeovers ----
    prev_by_lane: dict = {}
    for a in doc.sorted_acts():
        if include_changeovers:
            prev = prev_by_lane.get((a.day, a.stage))
            if prev is not None:
                r = analyse_changeover(prev.state, a.state, sim, 0.75, ev["co_base"], ev["co_per"])
                P.append(f'<h2 style="page-break-before:always;">Changeover: {esc(prev.name)} → {esc(a.name)}</h2>')
                cc = r["counts"]
                P.append(f'<div class="dim">{cc["keep"]} keep · {cc["change"]} change · {cc["plug"]} plug · '
                         f'{cc["unplug"]} unplug · {cc["switch"]} socket switch &nbsp;—&nbsp; '
                         f'<b>{r["needed"]} cables to move, about {r["estimate"]} minutes</b></div>')
                show = [x for x in r["rows"] if x["action"] != "keep" or x["switch"]]
                if show:
                    P.append(f'<table width="100%" cellspacing="0" cellpadding="3" border="1" bordercolor="{c["border"]}" '
                             'style="border-collapse:collapse;"><tr><th>Box</th><th>Socket</th><th>Action</th>'
                             '<th>Was</th><th>Now</th><th>Note</th></tr>')
                    for x in sorted(show, key=lambda z: (z["box"], z["socket"])):
                        act = ACTION_INFO[x["action"]][0]
                        if x["switch"]:
                            act += f" ({x['switch']})"
                        P.append(f'<tr><td><b>{x["box"]}</b></td><td>S{x["socket"]:02d}</td><td><b>{act}</b></td>'
                                 f'<td>{esc(x["from"]) or "—"}</td><td>{esc(x["to"]) or "—"}</td>'
                                 f'<td class="small dim">{esc(x["note"])}</td></tr>')
                    P.append("</table>")
                else:
                    P.append("<div class='dim'>No changes — the previous patch can stay as it is.</div>")
        prev_by_lane[(a.day, a.stage)] = a

        if include_patches:
            st = a.state
            P.append(f'<h2 style="page-break-before:always;">{esc(a.name)}</h2>')
            meta = [("Day", doc.day_label(a.day)), ("Stage", a.stage), ("Time", f"{a.start}–{a.end}"),
                    ("Status", a.status)]
            if a.contact:
                meta.append(("Contact", a.contact))
            meta.append(("Patched", f'{st.patched_count("in")} in / {st.patched_count("out")} out'))
            P.append(_info_table(meta, c))
            if a.notes:
                P.append(f"<div style='margin-top:4pt'><b>Notes:</b> {esc(a.notes)}</div>")
            if a.tech and not show_client:
                P.append(f"<div class='dim small'><b>Tech:</b> {esc(a.tech)}</div>")
            P.append("<h3>Stage box labels</h3>")
            P.append(box_tables_html(st, c))
            P.append('<h3 style="page-break-before:always;">Input &amp; output list</h3>')
            P.append(channel_lists_html(st, c))
            P.append(rf_table_html(st, c))
    P.append("</body></html>")
    return "".join(P)


def build_label_sheet_html(st: State, labels: list, cols: int = 3) -> str:
    """Cable labels on an A4 sheet: cut out and wrap, or use as a reference when writing tape labels.
    A coloured edge shows the stage box."""
    cells = []
    for lb in labels:
        color = box_color(lb["box"]) if lb["box"] else "#999999"
        cells.append(f"<td width='4' style='background-color:{color}'></td>"
                     f"<td style='padding:5pt 6pt'><b style='font-size:11pt'>{esc(lb['line1'])}</b><br>"
                     f"<span style='font-size:8pt;color:#555555'>{esc(lb['line2'])}</span></td>")
    rows = []
    for i in range(0, len(cells), cols):
        chunk = cells[i:i + cols] + ["<td></td><td></td>"] * (cols - len(cells[i:i + cols]))
        rows.append("<tr>" + "<td width='8'></td>".join(chunk) + "</tr>")
    return (f"<html><head>{_doc_css(PRINT_COLORS)}</head><body>"
            f"<h2 style='margin-top:0'>{esc(st.show_name)} · cable labels</h2>"
            f"<div class='dim small'>{len(labels)} labels · two per patched cable (stage end, desk end)</div><br>"
            "<table width='100%' cellspacing='0' cellpadding='0' border='1' style='border-color:#cccccc;border-style:dashed'>"
            + "".join(rows) + "</table></body></html>")
