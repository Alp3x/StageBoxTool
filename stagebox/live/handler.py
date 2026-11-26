"""HTTP request handler for the live sharing server.

Routes
    GET  /                 the web client
    POST /api/login        {"pin", "name"} -> sets the session cookie
    POST /api/logout
    GET  /api/state?act=   the current view for one act ("" = follow the host)
    GET  /api/events?act=  Server-Sent Events stream of state / presence / activity
    POST /api/op           an edit (always names its act)

The access code is sent once, in the login body. After that the browser holds an HttpOnly,
SameSite=Strict cookie, so codes never appear in URLs, logs or browser history.
"""
from __future__ import annotations

import ipaddress
import json
import queue
import re
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler
from typing import TYPE_CHECKING
from urllib.parse import parse_qs, urlparse

from stagebox.live.webclient import WEB_CLIENT

if TYPE_CHECKING:
    from stagebox.live.server import LiveServer

COOKIE = "sbm_session"
MAX_BODY = 65536
_NAME_RE = re.compile(r"[^\w .'\-]")
_ACT_RE = re.compile(r"[0-9a-f]{0,16}")
CSP = ("default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; "
       "img-src 'self' data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")


def clean_name(text: str) -> str:
    return _NAME_RE.sub("", str(text or "")).strip()[:24] or "Guest"


def host_allowed(host_header: str) -> bool:
    """Only answer requests addressed to an IP, localhost or a .local name. A web page on another domain
    that re-points its DNS at this computer (DNS rebinding) is refused."""
    host = (host_header or "").strip().lower()
    if host.startswith("["):                                    # [ipv6]:port
        host = host[1:host.find("]")] if "]" in host else host
    elif host.count(":") == 1:
        host = host.rsplit(":", 1)[0]
    if host in ("localhost",) or host.endswith(".local"):
        return True
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        return False


def make_handler(srv: LiveServer):
    class Handler(BaseHTTPRequestHandler):
        server_version = "StageBoxLive"
        sys_version = ""

        def log_message(self, *args) -> None:
            pass

        # ---- responses ----
        def _send(self, code: int, body: bytes, ctype: str = "application/json", extra: dict | None = None) -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Frame-Options", "DENY")
            if ctype.startswith("text/html"):
                self.send_header("Content-Security-Policy", CSP)
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def _json(self, code: int, obj, extra: dict | None = None) -> None:
            self._send(code, json.dumps(obj).encode(), extra=extra)

        def _token(self) -> str:
            c = SimpleCookie()
            try:
                c.load(self.headers.get("Cookie", ""))
            except Exception:                                       # noqa: BLE001 - malformed cookie = no session
                return ""
            m = c.get(COOKIE)
            return m.value if m else ""

        def _role(self):
            return srv.session_role(self._token())

        def _act(self, qs: dict) -> str:
            a = (qs.get("act") or [""])[0]
            return a if _ACT_RE.fullmatch(a) else ""

        def _body(self):
            n = min(int(self.headers.get("Content-Length", "0") or 0), MAX_BODY)
            obj = json.loads(self.rfile.read(n).decode("utf-8") or "{}")
            if not isinstance(obj, dict):
                raise ValueError
            return obj

        def _guard(self) -> bool:
            if not host_allowed(self.headers.get("Host", "")):
                self._json(421, {"ok": False, "error": "Open this page by the host computer's address"})
                return False
            return True

        def _main(self, fn):
            try:
                return srv.call.call(fn)
            except TimeoutError:
                self._json(503, {"ok": False, "error": "The host is busy, try again"})
                return None

        # ---- routes ----
        def do_GET(self) -> None:                                   # noqa: N802
            if not self._guard():
                return
            u = urlparse(self.path)
            qs = parse_qs(u.query)
            if u.path in ("/", "/index.html"):
                return self._send(200, WEB_CLIENT.encode("utf-8"), "text/html; charset=utf-8")
            if u.path in ("/api/state", "/api/events"):
                role = self._role()
                if role is None:
                    return self._json(401, {"ok": False, "error": "Sign in again"})
                aid = self._act(qs)
                if u.path == "/api/events":
                    return self._stream(role, clean_name((qs.get("name") or [""])[0]), aid)
                data = self._main(lambda: srv.payload(aid))
                if data is not None:
                    self._send(200, ('{"role":"%s","data":%s}' % (role, data)).encode())
                return
            self._json(404, {"ok": False, "error": "Not found"})

        def _stream(self, role: str, name: str, aid: str) -> None:
            first = self._main(lambda: srv.payload(aid))
            if first is None:
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Accel-Buffering", "no")
            self.end_headers()
            client = srv.add_client(name, role, self.client_address[0], aid)
            try:
                self.wfile.write(b"retry: 2000\n\n")
                client.push("state", first)
                client.push("presence", json.dumps(srv._users_safe()))
                while True:
                    try:
                        item = client.q.get(timeout=12)
                    except queue.Empty:
                        self.wfile.write(b": ping\n\n")
                        self.wfile.flush()
                        if srv.session_role(self._token()) is None:      # signed out (new codes)
                            break
                        continue
                    if item is None:
                        break
                    event, data = item
                    self.wfile.write(f"event: {event}\ndata: {data}\n\n".encode("utf-8"))
                    self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
                pass
            finally:
                srv.remove_client(client)

        def do_POST(self) -> None:                                  # noqa: N802
            if not self._guard():
                return
            u = urlparse(self.path)
            try:
                body = self._body()
            except (ValueError, UnicodeDecodeError):
                return self._json(400, {"ok": False, "error": "Bad request"})
            if u.path == "/api/login":
                role, token = srv.login(self.client_address[0], str(body.get("pin", ""))[:32])
                if role == "locked":
                    return self._json(429, {"ok": False, "error": "Too many wrong codes. Try again in a minute."})
                if not token:
                    return self._json(401, {"ok": False, "error": "That code is not right"})
                cookie = f"{COOKIE}={token}; HttpOnly; SameSite=Strict; Path=/; Max-Age={12 * 3600}"
                return self._json(200, {"ok": True, "role": role}, {"Set-Cookie": cookie})
            if u.path == "/api/logout":
                srv.logout(self._token())
                return self._json(200, {"ok": True}, {"Set-Cookie": f"{COOKIE}=; Path=/; Max-Age=0"})
            if u.path != "/api/op":
                return self._json(404, {"ok": False, "error": "Not found"})
            role = self._role()
            if role is None:
                return self._json(401, {"ok": False, "error": "Sign in again"})
            who = clean_name(body.get("by", ""))
            res = self._main(lambda: srv.apply_op(body, who, role))
            if res is not None:
                self._json(200 if res.get("ok") else 409, res)

    return Handler
