"""``membra hook <agent>``: read one event on stdin, write the verdict."""
from __future__ import annotations

import json
import logging
import sys

from ..audit import AuditLog
from ..engine import Guard
from ..policy import Policy
from . import adapters

MAX_INPUT = 16 * 1024 * 1024


def handle(agent: str, raw: str, guard: "Guard | None" = None, policy_path: str = "") -> adapters.Reply:
    name = agent
    try:
        name = adapters.canonical(agent)
        if len(raw) > MAX_INPUT:
            raise adapters.HookProtocolError("hook input too large")
        payload = json.loads(raw)
        # Grok may be running a Claude hook file; answer failures in its dialect.
        if isinstance(payload, dict) and "hookEventName" in payload:
            name = "grok"
        event = adapters.parse(agent, payload)
        if guard is None:
            policy = Policy.load(policy_path) if policy_path else Policy.discover()
            guard = Guard(policy, audit=AuditLog(source=f"hook:{event.dialect}", log_clean=False))
        return adapters.respond(event, adapters.evaluate(guard, event))
    except Exception as exc:
        return adapters.failure(name, "", f"{type(exc).__name__}: {exc}"[:300])


def main(agent: str, policy_path: str = "") -> int:
    logging.getLogger("membra").addHandler(logging.NullHandler())
    try:
        raw = sys.stdin.buffer.read(MAX_INPUT + 1).decode("utf-8", "replace")
    except OSError as exc:
        raw = f"unreadable: {exc}"
    reply = handle(agent, raw, policy_path=policy_path)
    if reply.stdout:
        sys.stdout.write(reply.stdout + "\n")
    if reply.stderr:
        sys.stderr.write(reply.stderr + "\n")
    return reply.exit_code
