"""Apply a Guard to a whole request or response."""
from __future__ import annotations

import json
from collections.abc import Callable

from ..engine import Guard
from ..models import Decision, MembraBlocked
from . import formats

Approver = Callable[[Decision], bool]


def enforce(decision: Decision, approver: "Approver | None" = None) -> Decision:
    """Raise unless the decision lets content through (asking if needed)."""
    if decision.blocked:
        raise MembraBlocked(decision)
    if decision.needs_approval and not (approver and approver(decision) is True):
        raise MembraBlocked(decision)
    return decision


def inspect_request(guard: Guard, fmt: str, body: dict,
                    approver: "Approver | None" = None) -> "tuple[bool, list[Decision]]":
    """Check ``body`` in place. Returns ``(was_modified, decisions)``."""
    decisions, modified = [], False
    for tool in formats.request_tools(fmt, body):
        decisions.append(enforce(
            guard.check_tool_definition(tool.name, tool.description, tool.schema), approver))
    for ref in list(formats.request_texts(fmt, body)):
        if ref.stage.value == "tool_result":
            decision = guard.check_tool_result(ref.tool, ref.text)
        else:
            decision = guard.check_input(ref.text)
        decisions.append(enforce(decision, approver))
        if decision.redacted:
            formats.set_path(body, ref.path, decision.text)
            modified = True
    return modified, decisions


def inspect_response(guard: Guard, fmt: str, view: dict, target=None,
                     approver: "Approver | None" = None,
                     check_tool_calls: bool = True) -> "tuple[bool, list[Decision]]":
    """Check the response described by ``view``; write redactions into ``target``
    (defaults to ``view``)."""
    target = view if target is None else target
    texts, calls = formats.response_parts(fmt, view)
    decisions, modified = [], False
    for ref in texts:
        decision = enforce(guard.check_output(ref.text), approver)
        decisions.append(decision)
        if decision.redacted:
            formats.set_path(target, ref.path, decision.text)
            modified = True
    for call in calls if check_tool_calls else ():
        decision = enforce(guard.check_tool_call(call.name, call.args), approver)
        decisions.append(decision)
        if decision.redacted:
            value = json.dumps(decision.args) if call.encoded else decision.args
            formats.set_path(target, call.path, value)
            modified = True
    return modified, decisions
