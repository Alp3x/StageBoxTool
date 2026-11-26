from stagebox.core.state import State


def test_sub_box_and_link_survive_save_and_resize():
    s = State()
    s.boxes["B"]["parent"] = "A"
    s.boxes["A"]["link"] = {"type": "Dante", "start": 33}
    s.boxes["A"]["pos"] = [0.2, 0.3]
    t = State()
    t.load_json(s.to_json())
    assert t.box_parent("B") == "A" and t.box_link("A") == {"type": "Dante", "start": 33}
    t.resize({**t.cfg, "inputs": 64})
    assert t.box_parent("B") == "A" and t.box_link("A")["start"] == 33 and t.boxes["A"]["pos"] == [0.2, 0.3]


def test_console_port_counts_sockets_of_the_same_direction():
    s = State()
    s.boxes["A"]["link"] = {"type": "Dante", "start": 33}
    s.boxes["A"]["socket_mode"][8] = "OUT"          # S09 is an output, so S10 is the 9th input
    s.inputs[0]["name"] = "Kick"
    s.patch("in", 0, "A", 10)
    assert s.console_port("in", 0) == 41
    s.boxes["A"]["link"] = {"type": "Analog multicore", "start": 0}
    assert s.console_port("in", 0) == 0


def test_rf_fields_saved_and_cleared_with_name():
    s = State()
    s.inputs[0].update(name="Lead Vox", gear="ULXD", freq="606.125", rfgroup="G3 C5")
    t = State()
    t.load_json(s.to_json())
    assert t.inputs[0]["freq"] == "606.125"
    t.set_field("in", 0, "name", "")
    assert "freq" not in t.inputs[0]


def test_loop_between_boxes_is_cut():
    s = State()
    s.boxes["A"]["parent"] = "B"
    s.boxes["B"]["parent"] = "A"
    assert s.box_chain("A") == ["A", "B"]
