"""Find the inspectable parts of each provider's wire format.

Everything works on plain dicts/lists, so the SDK wrapper and the HTTP gateway
share one implementation. Both snake_case (SDKs) and camelCase (Gemini REST)
spellings are accepted.

Formats: ``openai_chat``, ``openai_responses``, ``openai_completions``,
``openai_embeddings``, ``anthropic``, ``gemini``.
"""
from __future__ import annotations

import json
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

from ..models import Stage

Path = tuple


@dataclass
class TextRef:
    """A string inside a request or response, and where to write it back."""

    stage: Stage
    path: Path
    text: str
    tool: str = ""


@dataclass
class ToolDef:
    name: str
    description: str
    schema: Any


@dataclass
class ToolCall:
    name: str
    args: Any
    path: Path          # where the arguments live
    encoded: bool = False   # True when they are a JSON string


def _dict(value: Any) -> dict:
    return value if isinstance(value, dict) else {}


def _list(value: Any) -> list:
    return value if isinstance(value, list) else []


def _either(d: dict, snake: str, camel: str) -> "tuple[str, Any]":
    return (snake, d[snake]) if snake in d else (camel, d.get(camel))


def _content(content: Any, path: Path, stage: Stage, tool: str = "") -> Iterator[TextRef]:
    """A string, or a list of typed blocks that may nest further content."""
    if isinstance(content, str):
        yield TextRef(stage, path, content, tool)
        return
    for i, block in enumerate(_list(content)):
        here = (*path, i)
        if isinstance(block, str):
            yield TextRef(stage, here, block, tool)
            continue
        block = _dict(block)
        kind = block.get("type", "")
        if kind == "tool_result":                                  # Anthropic
            yield from _content(block.get("content"), (*here, "content"), Stage.TOOL_RESULT, tool)
        elif kind == "document":
            source = _dict(block.get("source"))
            if source.get("type") == "text" and isinstance(source.get("data"), str):
                yield TextRef(Stage.TOOL_RESULT, (*here, "source", "data"), source["data"], tool)
            elif source.get("type") == "content":
                yield from _content(source.get("content"), (*here, "source", "content"), Stage.TOOL_RESULT, tool)
        elif isinstance(block.get("text"), str):
            yield TextRef(stage, (*here, "text"), block["text"], tool)


# ---------------------------------------------------------------- requests

def request_texts(fmt: str, body: dict) -> Iterator[TextRef]:
    if fmt in ("openai_chat", "anthropic"):
        for i, message in enumerate(_list(body.get("messages"))):
            message = _dict(message)
            role = message.get("role")
            if role in ("system", "developer", "assistant"):
                continue
            stage = Stage.TOOL_RESULT if role in ("tool", "function") else Stage.INPUT
            yield from _content(message.get("content"), ("messages", i, "content"), stage,
                                str(message.get("name") or ""))
    elif fmt == "openai_responses":
        value = body.get("input")
        if isinstance(value, str):
            yield TextRef(Stage.INPUT, ("input",), value)
        for i, item in enumerate(_list(value)):
            item = _dict(item)
            if str(item.get("type", "")).endswith("_output"):
                yield from _content(item.get("output"), ("input", i, "output"), Stage.TOOL_RESULT)
            elif item.get("role") == "user":
                yield from _content(item.get("content"), ("input", i, "content"), Stage.INPUT)
    elif fmt in ("openai_completions", "openai_embeddings"):
        key = "prompt" if fmt == "openai_completions" else "input"
        yield from _content(body.get(key), (key,), Stage.INPUT)
    elif fmt == "gemini":
        yield from _gemini_contents(body.get("contents"), ("contents",), "user")
    else:
        raise ValueError(f"unknown format {fmt!r}")


def _gemini_contents(value: Any, path: Path, role: str) -> Iterator[TextRef]:
    if isinstance(value, str):
        yield TextRef(Stage.INPUT, path, value)
    elif isinstance(value, list):
        for i, item in enumerate(value):
            yield from _gemini_contents(item, (*path, i), role)
    elif isinstance(value, dict):
        if "parts" in value:
            if value.get("role") != "model":
                yield from _gemini_contents(value.get("parts"), (*path, "parts"), role)
            return
        if isinstance(value.get("text"), str):
            yield TextRef(Stage.INPUT, (*path, "text"), value["text"])
        key, response = _either(value, "function_response", "functionResponse")
        if isinstance(response, dict):
            name = str(response.get("name", ""))
            yield from _strings(response.get("response"), (*path, key, "response"), Stage.TOOL_RESULT, name)


def _strings(value: Any, path: Path, stage: Stage, tool: str) -> Iterator[TextRef]:
    if isinstance(value, str):
        yield TextRef(stage, path, value, tool)
    elif isinstance(value, dict):
        for k, v in value.items():
            yield from _strings(v, (*path, k), stage, tool)
    elif isinstance(value, list):
        for i, v in enumerate(value):
            yield from _strings(v, (*path, i), stage, tool)


