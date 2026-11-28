"""Add or remove Membra hooks in each agent's configuration file."""
from __future__ import annotations

import json
import os
import shlex
import shutil
import site
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from .adapters import canonical

INSTALLABLE = ("claude", "codex", "gemini", "antigravity", "grok")
_MARKER = "membra hook "

NOTES = {
    "claude": "Restart Claude Code, then run /hooks to confirm the entries are listed.",
    "codex": "Run /hooks inside Codex and TRUST the new hooks, or they will not run. "
             "Older Codex versions have no hooks: update Codex first.",
    "gemini": "Restart Gemini CLI.",
    "antigravity": "Restart agy. Only tool calls are guarded (agy has no blocking prompt hook). "
                   "Hooks may be skipped with --dangerously-skip-permissions.",
    "grok": "Only tool calls can be blocked in Grok Build, and it fails open if a hook crashes "
            "or times out. For project installs run /hooks-trust.",
}


class InstallError(RuntimeError):
    pass


@dataclass
class Plan:
    agent: str
    path: Path
    before: "str | None"
    after: dict

    @property
    def rendered(self) -> str:
        return json.dumps(self.after, indent=2) + "\n"


def config_path(agent: str, project: bool = False) -> Path:
    agent = canonical(agent)
    if agent not in INSTALLABLE:
        raise InstallError(f"{agent} uses a plugin instead; see docs/guides/openclaw.md")
    root = Path.cwd() if project else Path.home()
    codex_home = os.environ.get("CODEX_HOME")
    if agent == "claude":
        return root / ".claude" / "settings.json"
    if agent == "codex":
        if codex_home and not project:
            return Path(codex_home) / "hooks.json"
        return root / ".codex" / "hooks.json"
    if agent == "gemini":
        return root / ".gemini" / "settings.json"
    if agent == "antigravity":
        return root / ".agents" / "hooks.json" if project else root / ".gemini" / "config" / "hooks.json"
    return root / ".grok" / "hooks" / "membra.json"


def hook_command(agent: str, policy: str = "") -> str:
    # Keep the working directory off sys.path: a repository containing its own
    # "membra" package must not be able to replace the guard.
    isolate = "-P" if sys.version_info >= (3, 11) else "-I"
    if isolate == "-I" and Path(__file__).resolve().is_relative_to(Path(site.getusersitepackages()).resolve()):
        # -I hides user site-packages, so the hook would not start (and agents fail open).
        raise InstallError("on Python 3.10, install Membra in a virtualenv or with pipx, not --user")
    argv = [sys.executable, isolate, "-m", "membra", "hook", agent]
    if policy:
        argv += ["--policy", str(Path(policy).expanduser().resolve())]
    return subprocess.list2cmdline(argv) if os.name == "nt" else shlex.join(argv)


def _desired(agent: str, command: str) -> "dict[str, list]":
    def group(timeout: int, matcher: "str | None" = None, **extra) -> dict:
        handler = {"type": "command", "command": command, "timeout": timeout, **extra}
        return {**({"matcher": matcher} if matcher is not None else {}), "hooks": [handler]}

    if agent == "claude":
        return {"PreToolUse": [group(30, "*", onFailure="block")],
                "UserPromptSubmit": [group(30)],
                "PostToolUse": [group(30, "*")]}
    if agent == "codex":
        return {"PreToolUse": [group(30)], "UserPromptSubmit": [group(30)], "PostToolUse": [group(30)]}
    if agent == "gemini":  # milliseconds
        return {"BeforeTool": [group(30000, ".*", name="membra")],
                "BeforeAgent": [group(30000, name="membra")],
                "AfterTool": [group(30000, ".*", name="membra")]}
    if agent == "antigravity":
        return {"PreToolUse": [group(30, ".*")]}
    return {"PreToolUse": [group(10)]}


def _without_membra(groups: list) -> list:
    kept = []
    for group in groups:
        if not isinstance(group, dict) or not isinstance(group.get("hooks"), list):
            kept.append(group)
            continue
        handlers = [h for h in group["hooks"]
                    if not (isinstance(h, dict) and _MARKER in str(h.get("command", "")))]
        if handlers:
            kept.append({**group, "hooks": handlers})
    return kept


def plan(agent: str, *, project: bool = False, policy: str = "", remove: bool = False) -> Plan:
    agent = canonical(agent)
    path = config_path(agent, project)
    before = path.read_text(encoding="utf-8") if path.is_file() else None
    try:
        data = json.loads(before) if before and before.strip() else {}
        if not isinstance(data, dict):
            raise ValueError("top level is not an object")
    except ValueError as exc:
        raise InstallError(f"{path} is not valid JSON ({exc}); fix it first. Nothing was changed.") from exc

    desired = {} if remove else _desired(agent, hook_command(agent, policy))
    if agent == "antigravity":
        data.pop("membra", None)
        if desired:
            data["membra"] = desired
        return Plan(agent, path, before, data)

    hooks = data.get("hooks", {})
    if not isinstance(hooks, dict):
        raise InstallError(f"'hooks' in {path} is not an object. Nothing was changed.")
    merged = {}
    for event in [*hooks, *(e for e in desired if e not in hooks)]:
        existing = hooks.get(event, [])
        if not isinstance(existing, list):
            raise InstallError(f"hooks.{event} in {path} is not a list. Nothing was changed.")
        groups = _without_membra(existing) + desired.get(event, [])
        if groups:
            merged[event] = groups
    if merged:
        data["hooks"] = merged
    else:
        data.pop("hooks", None)
    return Plan(agent, path, before, data)


def apply(change: Plan) -> "Path | None":
    """Write the plan. Returns the backup path, if the file already existed."""
    change.path.parent.mkdir(parents=True, exist_ok=True)
    backup = None
    if change.before is not None:
        backup = change.path.with_name(change.path.name + ".membra.bak")
        shutil.copy2(change.path, backup)
    temp = change.path.with_name(change.path.name + ".membra.tmp")
    temp.write_text(change.rendered, encoding="utf-8")
    if change.before is not None:
        shutil.copymode(change.path, temp)
    os.replace(temp, change.path)
    return backup


def installed(agent: str, project: bool = False) -> bool:
    path = config_path(agent, project)
    return path.is_file() and _MARKER in path.read_text(encoding="utf-8", errors="replace")
