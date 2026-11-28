"""A small inline proxy: point any app, in any language, at it.

    membra gateway --port 8100
    OPENAI_BASE_URL=http://127.0.0.1:8100/v1
    ANTHROPIC_BASE_URL=http://127.0.0.1:8100

It also exposes ``POST /membra/v1/check`` so non-Python agents can ask for a
verdict directly. Only the endpoints listed in ``ROUTES`` are forwarded; unknown
endpoints are refused instead of passing through uninspected.
"""
from __future__ import annotations

import hmac
import json
import logging
import re
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

from ..engine import Guard
from ..models import Decision, MembraBlocked, Stage
from ..providers.formats import assemble_stream
from ..providers.pipeline import inspect_request, inspect_response

log = logging.getLogger("membra.gateway")

MAX_BODY = 20 * 1024 * 1024
MAX_RESPONSE = 50 * 1024 * 1024

# (path regex, provider, format, inspect response?)
ROUTES = (
    (re.compile(r"^(/openai)?/v1/chat/completions$"), "openai", "openai_chat", True),
    (re.compile(r"^(/openai)?/v1/responses$"), "openai", "openai_responses", True),
    (re.compile(r"^(/openai)?/v1/completions$"), "openai", "openai_completions", True),
    (re.compile(r"^(/openai)?/v1/embeddings$"), "openai", "openai_embeddings", False),
    (re.compile(r"^/v1/messages$"), "anthropic", "anthropic", True),
    (re.compile(r"^/v1/messages/count_tokens$"), "anthropic", "anthropic", False),
    (re.compile(r"^/v1(beta)?/models/[\w.\-]+:(generateContent|streamGenerateContent)$"), "gemini", "gemini", True),
    (re.compile(r"^/v1(beta)?/models/[\w.\-]+:countTokens$"), "gemini", "gemini", False),
)
_MODEL_LIST = re.compile(r"^(/openai)?/v1(beta)?/models(/[\w.\-]+)?$")

FORWARD_HEADERS = ("authorization", "x-api-key", "x-goog-api-key", "api-key", "anthropic-version",
                   "anthropic-beta", "openai-organization", "openai-project", "openai-beta",
                   "x-goog-api-client", "http-referer", "x-title", "user-agent", "accept")


@dataclass
class GatewayConfig:
    upstreams: "dict[str, str]" = field(default_factory=lambda: {
        "openai": "https://api.openai.com",
        "anthropic": "https://api.anthropic.com",
        "gemini": "https://generativelanguage.googleapis.com",
    })
    token: str = ""          # if set, callers must send X-Membra-Key
    timeout: float = 600.0


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None          # following redirects could leak API keys


_OPENER = urllib.request.build_opener(_NoRedirect)


def parse_sse(raw: bytes) -> "list[dict]":
    events = []
    text = raw.decode("utf-8", "replace").replace("\r\n", "\n")
    for block in text.split("\n\n"):
        data = "\n".join(line[5:].lstrip() for line in block.split("\n") if line.startswith("data:"))
        if data and data != "[DONE]":
            events.append(json.loads(data))
    return events


def check_payload(guard: Guard, payload: dict) -> Decision:
    """Body of ``POST /membra/v1/check``."""
    stage = Stage(payload.get("stage", "input"))
    if stage is Stage.TOOL_CALL:
        return guard.check_tool_call(str(payload.get("tool", "")), payload.get("args") or {})
    if stage is Stage.TOOL_RESULT:
        return guard.check_tool_result(str(payload.get("tool", "")), payload.get("text", ""))
    if stage is Stage.TOOL_DEFINITION:
        return guard.check_tool_definition(str(payload.get("tool", "")),
                                           str(payload.get("text", "")), payload.get("schema"))
    check = guard.check_input if stage is Stage.INPUT else guard.check_output
    return check(str(payload.get("text", "")))


