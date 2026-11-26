"""Cable and stage box labels: one label per patched channel, for tape printers (P-touch Editor, DYMO Connect)
and printable sheets."""
from __future__ import annotations

import csv
import io
from typing import TYPE_CHECKING

from stagebox.core.constants import NO_BOX
from stagebox.core.state import tag_of

if TYPE_CHECKING:
    from stagebox.core.state import State


def cable_labels(st: State, both_ends: bool = True) -> list:
    """[{"line1", "line2", "box", "kind"}] in box / socket order. Both ends: one label for the stage end
    (channel at the box) and one for the desk end."""
    out = []
    used = st.used_map()
    for (b, s), (kind, i) in sorted(used.items()):
        r = st.rows(kind)[i]
        ch = f"{tag_of(kind)}{i + 1:02d}"
        port = st.console_port(kind, i)
        out.append({"line1": f"{ch} {r['name'] or ''}".strip(), "line2": f"{b}{s:02d}" + (f" · port {port}" if port else ""),
                    "box": b, "kind": kind})
        if both_ends:
            out.append({"line1": f"{b}{s:02d} {r['name'] or ''}".strip(), "line2": f"to {ch}" + (f" · port {port}" if port else ""),
                        "box": b, "kind": kind})
    for kind in ("in", "out"):
        for i, r in enumerate(st.rows(kind)):
            if r["name"] and r.get("direct") and r["box"] == NO_BOX:
                out.append({"line1": f"{tag_of(kind)}{i + 1:02d} {r['name']}", "line2": f"direct to {r['direct']} desk",
                            "box": "", "kind": kind})
    return out


def labels_csv(labels: list) -> str:
    """Two text columns, the format P-touch Editor and DYMO Connect import as a label database."""
    buf = io.StringIO()
    wr = csv.writer(buf)
    wr.writerow(["Line1", "Line2"])
    for lb in labels:
        wr.writerow([lb["line1"], lb["line2"]])
    return buf.getvalue()
