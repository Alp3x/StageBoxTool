"""Unit tests for core logic that used to live in the window class."""
from stagebox.core.changeover import auto_schedule, schedule_problems
from stagebox.core.state import State
from stagebox.core.textinput import apply_text
from stagebox.export.csv_import import import_rows
from tests.compat import load
from tests.golden_lib import build_doc


def test_apply_text_accepts_every_box_letter():
    s = State({"inputs": 8, "outputs": 0, "boxes": 10, "sockets": 12, "fixed": 8})
    assert apply_text(s, "in", 0, "socket", "H3")
    assert (s.inputs[0]["box"], s.inputs[0]["socket"]) == ("H", 3)
    assert apply_text(s, "in", 1, "box", "SB-J")
    assert not apply_text(s, "in", 2, "socket", "Z1")          # box Z doesn't exist in this setup
    assert apply_text(s, "in", 1, "box", "none") and s.inputs[1]["box"] == "---"


def test_csv_rows_import():
    s = State()
    stats = import_rows(s, [{"Kind": "Input", "CH": "3", "Name": "Snare", "Box": "B", "Socket": "2"},
                            {"Kind": "Output", "Name": "Wedge 1", "Type": "aux"},
                            {"CH": "999", "Name": "too far"}])
    assert stats == {"rows": 2, "rejected": 0, "outside": 1}
    assert s.inputs[2]["name"] == "Snare" and (s.inputs[2]["box"], s.inputs[2]["socket"]) == ("B", 2)
    assert s.outputs[0]["type"] == "Aux"


def test_auto_schedule_makes_changeovers_fit(qapp):
    doc = build_doc(load())
    assert schedule_problems(doc)
    auto_schedule(doc, 18 * 60)
    assert schedule_problems(doc) == []
    assert doc.acts[0].start == "18:00"
