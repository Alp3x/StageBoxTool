"""Page ids, names, workspaces and tab labels."""
from __future__ import annotations

PAGE_SCHEDULE, PAGE_OVERVIEW, PAGE_IN, PAGE_OUT, PAGE_BOXES, PAGE_PLOT, PAGE_CHANGE, PAGE_EVENT, PAGE_LABELS = range(9)


PAGE_NAMES = ["Schedule", "Overview", "Inputs", "Outputs", "Stage Boxes", "Stage Plot", "Changeover", "Event", "Labels & Reports"]


WORKSPACES = [("Festival", "◷", [PAGE_SCHEDULE, PAGE_EVENT]),
              ("Patch", "▦", [PAGE_OVERVIEW, PAGE_IN, PAGE_OUT, PAGE_BOXES, PAGE_PLOT]),
              ("Deliver", "⇪", [PAGE_CHANGE, PAGE_LABELS])]


TAB_NAMES = {PAGE_SCHEDULE: "Schedule", PAGE_EVENT: "Event", PAGE_OVERVIEW: "Overview", PAGE_IN: "Inputs",
             PAGE_OUT: "Outputs", PAGE_BOXES: "Boxes", PAGE_PLOT: "Stage plot", PAGE_CHANGE: "Changeover",
             PAGE_LABELS: "Documents"}
