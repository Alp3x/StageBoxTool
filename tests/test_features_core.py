import csv
import io

from stagebox.core.console import channel_list_csv, short_name, x32_scene
from stagebox.core.gear import equipment_delta, guess_group, parse_inventory, peak_need, shortages
from stagebox.core.labels import cable_labels, labels_csv
from stagebox.core.library import list_artists, load_artist, save_artist
from stagebox.core.rf import rf_clashes, rf_rows
from tests.compat import load
from tests.golden_lib import build_doc


def doc(qapp=None):
    return build_doc(load())


def test_x32_scene(qapp):
    st = doc().acts[0].state
    text = x32_scene(st)
    lines = text.splitlines()
    assert lines[0].startswith("#4.0#")
    assert '/ch/01/config "Kick In" 1 RD 1' in lines
    assert '/ch/15/config "Lead Vox" 1 YE 15' in lines
    assert '/ch/20/config "" 1 OFF 20' in lines
    assert sum(1 for x in lines if x.startswith("/ch/")) == 32
    assert any(x.startswith('/bus/01/config "IEM 1"') for x in lines)
    assert short_name("Acoustic Guitar Left") == "AcousticGuit"


def test_channel_list_csv_has_ports(qapp):
    st = doc().acts[0].state
    st.boxes["A"]["link"] = {"type": "Dante", "start": 1}
    rows = list(csv.DictReader(io.StringIO(channel_list_csv(st))))
    kick = rows[0]
    assert kick["Name"] == "Kick In" and kick["Stage box"] == "A" and kick["Console port"] == "1"
    assert kick["Colour"] == "Red"
    lead = next(r for r in rows if r["Name"] == "Lead Vox")
    assert lead["Stage box"] == "direct to MON"


def test_guess_group():
    assert guess_group("Snare Top") == "Drums"
    assert guess_group("TB Vox") == "Talkback"
    assert guess_group("Gtr L") == "Guitars"
    assert guess_group("Thing") == "Other"


def test_equipment_delta(qapp):
    d = doc()
    delta = equipment_delta(d.acts[0].state, d.acts[1].state)
    items = {(c, i): (a, b) for c, i, a, b in delta}
    assert items[("Microphones", "SM58")] == (3, 2)
    assert ("Microphones", "KM184") in items


def test_inventory_and_shortages(qapp):
    inv = parse_inventory("SM58 = 2\n10 x SM57\nBeta 91: 3  # kick mics\nnonsense")
    assert inv == {"SM58": 2, "SM57": 10, "BETA 91": 3}
    d = doc()
    need = peak_need(d)
    assert need["SM58"][0] == 3
    short = shortages(d, inv)
    assert [s[0] for s in short] == ["SM58"]


def test_cable_labels(qapp):
    st = doc().acts[0].state
    labels = cable_labels(st)
    assert labels[0] == {"line1": "I01 Kick In", "line2": "A01", "box": "A", "kind": "in"}
    assert labels[1]["line1"] == "A01 Kick In"
    assert any(lb["line2"] == "direct to MON desk" for lb in labels)
    assert labels_csv(labels).splitlines()[0] == "Line1,Line2"


def test_rf_list_and_clashes(qapp):
    d = doc()
    st = d.acts[0].state
    names = [st.rows(k)[i]["name"] for k, i in rf_rows(st)]
    assert "Lead Vox" in names and "IEM 1" in names and "Kick In" not in names
    st.inputs[14]["freq"] = "606.100"
    st.outputs[0]["freq"] = "606.200"
    clashes = rf_clashes(d)
    assert len(clashes) == 1 and "606.100" in clashes[0][0]


def test_artist_library(qapp, tmp_path):
    d = doc()
    a = d.acts[0]
    p = save_artist(str(tmp_path), a)
    assert list_artists(str(tmp_path)) == [("The Loud Ones", p)]
    b = load_artist(p)
    assert b.id != a.id and b.name == a.name and b.state.inputs[0]["name"] == "Kick In"
