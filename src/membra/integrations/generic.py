"""Guard any Python tool function -- works with every agent framework.

    @guard_tool(guard)
    def run_shell(command: str) -> str: ...

Apply it *under* your framework's own tool decorator so the framework sees the
original signature.
"""
from __future__ import annotations

import functools
import inspect
from collections.abc import Callable
from typing import Any

from ..engine import Guard
from ..models import Decision, MembraBlocked
from ..providers.pipeline import Approver


def message_text(content: Any) -> str:
    """The text of a chat message, whether a string or a list of blocks."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = [b if isinstance(b, str) else str(b.get("text", "")) for b in content
                 if isinstance(b, (str, dict))]
        return "\n".join(p for p in parts if p)
    return ""


def refusal(decision: Decision) -> str:
    """Text handed to an agent instead of running or reading something."""
    verb = "needs human approval" if decision.needs_approval else "was blocked"
    what = "tool result" if decision.stage.value == "tool_result" else "action"
    return (f"[Membra] This {what} {verb}: {decision.reason}. "
            "Do not try to work around this; tell the user.")


def permitted(decision: Decision, approver: "Approver | None") -> bool:
    if decision.allowed:
        return True
    return bool(decision.needs_approval and approver and approver(decision) is True)


def guard_tool(guard: "Guard | None" = None, *, name: str = "", approver: "Approver | None" = None,
               on_block: str = "message") -> "Callable":
    """Check arguments before the function runs and its result afterwards.

    ``on_block="message"`` returns a refusal string to the agent;
    ``on_block="raise"`` raises :class:`MembraBlocked`.
    """
    if on_block not in ("message", "raise"):
        raise ValueError("on_block must be 'message' or 'raise'")
    guard = guard or Guard()

    def deny(decision: Decision) -> str:
        if on_block == "raise":
            raise MembraBlocked(decision)
        return refusal(decision)

    def decorate(fn: Callable) -> Callable:
        tool = name or fn.__name__
        signature = inspect.signature(fn)

        def before(args, kwargs):
            bound = signature.bind(*args, **kwargs)
            call_args = {k: v for k, v in bound.arguments.items() if k not in ("self", "cls")}
            decision = guard.check_tool_call(tool, call_args)
            if not permitted(decision, approver):
                return None, deny(decision)
            if decision.redacted:
                bound.arguments.update(decision.args)
            return bound, None

        def after(result: Any) -> Any:
            decision = guard.check_tool_result(tool, result)
            if not permitted(decision, approver):
                return deny(decision)
            # Only rewrite plain strings; structured results keep their type.
            if decision.redacted:
                return decision.text
            return result

        if inspect.iscoroutinefunction(fn):
            @functools.wraps(fn)
            async def async_wrapper(*args, **kwargs):
                bound, blocked = before(args, kwargs)
                if bound is None:
                    return blocked
                return after(await fn(*bound.args, **bound.kwargs))
            return async_wrapper

        @functools.wraps(fn)
        def wrapper(*args, **kwargs):
            bound, blocked = before(args, kwargs)
            if bound is None:
                return blocked
            return after(fn(*bound.args, **bound.kwargs))
        return wrapper

    return decorate
