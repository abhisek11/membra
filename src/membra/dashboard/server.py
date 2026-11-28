"""A local, read-only view of the audit log, plus a box to try checks.

    membra dashboard

Security model: listens on loopback only, requires a random token (passed in the
URL fragment, which browsers never send to servers), refuses foreign ``Host`` and
cross-origin requests, and renders all log data as text.
"""
from __future__ import annotations

import hmac
import json
import logging
import secrets
import time
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources
from urllib.parse import parse_qs, urlsplit

from ..audit import AuditLog
from ..engine import Guard
from ..gateway.server import check_payload

log = logging.getLogger("membra.dashboard")

MAX_RECORDS = 5000
MAX_BODY = 256 * 1024
LOOPBACK = ("127.0.0.1", "localhost", "::1")
_STOPPED = ("block", "ask", "redact")
_CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
        "base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
_ASSETS = {"/": ("index.html", "text/html; charset=utf-8"),
           "/app.js": ("app.js", "text/javascript; charset=utf-8"),
           "/style.css": ("style.css", "text/css; charset=utf-8")}


def summarise(records: "list[dict]", *, hours: int = 24, now: "float | None" = None) -> dict:
    """Totals and an hourly series for the records inside the time window."""
    now = time.time() if now is None else now
    start = now - hours * 3600
    recent = [r for r in records if isinstance(r.get("ts"), (int, float)) and r["ts"] >= start]
    actions: Counter = Counter()
    sources: Counter = Counter()
    rules: Counter = Counter()
    messages: "dict[str, str]" = {}
    buckets = hours if hours <= 48 else hours // 24
    width = (hours * 3600) / buckets
    series = [{"start": start + i * width, "block": 0, "ask": 0, "redact": 0, "warn": 0, "allow": 0}
              for i in range(buckets)]
    for record in recent:
        # In monitor mode, show what enforcement would have done.
        action = record.get("would_be") or record.get("action", "allow")
        actions[action] += 1
        sources[record.get("source", "?")] += 1
        index = min(buckets - 1, int((record["ts"] - start) / width))
        if action in series[index]:
            series[index][action] += 1
        for finding in record.get("findings") or []:
            rule = finding.get("rule_id", "?")
            rules[rule] += 1
            messages[rule] = finding.get("message", "")
    return {
        "hours": hours,
        "total": len(recent),
        "stopped": sum(actions[a] for a in _STOPPED),
        "actions": dict(actions),
        "sources": dict(sources.most_common()),
        "rules": [{"rule_id": r, "count": n, "message": messages[r]} for r, n in rules.most_common(10)],
        "series": series,
        "truncated": len(records) >= MAX_RECORDS,
    }


def make_handler(audit: AuditLog, guard: Guard, token: str):
    class Handler(BaseHTTPRequestHandler):
        server_version = "membra"
        sys_version = ""

        def log_message(self, fmt, *args):
            pass

        def _send(self, status: int, body: bytes, content_type: str):
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Content-Security-Policy", _CSP)
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, status: int, obj):
            self._send(status, json.dumps(obj).encode(), "application/json")

        def _trusted(self) -> bool:
            """Same-origin requests to a loopback name only (blocks DNS rebinding and CSRF)."""
            host = self.headers.get("Host", "")
            if urlsplit("//" + host).hostname not in LOOPBACK:
                return False
            origin = self.headers.get("Origin")
            return origin is None or origin == f"http://{host}"

        def _authorised(self) -> bool:
            supplied = self.headers.get("X-Membra-Token", "")
            return hmac.compare_digest(supplied.encode(), token.encode())

        def do_GET(self):
            parts = urlsplit(self.path)
            if not self._trusted():
                self._json(403, {"error": "forbidden"})
            elif parts.path in _ASSETS:           # static files hold no data
                name, content_type = _ASSETS[parts.path]
                body = resources.files(__package__).joinpath("static", name).read_bytes()
                self._send(200, body, content_type)
            elif not self._authorised():
                self._json(401, {"error": "missing or wrong token"})
            elif parts.path == "/api/summary":
                try:
                    hours = int(parse_qs(parts.query).get("hours", ["24"])[0])
                except ValueError:
                    hours = 24
                records = audit.tail(MAX_RECORDS)
                data = summarise(records, hours=max(1, min(hours, 24 * 90)))
                start = time.time() - data["hours"] * 3600
                flagged = [r for r in records if r.get("findings") and r.get("ts", 0) >= start]
                data.update(events=flagged[-200:][::-1], log=str(audit.path), mode=guard.policy.mode)
                self._json(200, data)
            else:
                self._json(404, {"error": "not found"})

        def do_POST(self):
            if not self._trusted() or not self._authorised():
                self._json(401, {"error": "unauthorised"})
                return
            if urlsplit(self.path).path != "/api/check":
                self._json(404, {"error": "not found"})
                return
            try:
                length = int(self.headers.get("Content-Length", ""))
                if not 0 <= length <= MAX_BODY:
                    raise ValueError("body too large")
                payload = json.loads(self.rfile.read(length))
                decision = check_payload(guard, payload)
            except (ValueError, TypeError, AttributeError) as exc:
                self._json(400, {"error": f"bad request: {type(exc).__name__}"})
                return
            body = decision.to_dict()
            if decision.redacted:
                body["text"] = decision.text
                body["args"] = decision.args
            self._json(200, body)

    return Handler


def create_dashboard(audit: "AuditLog | None" = None, guard: "Guard | None" = None, *,
                     host: str = "127.0.0.1", port: int = 8200,
                     token: str = "") -> "tuple[ThreadingHTTPServer, str]":
    """Return ``(server, url)``. Call ``server.serve_forever()`` to run it."""
    if host not in LOOPBACK:
        raise ValueError("the dashboard only listens on loopback; use an SSH tunnel for remote access")
    audit = audit or AuditLog(source="dashboard")
    token = token or secrets.token_urlsafe(24)
    # The "try it" box does not write to the log, so experiments never skew the numbers.
    server = ThreadingHTTPServer((host, port), make_handler(audit, guard or Guard(), token))
    server.daemon_threads = True
    shown = f"[{host}]" if ":" in host else host
    return server, f"http://{shown}:{server.server_address[1]}/#{token}"
