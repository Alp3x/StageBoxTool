"""Live sharing server: sessions, PIN checks, per-act state for each guest and guest edits.

Threads: the HTTP server runs on its own threads. Anything that touches the Doc runs on the Qt main
thread through MainThreadCall, so guests and the host never edit at the same time.
"""
from __future__ import annotations

import hmac
import json
import queue
import secrets
import threading
import time
from http.server import ThreadingHTTPServer
from typing import TYPE_CHECKING

from PySide6.QtCore import QObject, Qt, QTimer, Signal

from stagebox.core.changeover import schedule_analysis
from stagebox.core.state import tag_of
from stagebox.live.handler import make_handler

if TYPE_CHECKING:
    from stagebox.core.event import Act
    from stagebox.doc.document import Doc

SESSION_HOURS = 12
MAX_FAILS = 8           # wrong codes from one address before it is locked out
LOCKOUT_S = 60


class _Job:
    """One function waiting to run on the main thread. A job that timed out is cancelled, never run late."""
    __slots__ = ("fn", "event", "result", "error", "state", "lock")

    def __init__(self, fn) -> None:
        self.fn, self.event, self.result, self.error = fn, threading.Event(), None, None
        self.state = "pending"              # pending -> running -> done, or pending -> cancelled
        self.lock = threading.Lock()


class MainThreadCall(QObject):
    """Lets web-server threads run a function on the Qt main thread and wait for the result."""
    _sig = Signal(object)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._sig.connect(self._run, Qt.ConnectionType.QueuedConnection)

    def _run(self, job: _Job) -> None:
        with job.lock:
            if job.state == "cancelled":
                return
            job.state = "running"
        try:
            job.result = job.fn()
        except Exception as ex:                                     # noqa: BLE001 - re-raised in the caller's thread
            job.error = ex
        job.state = "done"
        job.event.set()

    def call(self, fn, timeout: float = 6.0):
        job = _Job(fn)
        self._sig.emit(job)
        if not job.event.wait(timeout):
            with job.lock:
                if job.state == "pending":           # never started: make sure it never does
                    job.state = "cancelled"
                    raise TimeoutError("host is busy")
            job.event.wait()                          # already running: it finishes, report its real result
        if job.error:
            raise job.error
        return job.result


class LiveClient:
    def __init__(self, cid: int, name: str, role: str, addr: str, act: str = "") -> None:
        self.id, self.name, self.role, self.addr = cid, name, role, addr
        self.act = act                      # act id this guest is looking at; "" = follow the host
        self.q: queue.Queue = queue.Queue(maxsize=200)
        self.since = time.time()

    def push(self, event: str, data) -> None:
        try:
            self.q.put_nowait((event, data))
        except queue.Full:                      # slow client: drop the oldest message
            try:
                self.q.get_nowait()
                self.q.put_nowait((event, data))
            except (queue.Empty, queue.Full):
                pass


