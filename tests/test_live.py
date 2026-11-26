"""End-to-end tests of the live sharing server over real HTTP."""
import http.cookiejar
import json
import threading
import time
import urllib.error
import urllib.request

import pytest

from stagebox.live.handler import host_allowed
from stagebox.live.server import LiveServer, MainThreadCall
from tests.compat import load
from tests.golden_lib import build_doc


class Guest:
    def __init__(self, port):
        self.base = f"http://127.0.0.1:{port}"
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def req(self, path, body=None, headers=None):
        data = json.dumps(body).encode() if body is not None else None
        r = urllib.request.Request(self.base + path, data=data, headers={"Content-Type": "application/json", **(headers or {})})
        try:
            with self.opener.open(r, timeout=5) as resp:
                return resp.status, json.loads(resp.read() or b"{}")
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}")


def run(qapp, fn):
    """Run a blocking HTTP call in a thread while the Qt main thread keeps serving."""
    out = {}
    t = threading.Thread(target=lambda: out.setdefault("r", fn()))
    t.start()
    while t.is_alive():
        qapp.processEvents()
        time.sleep(0.002)
    return out["r"]


@pytest.fixture()
def live(qapp):
    doc = build_doc(load())
    srv = LiveServer(doc)
    srv.start(0, "111111", "222222", require_code=True)
    yield srv, doc
    srv.stop()


def test_pin_never_needed_in_urls_and_cookie_session(qapp, live):
    srv, doc = live
    g = Guest(srv.port)
    assert run(qapp, lambda: g.req("/api/state"))[0] == 401
    assert run(qapp, lambda: g.req("/api/login", {"pin": "000000"}))[0] == 401
    code, j = run(qapp, lambda: g.req("/api/login", {"pin": "111111"}))
    assert code == 200 and j["role"] == "edit"
    code, j = run(qapp, lambda: g.req("/api/state"))
    assert code == 200 and j["data"]["current"] == doc.act.id


def test_guest_edits_the_act_it_is_looking_at_not_the_hosts(qapp, live):
    srv, doc = live
    g = Guest(srv.port)
    run(qapp, lambda: g.req("/api/login", {"pin": "111111"}))
    other = doc.acts[2]
    code, j = run(qapp, lambda: g.req(f"/api/state?act={other.id}"))
    assert j["data"]["current"] == other.id and doc.act is doc.acts[0]
    base = other.state.inputs[0]["name"]
    op = {"op": "set", "act": other.id, "kind": "in", "row": 0, "key": "name", "value": "Kick (new)", "base": base, "by": "Sam"}
    code, j = run(qapp, lambda: g.req("/api/op", op))
    assert j["ok"], j
    assert other.state.inputs[0]["name"] == "Kick (new)"
    assert doc.acts[0].state.inputs[0]["name"] == "Kick In"          # host's act untouched
    assert doc.act is doc.acts[0]                                    # host's screen not moved


def test_stale_edit_is_rejected(qapp, live):
    srv, doc = live
    g = Guest(srv.port)
    run(qapp, lambda: g.req("/api/login", {"pin": "111111"}))
    doc.edit("host rename", lambda s: s.inputs[0].__setitem__("name", "Host name"))
    op = {"op": "set", "act": doc.act.id, "kind": "in", "row": 0, "key": "name", "value": "Guest name", "base": "Kick In"}
    code, j = run(qapp, lambda: g.req("/api/op", op))
    assert code == 409 and j.get("stale")
    assert doc.state.inputs[0]["name"] == "Host name"


def test_view_code_cannot_edit_but_can_tick_changeover(qapp, live):
    srv, doc = live
    g = Guest(srv.port)
    assert run(qapp, lambda: g.req("/api/login", {"pin": "222222"}))[1]["role"] == "view"
    nxt = doc.acts[1]
    op = {"op": "set", "act": nxt.id, "kind": "in", "row": 0, "key": "name", "value": "x"}
    assert run(qapp, lambda: g.req("/api/op", op))[0] == 409
    _c, st = run(qapp, lambda: g.req(f"/api/state?act={nxt.id}"))
    co = st["data"]["changeover"]
    assert co["from_id"] == doc.acts[0].id and co["rows"]
    key = f"{co['rows'][0]['box']}:{co['rows'][0]['socket']}"
    code, j = run(qapp, lambda: g.req("/api/op", {"op": "co_check", "act": nxt.id, "key": key, "done": True}))
    assert j["ok"], j
    assert nxt.co_done[doc.acts[0].id] == [key] and doc.dirty


def test_new_codes_sign_everyone_out(qapp, live):
    srv, doc = live
    g = Guest(srv.port)
    run(qapp, lambda: g.req("/api/login", {"pin": "111111"}))
    srv.set_pins("333333", "444444")
    assert run(qapp, lambda: g.req("/api/state"))[0] == 401


def test_no_code_means_view_only(qapp, live):
    srv, doc = live
    srv.set_require_code(False)
    g = Guest(srv.port)
    assert run(qapp, lambda: g.req("/api/login", {"pin": ""}))[1]["role"] == "view"


def test_lockout_after_wrong_codes(qapp, live):
    srv, doc = live
    g = Guest(srv.port)
    for _ in range(8):
        run(qapp, lambda: g.req("/api/login", {"pin": "999999"}))
    assert run(qapp, lambda: g.req("/api/login", {"pin": "111111"}))[0] == 429


def test_foreign_host_header_refused(qapp, live):
    srv, _doc = live
    g = Guest(srv.port)
    assert run(qapp, lambda: g.req("/", headers={"Host": "evil.example.com"}))[0] == 421
    assert host_allowed("192.168.1.20:8765") and host_allowed("[fe80::1]:80") and host_allowed("my-laptop.local:80")
    assert not host_allowed("attacker.com")


def test_timed_out_job_never_runs(qapp):
    calls = []
    mtc = MainThreadCall()
    with pytest.raises(TimeoutError):
        mtc.call(lambda: calls.append(1), timeout=0.01)      # main loop not running -> times out while pending
    qapp.processEvents()                                     # the queued job is delivered now...
    assert calls == []                                       # ...and skipped