def request_tools(fmt: str, body: dict) -> Iterator[ToolDef]:
    """Tool definitions advertised to the model."""
    tools = body.get("tools")
    if fmt == "gemini":
        tools = tools or _dict(body.get("config")).get("tools")
    for tool in _list(tools):
        tool = _dict(tool)
        _key, declarations = _either(tool, "function_declarations", "functionDeclarations")
        candidates = _list(declarations) or [_dict(tool.get("function")) or tool]
        for spec in candidates:
            spec = _dict(spec)
            if not spec.get("name"):
                continue
            schema = spec.get("parameters") or spec.get("input_schema") or spec.get("parameters_json_schema")
            yield ToolDef(str(spec["name"]), str(spec.get("description") or ""), schema)


# ---------------------------------------------------------------- responses

def _decode_args(raw: Any) -> "tuple[Any, bool]":
    if isinstance(raw, str):
        try:
            return json.loads(raw or "{}"), True
        except json.JSONDecodeError:
            return {"input": raw}, False
    return raw if raw is not None else {}, False


def response_parts(fmt: str, body: dict) -> "tuple[list[TextRef], list[ToolCall]]":
    texts: "list[TextRef]" = []
    calls: "list[ToolCall]" = []

    def call(name, raw, path):
        args, encoded = _decode_args(raw)
        calls.append(ToolCall(str(name or ""), args, path, encoded))

    if fmt == "openai_chat":
        for i, choice in enumerate(_list(body.get("choices"))):
            message = _dict(_dict(choice).get("message"))
            base = ("choices", i, "message")
            for key in ("content", "refusal", "reasoning_content"):
                texts += _content(message.get(key), (*base, key), Stage.OUTPUT)
            for j, tc in enumerate(_list(message.get("tool_calls"))):
                tc = _dict(tc)
                if "function" in tc and tc["function"]:
                    fn = _dict(tc["function"])
                    call(fn.get("name"), fn.get("arguments"), (*base, "tool_calls", j, "function", "arguments"))
                elif "custom" in tc and tc["custom"]:
                    fn = _dict(tc["custom"])
                    call(fn.get("name"), fn.get("input"), (*base, "tool_calls", j, "custom", "input"))
            fn = _dict(message.get("function_call"))
            if fn:
                call(fn.get("name"), fn.get("arguments"), (*base, "function_call", "arguments"))
    elif fmt == "openai_completions":
        for i, choice in enumerate(_list(body.get("choices"))):
            texts += _content(_dict(choice).get("text"), ("choices", i, "text"), Stage.OUTPUT)
    elif fmt == "openai_responses":
        for i, item in enumerate(_list(body.get("output"))):
            item = _dict(item)
            kind = item.get("type", "")
            if kind == "message":
                texts += _content(item.get("content"), ("output", i, "content"), Stage.OUTPUT)
            elif kind in ("function_call", "mcp_call", "mcp_approval_request"):
                call(item.get("name"), item.get("arguments"), ("output", i, "arguments"))
            elif kind == "custom_tool_call":
                call(item.get("name"), item.get("input"), ("output", i, "input"))
            elif kind in ("shell_call", "local_shell_call", "apply_patch_call", "computer_call"):
                key = "operation" if kind == "apply_patch_call" else "action"
                name = {"shell_call": "shell", "local_shell_call": "shell"}.get(kind, kind[:-5])
                args = dict(_dict(item.get(key)))
                if isinstance(args.get("commands"), list):
                    args["command"] = "\n".join(map(str, args.pop("commands")))
                calls.append(ToolCall(name, args, ("output", i, key)))
    elif fmt == "anthropic":
        for i, block in enumerate(_list(body.get("content"))):
            block = _dict(block)
            if block.get("type") == "text":
                texts.append(TextRef(Stage.OUTPUT, ("content", i, "text"), str(block.get("text") or "")))
            elif block.get("type") in ("tool_use", "server_tool_use", "mcp_tool_use"):
                call(block.get("name"), block.get("input"), ("content", i, "input"))
    elif fmt == "gemini":
        for i, candidate in enumerate(_list(body.get("candidates"))):
            parts = _list(_dict(_dict(candidate).get("content")).get("parts"))
            for j, part in enumerate(parts):
                part = _dict(part)
                base = ("candidates", i, "content", "parts", j)
                if isinstance(part.get("text"), str):
                    texts.append(TextRef(Stage.OUTPUT, (*base, "text"), part["text"]))
                key, fc = _either(part, "function_call", "functionCall")
                if isinstance(fc, dict):
                    call(fc.get("name"), fc.get("args"), (*base, key, "args"))
                code_key, code = _either(part, "executable_code", "executableCode")
                if isinstance(code, dict):
                    calls.append(ToolCall("code_execution", {"code": code.get("code", "")}, (*base, code_key)))
    return texts, calls


# ---------------------------------------------------------------- streaming

