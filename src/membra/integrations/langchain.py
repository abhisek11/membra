"""LangChain / LangGraph agents (``create_agent``) middleware.

    from langchain.agents import create_agent
    from membra.integrations.langchain import MembraMiddleware

    agent = create_agent(model, tools, middleware=[MembraMiddleware()])

For plain chains and custom graphs use :class:`MembraCallbackHandler` or
:mod:`membra.integrations.langgraph`.
"""
from __future__ import annotations

from typing import Any

try:
    from langchain.agents.middleware import AgentMiddleware, hook_config
    from langchain_core.callbacks import BaseCallbackHandler
    from langchain_core.messages import AIMessage, ToolMessage
except ImportError as exc:  # pragma: no cover
    raise ImportError("this integration needs LangChain: pip install 'membra-guard[langchain]'") from exc

from ..engine import Guard
from ..models import Decision, MembraBlocked
from ..providers.pipeline import Approver, enforce
from .generic import message_text, permitted, refusal


def redacted_content(guard_check, content: Any) -> "tuple[Any, list[Decision]]":
    """Run ``guard_check`` on each text part, keeping the content's shape."""
    if isinstance(content, str):
        decision = guard_check(content)
        return (decision.text if decision.redacted else content), [decision]
    if not isinstance(content, list):
        return content, []
    # Scan the parts together as well, so splitting text cannot hide anything.
    decisions = [guard_check(message_text(content))]
    blocks = []
    for block in content:
        if isinstance(block, str):
            d = guard_check(block)
            blocks.append(d.text if d.redacted else block)
        elif isinstance(block, dict) and isinstance(block.get("text"), str):
            d = guard_check(block["text"])
            blocks.append({**block, "text": d.text} if d.redacted else block)
        else:
            blocks.append(block)
    return blocks, decisions


class MembraMiddleware(AgentMiddleware):
    """Guards model input, model output, tool calls and tool results.

    ``approver(decision) -> bool`` handles ``ask`` verdicts (it may call
    ``langgraph.types.interrupt`` to pause for a human). Without one, they are
    refused.
    """

    def __init__(self, guard: "Guard | None" = None, *, approver: "Approver | None" = None):
        super().__init__()
        self.guard = guard or Guard()
        self.approver = approver

    # ---- model input -----------------------------------------------------
    @hook_config(can_jump_to=["end"])
    def before_model(self, state, runtime):
        updates = []
        pending = []
        # Only messages since the model last spoke are new.
        for message in reversed(state["messages"]):
            if message.type == "ai":
                break
            pending.append(message)
        for message in reversed(pending):
            if message.type != "human":
                continue
            content, decisions = redacted_content(self.guard.check_input, message.content)
            for decision in decisions:
                if not permitted(decision, self.approver):
                    # Replace the offending message so it does not linger in history.
                    safe = message.model_copy(update={"content": "[removed by Membra]"})
                    return {"messages": [safe, AIMessage(content=refusal(decision))], "jump_to": "end"}
            if content != message.content:
                updates.append(message.model_copy(update={"content": content}))
        return {"messages": updates} if updates else None

    # ---- model output ----------------------------------------------------
    def after_model(self, state, runtime):
        message = state["messages"][-1]
        if message.type != "ai":
            return None
        content, decisions = redacted_content(self.guard.check_output, message.content)
        for decision in decisions:
            if not permitted(decision, self.approver):
                replaced = AIMessage(content=refusal(decision), id=message.id)
                return {"messages": [replaced]}
        if content != message.content:
            return {"messages": [message.model_copy(update={"content": content})]}
        return None

    # ---- tools -----------------------------------------------------------
    def _check_call(self, request):
        call = request.tool_call
        decision = self.guard.check_tool_call(call["name"], call.get("args") or {})
        if not permitted(decision, self.approver):
            return request, ToolMessage(content=refusal(decision), tool_call_id=call["id"],
                                        name=call["name"], status="error")
        if decision.redacted:
            request = request.override(tool_call={**call, "args": decision.args})
        return request, None

    def _check_result(self, request, result):
        if not isinstance(result, ToolMessage):
            update = getattr(result, "update", None)      # a LangGraph Command
            messages = update.get("messages", []) if isinstance(update, dict) else []
            checked = [self._check_result(request, m) if isinstance(m, ToolMessage) else m
                       for m in messages]
            if checked != messages:
                update["messages"] = checked
            return result
        name = request.tool_call["name"]
        content, decisions = redacted_content(
            lambda text: self.guard.check_tool_result(name, text), result.content)
        for decision in decisions:
            if not permitted(decision, self.approver):
                return result.model_copy(update={"content": refusal(decision), "status": "error",
                                                 "artifact": None})
        return result.model_copy(update={"content": content}) if content != result.content else result

    def wrap_tool_call(self, request, handler):
        request, blocked = self._check_call(request)
        return blocked or self._check_result(request, handler(request))

    async def awrap_tool_call(self, request, handler):
        request, blocked = self._check_call(request)
        return blocked or self._check_result(request, await handler(request))


class MembraCallbackHandler(BaseCallbackHandler):
    """Blocking callback for any LangChain runnable.

        chain.invoke(x, config={"callbacks": [MembraCallbackHandler()]})

    Callbacks cannot rewrite content, so verdicts that would redact also raise.
    """

    raise_error = True       # let MembraBlocked stop the run
    run_inline = True

    def __init__(self, guard: "Guard | None" = None, *, approver: "Approver | None" = None):
        self.guard = guard or Guard()
        self.approver = approver

    def _require_clean(self, decision: Decision) -> None:
        enforce(decision, self.approver)
        if decision.redacted:
            raise MembraBlocked(decision)

    def on_chat_model_start(self, serialized, messages, **kwargs):
        for batch in messages:
            for message in batch:
                text = message_text(message.content)
                if message.type == "human":
                    self._require_clean(self.guard.check_input(text))
                elif message.type == "tool":
                    self._require_clean(self.guard.check_tool_result(message.name or "", text))

    def on_llm_start(self, serialized, prompts, **kwargs):
        for prompt in prompts:
            self._require_clean(self.guard.check_input(prompt))

    def on_llm_end(self, response, **kwargs):
        for batch in response.generations:
            for generation in batch:
                self._require_clean(self.guard.check_output(generation.text or ""))
                message = getattr(generation, "message", None)
                for call in getattr(message, "tool_calls", None) or []:
                    self._require_clean(self.guard.check_tool_call(call["name"], call.get("args")))

    def on_tool_start(self, serialized, input_str, *, inputs=None, **kwargs):
        name = (serialized or {}).get("name", "")
        self._require_clean(self.guard.check_tool_call(name, inputs or {"input": input_str}))

    def on_tool_end(self, output, **kwargs):
        content = getattr(output, "content", output)
        self._require_clean(self.guard.check_tool_result(kwargs.get("name", ""), content))
