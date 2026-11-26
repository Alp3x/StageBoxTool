"""Project-wide edits must be undoable and mark the file as changed."""
import pytest

from stagebox.doc.document import Doc
from tests.compat import load
from tests.golden_lib import build_doc


@pytest.fixture()
def doc(qapp) -> Doc:
    d = build_doc(load())
    d.stack.setClean()
    return d


def test_apply_pins_is_undoable(doc):
    doc.ev["pins"] = [{"kind": "in", "name": "Click", "box": "A", "socket": 12}]
    before = [a.state.snapshot() for a in doc.acts]
    assert doc.apply_pins() == 1
    assert doc.dirty
    assert all(a.state.inputs[i]["name"] == "Click" for a in doc.acts
               for i in [next(j for j, r in enumerate(a.state.inputs) if r["box"] == "A" and r["socket"] == 12)])
    doc.stack.undo()
    assert [a.state.snapshot() for a in doc.acts] == before
    doc.stack.redo()
    assert any(r["name"] == "Click" for r in doc.acts[1].state.inputs)


def test_show_setup_is_undoable(doc):
    old = dict(doc.state.cfg)
    cfg = {**old, "inputs": 64}
    doc.edit_project("show setup", lambda d: [a.state.resize(cfg) for a in d.acts], patches=True)
    assert doc.dirty and len(doc.acts[0].state.inputs) == 64
    doc.stack.undo()
    assert len(doc.acts[0].state.inputs) == old["inputs"]


def test_adding_a_pin_is_undoable(doc):
    pin = {"kind": "in", "name": "Click", "box": "A", "socket": 12}
    assert doc.edit_project("add pin", lambda d: d.ev["pins"].append(pin))
    assert doc.dirty
    doc.stack.undo()
    assert doc.ev["pins"] == []


def test_stage_colour_is_undoable(doc):
    assert doc.edit_project("stage colour", lambda d: d.ev["stage_colors"].__setitem__("Main Stage", "#ff0000"))
    doc.stack.undo()
    assert doc.ev["stage_colors"] == {}


def test_undo_limit_is_set(doc):
    assert doc.stack.undoLimit() > 0
