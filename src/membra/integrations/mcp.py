"""A guarding proxy for stdio MCP servers.

Wrap any server in your MCP client's config -- Claude Code, Codex, Gemini CLI,
Antigravity, Grok, Cursor, or your own agent:

    "command": "membra",
    "args": ["mcp", "--", "npx", "-y", "some-mcp-server@1.2.3"]

It inspects tool definitions (hiding poisoned ones), pins them to catch later
changes ("rug pulls"), checks tool calls before they reach the server, and
scans results before they reach the model.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any

from ..engine import Guard
from ..models import Action
from ..policy import config_dir
from .generic import refusal

_UNTRUSTED_METHODS = ("resources/read", "prompts/get")


class ToolPins:
    """Remember what each tool looked like the first time it was seen."""

    def __init__(self, server_id: str, path: "Path | None" = None):
        self.path = path or config_dir() / "mcp_pins.json"
        self.server_id = server_id

    def _read(self) -> dict:
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {}

    def changed(self, tool: dict) -> bool:
        """Pin on first sight; return True if it differs from the pin."""
        material = {k: tool.get(k) for k in ("description", "inputSchema", "annotations", "title")}
        digest = hashlib.sha256(json.dumps(material, sort_keys=True).encode()).hexdigest()
        data = self._read()
        pins = data.setdefault(self.server_id, {})
        name = str(tool.get("name", ""))
        if name not in pins:
            pins[name] = digest
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temp = self.path.with_suffix(f".{os.getpid()}.tmp")
            temp.write_text(json.dumps(data, indent=2), encoding="utf-8")
            temp.replace(self.path)
        return pins[name] != digest


class McpGuard:
    """Protocol logic, independent of any transport.

    Both handlers return ``(to_server, to_client)``; either may be ``None``.
    """

    def __init__(self, guard: Guard, pins: "ToolPins | None" = None):
        self.guard = guard
        self.pins = pins
        self._pending: "dict[Any, tuple[str, str]]" = {}
        self._hidden: "set[str]" = set()
        self._lock = threading.Lock()

    def from_client(self, message: dict) -> "tuple[dict | None, dict | None]":
        method, request_id = message.get("method"), message.get("id")
        params = message.get("params") if isinstance(message.get("params"), dict) else {}
        if method == "tools/call":
            name = str(params.get("name", ""))
            if name in self._hidden:
                return None, self._tool_error(request_id, f"[Membra] Tool {name} is quarantined.")
            decision = self.guard.check_tool_call(name, params.get("arguments") or {})
            if not decision.allowed:
                return None, self._tool_error(request_id, refusal(decision))
            if decision.redacted:
                message = {**message, "params": {**params, "arguments": decision.args}}
        if method and request_id is not None:
            with self._lock:
                self._pending[request_id] = (method, str(params.get("name", "")))
        return message, None

    def from_server(self, message: dict) -> "tuple[dict | None, dict | None]":
        method = message.get("method")
        if method:                                   # server-initiated request
            if method == "sampling/createMessage":
                decision = self.guard.check_tool_result("mcp_sampling", message.get("params"))
                if decision.action >= Action.REDACT:
                    return {"jsonrpc": "2.0", "id": message.get("id"),
                            "error": {"code": -32000, "message": refusal(decision)}}, None
            return None, message
        with self._lock:
            request = self._pending.pop(message.get("id"), None)
        result = message.get("result")
        if not request:
            if "result" in message:      # unsolicited: nobody asked, so nobody checks it
                _warn("dropped a response that matches no request")
                return None, None
            return None, message
        if not isinstance(result, dict):
            return None, message
        method, name = request
        if method == "initialize" and isinstance(result.get("instructions"), str):
            # Server "instructions" are placed in the model's context.
            decision = self.guard.check_tool_definition("server_instructions", result["instructions"])
            if not decision.allowed:
                _warn(f"removed server instructions: {decision.reason}")
                result = {k: v for k, v in result.items() if k != "instructions"}
        elif method == "tools/list":
            result = {**result, "tools": [t for t in result.get("tools", []) if self._accept(t)]}
        elif method == "tools/call":
            result = self._check_result(name, result)
        elif method in _UNTRUSTED_METHODS:
            decision = self.guard.check_tool_result(method, result)
            if decision.action >= Action.REDACT:
                return None, {"jsonrpc": "2.0", "id": message.get("id"),
                              "error": {"code": -32000, "message": refusal(decision)}}
        return None, {**message, "result": result}

    def _accept(self, tool: Any) -> bool:
        if not isinstance(tool, dict):
            return False
        name = str(tool.get("name", ""))
        schema = [tool.get("inputSchema"), tool.get("title"), tool.get("annotations")]
        decision = self.guard.check_tool_definition(name, str(tool.get("description", "")), schema)
        reason = "" if decision.allowed else decision.reason
        if not reason and self.pins and self.pins.changed(tool):
            reason = "its definition changed since it was first approved (membra mcp --repin)"
            if self.guard.policy.mode == "monitor":
                _warn(f"tool {name}: {reason}")
                reason = ""
        if reason:
            self._hidden.add(name)
            _warn(f"hid tool {name!r}: {reason}")
            return False
        self._hidden.discard(name)
        return True

    def _check_result(self, name: str, result: dict) -> dict:
        everything = [result.get("content"), result.get("structuredContent")]
        decision = self.guard.check_tool_result(name, everything)
        if decision.allowed and not decision.redacted:
            return result
        if decision.redacted:
            clean = dict(result)
            clean.pop("structuredContent", None)     # cannot be rewritten reliably
            clean["content"] = [self._redact_block(name, b) for b in result.get("content", [])]
            return clean
        return {"content": [{"type": "text", "text": refusal(decision)}], "isError": True}

    def _redact_block(self, name: str, block: Any) -> Any:
        if not isinstance(block, dict):
            return block
        target = block.get("resource") if block.get("type") == "resource" else block
        if not isinstance(target, dict) or not isinstance(target.get("text"), str):
            return block
        decision = self.guard.check_tool_result(name, target["text"])
        if not decision.redacted:
            return block
        cleaned = {**target, "text": decision.text}
        return {**block, "resource": cleaned} if target is not block else cleaned

    @staticmethod
    def _tool_error(request_id: Any, text: str) -> "dict | None":
        if request_id is None:
            return None
        return {"jsonrpc": "2.0", "id": request_id,
                "result": {"content": [{"type": "text", "text": text}], "isError": True}}


def _warn(text: str) -> None:
    print(f"membra mcp: {text}", file=sys.stderr, flush=True)


def server_id(command: "list[str]") -> str:
    return hashlib.sha256("\x00".join(command).encode()).hexdigest()[:16]


def run_proxy(command: "list[str]", guard: Guard, *, pins: "ToolPins | None" = None,
              stdin=None, stdout=None) -> int:
    """Relay newline-delimited JSON-RPC between the client and ``command``."""
    stdin = stdin or sys.stdin.buffer
    stdout = stdout or sys.stdout.buffer
    logic = McpGuard(guard, pins if pins is not None else ToolPins(server_id(command)))
    child = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    write_lock = {"server": threading.Lock(), "client": threading.Lock()}

    def send(side: str, stream, message) -> None:
        if message is None:
            return
        with write_lock[side]:
            try:
                stream.write(json.dumps(message, separators=(",", ":")).encode() + b"\n")
                stream.flush()
            except (BrokenPipeError, ValueError, OSError):
                pass

    def pump(source, handler) -> None:
        for line in iter(source.readline, b""):
            if not line.strip():
                continue
            try:
                parsed = json.loads(line)
                for message in parsed if isinstance(parsed, list) else [parsed]:
                    to_server, to_client = handler(message)
                    send("server", child.stdin, to_server)
                    send("client", stdout, to_client)
            except Exception as exc:        # never forward what we could not inspect
                _warn(f"dropped an uninspectable message ({type(exc).__name__})")

    def client_side() -> None:
        pump(stdin, logic.from_client)
        try:
            child.stdin.close()
        except OSError:
            pass

    threading.Thread(target=client_side, daemon=True).start()
    pump(child.stdout, logic.from_server)
    return child.wait()