def make_handler(guard: Guard, config: GatewayConfig):
    class Handler(BaseHTTPRequestHandler):
        server_version = "membra"
        sys_version = ""

        def log_message(self, fmt, *args):
            pass  # request lines may carry ?key=... ; never print them

        # ------------------------------------------------------------ utils
        def _send(self, status: int, body: bytes, content_type="application/json", action="allow"):
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Membra-Action", action)
            self.end_headers()
            self.wfile.write(body)

        def _json(self, status: int, obj: dict, action="allow"):
            self._send(status, json.dumps(obj).encode(), action=action)

        def _error(self, status: int, kind: str, message: str, action="block", **extra):
            # Shape understood by the OpenAI, Anthropic and Google SDKs.
            self._json(status, {"type": "error", "error": {
                "type": kind, "code": status, "message": message, **extra}}, action)

        def _authorised(self) -> bool:
            if not config.token:
                return True
            supplied = self.headers.get("X-Membra-Key", "")
            return hmac.compare_digest(supplied.encode(), config.token.encode())

        def _local_origin(self) -> bool:
            """Stop web pages from driving a localhost gateway (CSRF / DNS rebinding)."""
            if self.headers.get("Origin"):
                return False
            if config.token:
                return True
            host = urlsplit("//" + self.headers.get("Host", "")).hostname
            return host in ("127.0.0.1", "localhost", "::1")

        def _upstream(self, provider: str, method: str, body: "bytes | None"):
            split = urlsplit(self.path)
            path = split.path
            if path.startswith("/openai/"):
                path = path[len("/openai"):]
            url = config.upstreams[provider].rstrip("/")
            if url.endswith("/v1") and path.startswith("/v1/"):
                path = path[3:]
            url += path + (f"?{split.query}" if split.query else "")
            request = urllib.request.Request(url, data=body, method=method)
            for name in FORWARD_HEADERS:
                if self.headers.get(name):
                    request.add_header(name, self.headers[name])
            request.add_header("Accept-Encoding", "identity")
            if body is not None:
                request.add_header("Content-Type", "application/json")
            return _OPENER.open(request, timeout=config.timeout)

        def _relay(self, provider: str, method: str, body: "bytes | None"):
            """Return (status, content_type, bytes) from upstream, or None if handled."""
            try:
                with self._upstream(provider, method, body) as response:
                    data = response.read(MAX_RESPONSE + 1)
                    status, ctype = response.status, response.headers.get("Content-Type", "application/json")
            except urllib.error.HTTPError as exc:
                self._send(exc.code, exc.read(MAX_RESPONSE),
                           exc.headers.get("Content-Type", "application/json"))
                return None
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                log.warning("upstream %s failed: %s", provider, type(exc).__name__)
                self._error(502, "upstream_error", "Could not reach the upstream provider", "error")
                return None
            if len(data) > MAX_RESPONSE:
                self._error(502, "upstream_error", "Upstream response too large to inspect")
                return None
            return status, ctype, data

        # ------------------------------------------------------------ verbs
        def do_GET(self):
            path = urlsplit(self.path).path
            if path == "/membra/health":
                self._json(200, {"status": "ok"})
                return
            if not self._local_origin() or not self._authorised():
                self._error(401, "membra_unauthorized", "Missing or invalid Membra credentials")
                return
            if not _MODEL_LIST.match(path):
                self._error(404, "membra_unsupported", "Endpoint is not inspected by Membra")
                return
            if path.startswith("/v1beta"):
                provider = "gemini"
            elif self.headers.get("anthropic-version"):
                provider = "anthropic"
            else:
                provider = "openai"
            result = self._relay(provider, "GET", None)
            if result:
                self._send(result[0], result[2], result[1])

        def do_POST(self):
            path = urlsplit(self.path).path
            if not self._local_origin() or not self._authorised():
                self._error(401, "membra_unauthorized", "Missing or invalid Membra credentials")
                return
            try:
                length = int(self.headers.get("Content-Length", ""))
            except ValueError:
                self._error(411, "invalid_request_error", "Content-Length is required")
                return
            if not 0 <= length <= MAX_BODY:
                self._error(413, "invalid_request_error", "Request body too large")
                return
            raw = self.rfile.read(length)
            try:
                body = json.loads(raw.decode("utf-8"))
                if not isinstance(body, dict):
                    raise ValueError("not an object")
            except (UnicodeDecodeError, ValueError):
                self._error(400, "invalid_request_error", "Body must be a JSON object")
                return
            try:
                if path == "/membra/v1/check":
                    decision = check_payload(guard, body)
                    payload = decision.to_dict()
                    if decision.stage is Stage.TOOL_CALL:
                        payload["args"] = decision.args
                    else:
                        payload["text"] = decision.text
                    self._json(200, payload, decision.action.label)
                    return
                for pattern, provider, fmt, check_response in ROUTES:
                    if pattern.match(path):
                        self._proxy(provider, fmt, check_response, path, body)
                        return
                self._error(404, "membra_unsupported", "Endpoint is not inspected by Membra")
            except MembraBlocked as blocked:
                decision = blocked.decision
                self._error(403, "membra_blocked", str(blocked), decision.action.label,
                            membra=decision.to_dict())
            except Exception:
                log.exception("gateway failure")
                self._error(500, "membra_error", "Membra could not inspect this request")

        def _proxy(self, provider, fmt, check_response, path, body):
            modified, decisions = inspect_request(guard, fmt, body)
            action = "redact" if modified else "allow"
            result = self._relay(provider, "POST", json.dumps(body).encode())
            if not result:
                return
            status, ctype, data = result
            if check_response and 200 <= status < 300:
                if "text/event-stream" in ctype:
                    view = assemble_stream(fmt, parse_sse(data))
                    changed, found = inspect_response(guard, fmt, view)
                    if changed:
                        raise MembraBlocked(next(d for d in found if d.redacted))
                else:
                    view = json.loads(data)
                    streamed = isinstance(view, list)       # Gemini stream without alt=sse
                    if streamed:
                        view = assemble_stream(fmt, view)
                    changed, found = inspect_response(guard, fmt, view)
                    if changed:
                        if streamed:
                            raise MembraBlocked(next(d for d in found if d.redacted))
                        data, action = json.dumps(view).encode(), "redact"
            self._send(status, data, ctype, action)

    return Handler


def create_server(guard: "Guard | None" = None, host: str = "127.0.0.1", port: int = 8100,
                  config: "GatewayConfig | None" = None) -> ThreadingHTTPServer:
    config = config or GatewayConfig()
    if host not in ("127.0.0.1", "localhost", "::1") and not config.token:
        raise ValueError("refusing to listen on a non-loopback address without a gateway token "
                         "(set MEMBRA_GATEWAY_TOKEN)")
    server = ThreadingHTTPServer((host, port), make_handler(guard or Guard(), config))
    server.daemon_threads = True
    return server
