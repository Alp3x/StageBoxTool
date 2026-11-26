"""Opens the main window, visits every page with a real festival loaded, and opens the main dialogs."""
import json

import pytest

from tests.compat import load
from tests.golden_lib import build_doc


@pytest.fixture()
def win(qapp, tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    from PySide6.QtCore import QSettings
    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, str(tmp_path))
    from stagebox.ui.main_window import MainWindow
    w = MainWindow()
    m = load()
    data = build_doc(m).file_data()
    p = tmp_path / "fest.json"
    p.write_text(json.dumps(data))
    w.open_path(str(p), ask=False)
    w.resize(1400, 900)
    w.show()
    qapp.processEvents()
    yield w
    w.doc.stack.setClean()
    w.close()


def test_every_page_renders(win, qapp):
    from stagebox.ui.nav import PAGE_NAMES
    for i in range(len(PAGE_NAMES)):
        win.show_page(i)
        qapp.processEvents()
    assert win.doc.act.name == "The Loud Ones"


DIALOGS = [("history", "RevisionsDialog"), ("history", "SnapshotsDialog"), ("history", "ActivityDialog"),
           ("history", "HistoryDialog"), ("history", "CompareActsDialog"), ("equipment", "EquipmentDialog"),
           ("linecheck", "LineCheckDialog"), ("setup", "SetupDialog"), ("appearance", "AppearanceDialog"),
           ("pickers", "IssuesDialog"), ("about", "AboutDialog"), ("rider", "RiderImportDialog"),
           ("share", "ShareDialog"), ("palette", "CommandPalette"), ("rf", "RFDialog"),
           ("inventory", "InventoryDialog"), ("library", "LibraryDialog")]


@pytest.mark.parametrize("mod,cls", DIALOGS)
def test_dialog_opens(win, qapp, mod, cls):
    import importlib
    d = getattr(importlib.import_module(f"stagebox.ui.dialogs.{mod}"), cls)(win)
    d.show()
    qapp.processEvents()
    d.close()


def test_act_dialog(win, qapp):
    from stagebox.ui.dialogs.act import ActDialog
    d = ActDialog(win, win.doc.act)
    d.show()
    qapp.processEvents()
    assert d.fields()["name"] == "The Loud Ones"
    d.close()
