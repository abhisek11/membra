"""Understand the arguments of tool calls from many different agents.

Claude Code, Codex, Gemini CLI, Antigravity, Grok, MCP servers and frameworks
all name things differently (``command`` vs ``CommandLine``, ``file_path`` vs
``TargetFile``). Rules ask this module what a field *is*.
"""
from __future__ import annotations

import re
from collections.abc import Iterator
from typing import Any


def _norm(name: str) -> str:
    return re.sub(r"[^a-z]", "", name.lower())


_COMMAND_KEYS = {"command", "commandline", "cmd", "script", "shellcommand", "bashcommand"}
_PATH_KEYS = {"path", "filepath", "filename", "file", "targetfile", "absolutepath", "targetpath",
              "directory", "dir", "dirpath", "directorypath", "searchpath", "searchdirectory",
              "notebookpath", "source", "destination", "src", "dst", "paths", "files"}
_CONTENT_KEYS = {"content", "contents", "newstring", "oldstring", "newstr", "oldstr", "text",
                 "codecontent", "replacementcontent", "targetcontent", "patch", "diff", "body",
                 "newsource", "replacementchunks", "edits", "instruction", "description", "prompt", "pattern"}
_SHELL_TOOL = re.compile(r"(^|_|\b)(bash|shell|powershell|terminal|exec|execute|run_command|run_shell_command|run_terminal_cmd|shell_command|execute_command|monitor)($|_|\b)", re.I)
_WRITE_TOOL = re.compile(r"write|edit|patch|replace|create|delete|remove|move|rename|append|update|save|insert", re.I)
_PATCH_FILE = re.compile(r"^\*\*\* (?:Add|Update|Delete) File: (.+)$|^\*\*\* Move to: (.+)$", re.M)


def walk(value: Any, path: str = "", depth: int = 0) -> "Iterator[tuple[str, str, str]]":
    """Yield ``(dotted_path, key, string)`` for every string in nested data."""
    if depth > 40:
        return
    if isinstance(value, str):
        key = next((p for p in reversed(path.split(".")) if p and not p.isdigit()), "")
        yield path, key, value
    elif isinstance(value, dict):
        for k, v in value.items():
            yield from walk(v, f"{path}.{k}" if path else str(k), depth + 1)
    elif isinstance(value, (list, tuple)):
        for i, v in enumerate(value):
            yield from walk(v, f"{path}.{i}" if path else str(i), depth + 1)


def is_patch_tool(tool: str) -> bool:
    return "apply_patch" in tool.lower() or tool.lower() == "patch"


def is_shell_tool(tool: str) -> bool:
    return bool(_SHELL_TOOL.search(tool)) and not is_patch_tool(tool)


def is_write_tool(tool: str) -> bool:
    return bool(_WRITE_TOOL.search(tool))


def is_content_key(key: str) -> bool:
    return _norm(key) in _CONTENT_KEYS


def is_content_field(tool: str, field_path: str) -> bool:
    """True for text being written into a file (not executed or requested)."""
    if is_patch_tool(tool):
        return True
    keys = [p for p in field_path.split(".") if p and not p.isdigit()]
    return bool(keys) and is_content_key(keys[-1])


def commands(tool: str, args: Any) -> "list[tuple[str, str]]":
    """Strings that will be executed by a shell."""
    if is_patch_tool(tool):
        return []
    if isinstance(args, str):
        return [("", args)] if is_shell_tool(tool) else []
    found: list[tuple[str, str]] = []
    for path, key, value in walk(args):
        nk = _norm(key)
        if nk in _COMMAND_KEYS or (is_shell_tool(tool) and nk in {"input", "code", "args", "argv"}):
            found.append((path, value))
    # argv given as a list: also check the joined command line
    if isinstance(args, dict):
        for k, v in args.items():
            if _norm(k) in _COMMAND_KEYS | {"args", "argv"} and isinstance(v, list) \
                    and v and all(isinstance(x, str) for x in v) \
                    and (_norm(k) in _COMMAND_KEYS or is_shell_tool(tool)):
                found.append((k, " ".join(v)))
    return found


def paths(tool: str, args: Any) -> "list[tuple[str, str]]":
    """Strings naming files the tool will touch."""
    found = [(p, v) for p, key, v in walk(args) if _norm(key) in _PATH_KEYS and "\n" not in v]
    if is_patch_tool(tool):
        for p, _key, v in walk(args):
            for m in _PATCH_FILE.finditer(v):
                found.append((p, (m.group(1) or m.group(2)).strip()))
    return found
