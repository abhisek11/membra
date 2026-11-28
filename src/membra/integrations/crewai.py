"""CrewAI: global hooks for tool and model calls, plus a task guardrail.

    from membra.integrations.crewai import install_hooks, task_guardrail

    uninstall = install_hooks()                      # every crew in this process
    Task(..., guardrail=task_guardrail())            # validate one task's output

CrewAI swallows ordinary exceptions raised by hooks (the call would proceed), so
every hook here turns its own failures into ``HookAborted``.
"""
from __future__ import annotations

from collections.abc import Callable
from typing import Any

try:
    from crewai.hooks import HookAborted, InterceptionPoint, register_hook, unregister_hook
except ImportError as exc:  # pragma: no cover
    raise ImportError("this integration needs CrewAI>=1.15: pip install 'membra-guard[crewai]'") from exc

from ..engine import Guard
from ..providers.pipeline import Approver
from .generic import message_text, permitted, refusal

SOURCE = "membra"


def _fail_closed(hook: Callable) -> Callable:
    def wrapper(context):
        try:
            return hook(context)
        except HookAborted:
            raise
        except Exception as exc:
            raise HookAborted(reason=f"Membra could not inspect this call ({type(exc).__name__})",
                              source=SOURCE) from exc
    return wrapper


def install_hooks(guard: "Guard | None" = None, *, approver: "Approver | None" = None,
                  model_calls: bool = True) -> "Callable[[], None]":
    """Register global hooks and return a function that removes them."""
    guard = guard or Guard()

    def require(decision):
        if not permitted(decision, approver):
            raise HookAborted(reason=decision.reason, source=SOURCE)

    def pre_tool(ctx):
        decision = guard.check_tool_call(ctx.tool_name, ctx.tool_input)
        require(decision)
        if decision.redacted:
            ctx.tool_input.clear()                 # must be mutated in place
            ctx.tool_input.update(decision.args)

    def post_tool(ctx):
        if ctx.tool_result is None:
            return None
        decision = guard.check_tool_result(ctx.tool_name, ctx.tool_result)
        if not permitted(decision, approver):
            return refusal(decision)
        return decision.text if decision.redacted else None

    def pre_model(ctx):
        for message in ctx.messages:
            if not isinstance(message, dict) or message.get("role") in ("system", "assistant"):
                continue
            text = message_text(message.get("content"))
            if message.get("role") == "user":
                decision = guard.check_input(text)
            else:
                decision = guard.check_tool_result(str(message.get("name", "")), text)
            require(decision)
            if decision.redacted:
                if not isinstance(message.get("content"), str):
                    raise HookAborted(reason=decision.reason, source=SOURCE)
                message["content"] = decision.text

    def post_model(ctx):
        if not isinstance(ctx.response, str):
            return None
        decision = guard.check_output(ctx.response)
        if not permitted(decision, approver):
            return refusal(decision)
        return decision.text if decision.redacted else None

    hooks: "list[tuple[Any, Callable]]" = [
        (InterceptionPoint.PRE_TOOL_CALL, _fail_closed(pre_tool)),
        (InterceptionPoint.POST_TOOL_CALL, _fail_closed(post_tool)),
    ]
    if model_calls:
        hooks += [(InterceptionPoint.PRE_MODEL_CALL, _fail_closed(pre_model)),
                  (InterceptionPoint.POST_MODEL_CALL, _fail_closed(post_model))]
    for point, hook in hooks:
        register_hook(point, hook)

    def uninstall() -> None:
        for point, hook in hooks:
            unregister_hook(point, hook)

    return uninstall


def task_guardrail(guard: "Guard | None" = None) -> "Callable":
    """A ``Task(guardrail=...)`` function: reject or redact a task's output."""
    guard = guard or Guard()

    def membra_guardrail(result):
        decision = guard.check_output(getattr(result, "raw", None) or str(result))
        if not decision.allowed:
            return False, refusal(decision)
        return True, decision.text

    return membra_guardrail
