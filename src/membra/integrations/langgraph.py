"""Nodes for hand-built LangGraph graphs.

    from membra.integrations.langgraph import guard_node, route_on_block

    graph.add_node("guard_in", guard_node())
    graph.add_edge(START, "guard_in")
    graph.add_conditional_edges("guard_in", route_on_block("agent"), ["agent", END])

Wrap tool functions with :func:`membra.integrations.generic.guard_tool` to guard
actions. Agents made with ``create_agent`` should use ``MembraMiddleware``.
"""
from __future__ import annotations

try:
    from langchain_core.messages import AIMessage
    from langgraph.graph import END
except ImportError as exc:  # pragma: no cover
    raise ImportError("this integration needs LangGraph: pip install 'membra-guard[langchain]'") from exc

from ..engine import Guard
from ..providers.pipeline import Approver
from .generic import guard_tool, permitted, refusal
from .langchain import redacted_content

__all__ = ["guard_node", "route_on_block", "guard_tool", "BLOCK_MARKER"]

BLOCK_MARKER = "membra_blocked"


def guard_node(guard: "Guard | None" = None, *, messages_key: str = "messages",
               approver: "Approver | None" = None):
    """A node that inspects the latest message (human, AI or tool)."""
    guard = guard or Guard()

    def node(state):
        message = state[messages_key][-1]
        if message.type == "tool":
            def check(text):
                return guard.check_tool_result(message.name or "", text)
        else:
            check = guard.check_output if message.type == "ai" else guard.check_input
        content, decisions = redacted_content(check, message.content)
        for call in getattr(message, "tool_calls", None) or []:
            decisions.append(guard.check_tool_call(call["name"], call.get("args")))
        for decision in decisions:
            if not permitted(decision, approver):
                updates = [message.model_copy(update={"content": "[removed by Membra]", **(
                    {"tool_calls": []} if message.type == "ai" else {})})]
                updates.append(AIMessage(content=refusal(decision),
                                         additional_kwargs={BLOCK_MARKER: decision.to_dict()}))
                return {messages_key: updates}
        if content != message.content:
            return {messages_key: [message.model_copy(update={"content": content})]}
        return {}

    return node


def route_on_block(next_node: str, *, messages_key: str = "messages"):
    """Conditional edge: stop the graph if the guard node blocked."""

    def route(state):
        last = state[messages_key][-1]
        return END if BLOCK_MARKER in getattr(last, "additional_kwargs", {}) else next_node

    return route