def assemble_stream(fmt: str, events: "list[dict]") -> dict:
    """Rebuild a response-shaped dict from stream events, so that content split
    across chunks (a secret, a command) is inspected as a whole."""
    if fmt in ("openai_chat", "openai_completions"):
        choices: "dict[int, dict]" = {}
        for event in events:
            for choice in _list(_dict(event).get("choices")):
                choice = _dict(choice)
                slot = choices.setdefault(choice.get("index") or 0, {"text": "", "parts": {}, "calls": {}})
                slot["text"] += choice.get("text") or ""
                delta = _dict(choice.get("delta"))
                for key in ("content", "refusal", "reasoning_content"):
                    if isinstance(delta.get(key), str):
                        slot["parts"][key] = slot["parts"].get(key, "") + delta[key]
                tool_calls = list(_list(delta.get("tool_calls")))
                if delta.get("function_call"):
                    tool_calls.append({"index": -1, "function": delta["function_call"]})
                for tc in tool_calls:
                    fn = _dict(_dict(tc).get("function"))
                    c = slot["calls"].setdefault(_dict(tc).get("index") or 0, {"name": "", "arguments": ""})
                    c["name"] += fn.get("name") or ""
                    c["arguments"] += fn.get("arguments") or ""
        return {"choices": [
            {"text": s["text"], "message": {**s["parts"], "tool_calls": [{"function": c} for c in s["calls"].values()]}}
            for _i, s in sorted(choices.items())]}
    if fmt == "openai_responses":
        text: "dict[tuple, str]" = {}
        args: "dict[int, str]" = {}
        items: "dict[int, dict]" = {}
        for event in map(_dict, events):
            kind = event.get("type", "")
            index = event.get("output_index") or 0
            if kind.endswith(("output_text.delta", "refusal.delta")):
                key = (index, event.get("content_index") or 0)
                text[key] = text.get(key, "") + str(event.get("delta") or "")
            elif kind.endswith("arguments.delta"):
                args[index] = args.get(index, "") + str(event.get("delta") or "")
            elif kind in ("response.output_item.added", "response.output_item.done"):
                items[index] = _dict(event.get("item"))
            elif kind in ("response.completed", "response.incomplete"):
                for i, item in enumerate(_list(_dict(event.get("response")).get("output"))):
                    items[i] = _dict(item)
        output: "list[dict]" = [dict(v) for _k, v in sorted(items.items())]
        for index, value in args.items():
            item = items.get(index, {})
            if not item.get("arguments"):
                output.append({"type": "function_call", "name": item.get("name", ""), "arguments": value})
        # Deltas are scanned too, in case the final items were never sent.
        if text:
            output.append({"type": "message", "content": [{"text": v} for _k, v in sorted(text.items())]})
        return {"output": output}
    if fmt == "anthropic":
        blocks: "dict[int, dict]" = {}
        for event in map(_dict, events):
            kind = event.get("type")
            index = event.get("index") or 0
            if kind == "content_block_start":
                blocks[index] = {**_dict(event.get("content_block")), "_json": ""}
            elif kind == "content_block_delta":
                block = blocks.setdefault(index, {"type": "text", "text": "", "_json": ""})
                delta = _dict(event.get("delta"))
                if delta.get("type") == "text_delta":
                    block["text"] = (block.get("text") or "") + str(delta.get("text") or "")
                elif delta.get("type") == "input_json_delta":
                    block["_json"] += str(delta.get("partial_json") or "")
        content = []
        for _i, block in sorted(blocks.items()):
            raw = block.pop("_json", "")
            if raw:
                block["input"] = raw
            content.append(block)
        return {"content": content}
    if fmt == "gemini":
        text_by: "dict[int, str]" = {}
        others: "dict[int, list]" = {}
        for event in map(_dict, events):
            for n, candidate in enumerate(_list(event.get("candidates"))):
                candidate = _dict(candidate)
                index = candidate.get("index") or n
                for part in _list(_dict(candidate.get("content")).get("parts")):
                    part = _dict(part)
                    if isinstance(part.get("text"), str):
                        text_by[index] = text_by.get(index, "") + part["text"]
                    rest = {k: v for k, v in part.items() if k != "text"}
                    if rest:
                        others.setdefault(index, []).append(rest)
        return {"candidates": [
            {"content": {"parts": ([{"text": text_by[i]}] if i in text_by else []) + others.get(i, [])}}
            for i in sorted(set(text_by) | set(others))]}
    raise ValueError(f"streaming is not supported for {fmt!r}")


# ---------------------------------------------------------------- write-back

def set_path(root: Any, path: Path, value: Any) -> Any:
    """Assign ``value`` at ``path`` in nested dicts, lists or SDK objects."""
    target = root
    for step in path[:-1]:
        target = target[step] if isinstance(target, (dict, list)) else getattr(target, step)
    last = path[-1]
    if isinstance(target, (dict, list)):
        target[last] = value
    else:
        setattr(target, last, value)
    return root
