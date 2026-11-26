"""Re-importing a rider for an act that exists offers to update it (with a diff) instead of duplicating it.
rider_import.py is not part of this repository, so a stand-in importer is used."""
import types

from PySide6.QtWidgets import QMessageBox

from tests.test_gui_smoke import win  # noqa: F401 - fixture


def fake_ri():
    def make_act(name, p):
        ins = [{"name": r["name"], "gear": r["gear"], "group": r.get("group", ""), "location": r.get("location", "")}
               for r in p["inputs"]]
        return {"patch": {"show_name": name, "inputs": ins, "outputs": []}, "name": name}
    return types.SimpleNamespace(make_act=make_act, ocr_status=lambda: (False, ""), pdfplumber=object())


def test_reimport_updates_existing_act(win, qapp, monkeypatch):  # noqa: F811
    import stagebox.ui.dialogs.rider as rider
    monkeypatch.setattr(rider, "RI", fake_ri())
    clicked = {}

    def fake_exec(box):
        b = next(x for x in box.buttons() if x.text() == "Update existing act")
        clicked["detail"] = box.detailedText()
        box.clickedButton = lambda: b
        return 0
    monkeypatch.setattr(QMessageBox, "exec", fake_exec)
    d = rider.RiderImportDialog(win)
    inputs = [{"ch": 1, "name": "Acoustic DI", "gear": "Radial DI", "group": "Guitars", "location": "Stage L"},
              {"ch": 2, "name": "Vox 1", "gear": "SM58", "group": "Vocals", "location": "Center"},
              {"ch": 3, "name": "Cajon", "gear": "Beta 91", "group": "Percussion", "location": "Center"}]
    d._loaded({"name": "Quiet Duo", "parsed": {"inputs": inputs, "outputs": []}, "warnings": []})
    n_acts = len(win.doc.acts)
    d._import()
    assert len(win.doc.acts) == n_acts                       # no duplicate act
    act = next(a for a in win.doc.acts if a.name == "Quiet Duo")
    assert [r["name"] for r in act.state.inputs[:3]] == ["Acoustic DI", "Vox 1", "Cajon"]
    assert "Cajon" in clicked["detail"]
    win.doc.stack.undo()
    assert act.state.inputs[1]["name"] == "Acoustic Mic"