class LiveServer(QObject):
    clientsChanged = Signal()
    activity = Signal(str)
    runningChanged = Signal(bool)

    def __init__(self, doc: Doc, parent=None) -> None:
        super().__init__(parent)
        self.doc = doc
        self.call = MainThreadCall(self)
        self.httpd = None
        self.thread: threading.Thread | None = None
        self.port = 0
        self.edit_pin = ""
        self.view_pin = ""
        self.allow_edit = True
        self.require_code = True
        self._clients: dict = {}
        self._sessions: dict = {}           # token -> (role, expires)
        self._lock = threading.Lock()
        self._next_id = 1
        self._fails: dict = {}
        self._analysis: tuple = (-1, {})    # (doc.rev, schedule_analysis)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(40)
        self._timer.timeout.connect(self.push_state)
        doc.changed.connect(self._on_doc_changed)
        doc.lockChanged.connect(self._on_doc_changed)

    # ---- lifecycle ----
    @property
    def running(self) -> bool:
        return self.httpd is not None

    def start(self, port: int, edit_pin: str, view_pin: str, require_code: bool = True) -> None:
        if self.running:
            return
        self.edit_pin, self.view_pin, self.require_code = edit_pin, view_pin, require_code
        httpd = ThreadingHTTPServer(("0.0.0.0", port), make_handler(self))      # may raise OSError
        httpd.daemon_threads = True
        self.httpd, self.port = httpd, httpd.server_address[1]
        self.thread = threading.Thread(target=httpd.serve_forever, kwargs={"poll_interval": 0.2}, daemon=True)
        self.thread.start()
        self.runningChanged.emit(True)

    def stop(self) -> None:
        if not self.running:
            return
        httpd, self.httpd = self.httpd, None
        with self._lock:
            clients = list(self._clients.values())
            self._sessions.clear()
        for c in clients:
            c.q.put(None)
        httpd.shutdown()
        httpd.server_close()
        if self.thread:
            self.thread.join(timeout=2)
        with self._lock:
            self._clients.clear()
        self.runningChanged.emit(False)
        self.clientsChanged.emit()

    # ---- sessions and codes ----
    def set_pins(self, edit_pin: str, view_pin: str) -> None:
        """New codes sign everyone out: their sessions end and their streams close."""
        self.edit_pin, self.view_pin = edit_pin, view_pin
        self._end_all_sessions()

    def set_require_code(self, value: bool) -> None:
        self.require_code = value
        if value:
            self._end_all_sessions()

    def _end_all_sessions(self) -> None:
        with self._lock:
            self._sessions.clear()
            clients = list(self._clients.values())
        for c in clients:
            c.push("signout", "{}")
            c.q.put(None)

    def check_pin(self, ip: str, pin: str):
        """-> 'edit', 'view', 'locked' or None. Without a required code, an empty code joins view-only."""
        now = time.time()
        with self._lock:
            _cnt, until = self._fails.get(ip, (0, 0.0))
            if until > now:
                return "locked"
        role = None
        if pin:
            if self.edit_pin and hmac.compare_digest(pin.encode(), self.edit_pin.encode()):
                role = "edit"
            elif self.view_pin and hmac.compare_digest(pin.encode(), self.view_pin.encode()):
                role = "view"
        elif not self.require_code:
            return "view"
        else:
            return None                         # no code typed yet: not a wrong guess
        with self._lock:
            if role:
                self._fails.pop(ip, None)
            else:
                cnt = self._fails.get(ip, (0, 0.0))[0] + 1
                self._fails[ip] = (0, now + LOCKOUT_S) if cnt >= MAX_FAILS else (cnt, 0.0)
        return role

    def login(self, ip: str, pin: str):
        """-> (role, token) or (None|'locked', '')."""
        role = self.check_pin(ip, pin)
        if role not in ("edit", "view"):
            return role, ""
        token = secrets.token_urlsafe(32)
        with self._lock:
            now = time.time()
            self._sessions = {k: v for k, v in self._sessions.items() if v[1] > now}
            self._sessions[token] = (role, now + SESSION_HOURS * 3600)
        return role, token

    def logout(self, token: str) -> None:
        with self._lock:
            self._sessions.pop(token, None)

    def session_role(self, token: str):
        with self._lock:
            got = self._sessions.get(token or "")
        if not got or got[1] < time.time():
            return None
        return got[0]

    # ---- what each guest sees ----
    def _resolve(self, aid: str) -> Act:
        return self.doc.act_by_id(aid) or self.doc.act

    def _schedule(self) -> dict:
        if self._analysis[0] != self.doc.rev:
            self._analysis = (self.doc.rev, schedule_analysis(self.doc))
        return self._analysis[1]

    def changeover_for(self, act: Act):
        """The changeover into `act` from the act before it on the same stage and day, or None."""
        for (pid, nid), res in self._schedule().items():
            if nid == act.id:
                prev = self.doc.act_by_id(pid)
                rows = [{k: r[k] for k in ("box", "socket", "action", "switch", "from", "to", "note")}
                        for r in res["rows"] if r["action"] != "keep" or r["switch"]]
                return {"from_id": pid, "from": prev.name if prev else "", "gap": res["gap"],
                        "estimate": res["estimate"], "counts": res["counts"], "rows": rows,
                        "done": sorted(act.co_done.get(pid, []))}
        return None

    def payload(self, aid: str = "") -> str:
        """JSON for one guest view. Runs on the main thread."""
        doc = self.doc
        act = self._resolve(aid)
        acts = [{"id": a.id, "name": a.name, "day": a.day, "stage": a.stage, "start": a.start, "status": a.status,
                 "day_label": doc.day_label(a.day)} for a in doc.sorted_acts()]
        data = {"rev": doc.rev, "allow_edit": self.allow_edit, "locked": doc.locked, "event": doc.ev["name"],
                "acts": acts, "current": act.id, "host_act": doc.act.id, "follow": not aid or aid != act.id,
                "day_label": doc.day_label(act.day), "state": act.state.to_json(),
                "issues": [list(i) for i in act.state.issues()], "changeover": self.changeover_for(act)}
        return json.dumps(data, separators=(",", ":"))

    # ---- broadcast ----
    def _on_doc_changed(self) -> None:
        if self.running:
            self._timer.start()

    def push_state(self) -> None:
        if not self.running:
            return
        cache: dict = {}
        for c in self._client_list():
            if c.act not in cache:
                cache[c.act] = self.payload(c.act)
            c.push("state", cache[c.act])

    def _client_list(self) -> list:
        with self._lock:
            return list(self._clients.values())

    def users(self) -> list:
        def where(c):
            return "following host" if not c.act else (self._resolve(c.act).name if self.doc.act_by_id(c.act) else "")
        return [{"id": 0, "name": "Host", "role": "host", "act": self.doc.act.name}] + \
               [{"id": c.id, "name": c.name, "role": c.role, "act": where(c)} for c in self._client_list()]

    def _broadcast(self, event: str, data: str) -> None:
        for c in self._client_list():
            c.push(event, data)

    def add_client(self, name: str, role: str, addr: str, act: str = "") -> LiveClient:
        with self._lock:
            cid, self._next_id = self._next_id, self._next_id + 1
            c = LiveClient(cid, name, role, addr, act)
            self._clients[cid] = c
        self._broadcast("presence", json.dumps(self._users_safe()))
        self.clientsChanged.emit()
        return c

    def remove_client(self, c: LiveClient) -> None:
        with self._lock:
            self._clients.pop(c.id, None)
        if self.running:
            self._broadcast("presence", json.dumps(self._users_safe()))
        self.clientsChanged.emit()

    def _users_safe(self) -> list:
        """users() without touching the Doc (callable from server threads)."""
        return [{"id": 0, "name": "Host", "role": "host"}] + \
               [{"id": c.id, "name": c.name, "role": c.role} for c in self._client_list()]

    def set_allow_edit(self, value: bool) -> None:
        self.allow_edit = value
        self.push_state()

    # ---- edits coming from guests (always executed on the Qt main thread) ----
    def apply_op(self, op: dict, who: str, role: str) -> dict:
        doc = self.doc
        name = op.get("op")
        act = doc.act_by_id(str(op.get("act", "")))
        if act is None:
            return {"ok": False, "error": "That act no longer exists"}
        if name == "co_check":                         # changeover progress: any signed-in guest, even when locked
            return self._co_check(act, op, who)
        if role != "edit" or not self.allow_edit:
            return {"ok": False, "error": "Editing is turned off for you"}
        if doc.locked:
            return {"ok": False, "error": "The patch is locked by the host"}
        st = act.state

        def ed(text: str, fn) -> bool:
            return doc.edit(text, fn, who=who, log=False, act_id=act.id)

        def where(kind, row):
            return f"{tag_of(kind)}{row + 1:02d}" + (f" in {act.name}" if act is not doc.act else "")
        try:
            if name == "set":
                kind, row, key, val = op["kind"], int(op["row"]), op["key"], op["value"]
                if kind not in ("in", "out") or not 0 <= row < len(st.rows(kind)):
                    return {"ok": False, "error": "That channel no longer exists"}
                if key not in ("name", "location", "note", "type", "box", "socket"):
                    return {"ok": False, "error": "Unknown field"}
                if "base" in op and str(st.rows(kind)[row].get(key, "")) != str(op["base"]):
                    return {"ok": False, "stale": True,
                            "error": f"{where(kind, row)} was just changed by someone else. Showing the latest."}
                if key == "socket":
                    val = int(val)
                elif key in ("name", "location", "note"):
                    val = str(val)[:120]
                res = [False]
                ed(f"{who}: edit", lambda s: res.__setitem__(0, s.set_field(kind, row, key, val)))
                if not res[0]:
                    return {"ok": False, "error": "That socket is not available"}
                what = {"name": "renamed", "location": "set location of", "note": "edited note of",
                        "type": "changed type of", "box": "moved", "socket": "patched"}[key]
                self._announce(who, f"{what} {where(kind, row)}")
            elif name == "patch":
                kind, row, box, sock = op["kind"], int(op["row"]), op["box"], int(op["socket"])
                if kind not in ("in", "out") or not 0 <= row < len(st.rows(kind)):
                    return {"ok": False, "error": "That channel no longer exists"}
                if not st.socket_free(kind, box, sock, me=(kind, row)):
                    return {"ok": False, "error": "That socket was just taken"}
                ed(f"{who}: patch", lambda s: s.patch(kind, row, box, sock))
                self._announce(who, f"patched {where(kind, row)} → {box} S{sock:02d}")
            elif name == "unpatch":
                kind, row = op["kind"], int(op["row"])
                if kind not in ("in", "out") or not 0 <= row < len(st.rows(kind)):
                    return {"ok": False, "error": "That channel no longer exists"}
                ed(f"{who}: unpatch", lambda s: s.unpatch(kind, row))
                self._announce(who, f"unpatched {where(kind, row)}")
            elif name == "toggle_mode":
                box, sock = op["box"], int(op["socket"])
                if box not in st.boxes or not st.fixed_in < sock <= st.n_sockets:
                    return {"ok": False, "error": "That socket can't be switched"}
                ed(f"{who}: switch socket", lambda s: s.toggle_mode(box, sock))
                self._announce(who, f"switched {box} S{sock:02d} in {act.name}")
            elif name == "box_name":
                box, val = op["box"], str(op["value"]).strip()[:40] or f"Box {op['box']}"
                if box not in st.boxes:
                    return {"ok": False, "error": "Unknown box"}
                ed(f"{who}: rename box", lambda s: s.boxes[box].__setitem__("name", val))
                self._announce(who, f"renamed box {box} to “{val}” in {act.name}")
            elif name == "show_name":
                val = str(op["value"]).strip()[:80] or "Untitled Show"
                old = act.name
                ed(f"{who}: rename act", lambda s: setattr(s, "show_name", val))
                self._announce(who, f"renamed “{old}” to “{val}”")
            else:
                return {"ok": False, "error": "Unknown action"}
        except (KeyError, ValueError, TypeError):
            return {"ok": False, "error": "Bad request"}
        return {"ok": True, "rev": doc.rev}

    def _co_check(self, act: Act, op: dict, who: str) -> dict:
        co = self.changeover_for(act)
        key = str(op.get("key", ""))
        if co is None or key not in {f"{r['box']}:{r['socket']}" for r in co["rows"]}:
            return {"ok": False, "error": "That changeover step no longer exists"}
        done = set(act.co_done.get(co["from_id"], []))
        if op.get("done"):
            done.add(key)
        else:
            done.discard(key)
        act.co_done[co["from_id"]] = sorted(done)
        self.doc.mark_dirty()
        self.doc.notify()
        self.activity.emit(f"{who} {'ticked' if op.get('done') else 'unticked'} {key.replace(':', ' S')} "
                           f"({len(done)}/{len(co['rows'])} done)")
        return {"ok": True, "rev": self.doc.rev}

    def _announce(self, who: str, text: str) -> None:
        self.doc.log(who, text)
        self.activity.emit(f"{who} {text}")
        self._broadcast("activity", json.dumps({"text": f"{who} {text}"}))
