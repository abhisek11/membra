"""Policy: turns findings into actions.

A policy is plain data, loadable from TOML or JSON. Keys such as
``"secret@tool_call"`` override ``"secret"`` for one stage only.
"""
from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict, dataclass, field, fields
from fnmatch import fnmatchcase
from pathlib import Path

from .models import Action, Stage

DEFAULT_ACTIONS: "dict[str, str]" = {
    "prompt_injection": "block",
    "hidden_text": "warn",
    "hidden_text@tool_definition": "block",
    "tool_poisoning": "block",
    "secret": "redact",
    "secret@tool_call": "ask",
    "pii": "redact",
    "pii@tool_call": "warn",        # redacting here would corrupt files being edited
    "pii@tool_definition": "warn",
    "dangerous_command": "block",
    "risky_command": "ask",
    "exploit": "block",
    "exploit@input": "warn",        # people legitimately ask about exploit strings
    "exploit@output": "warn",
    "exploit@tool_result": "warn",
    "ssrf": "block",
    "private_network": "warn",
    "sensitive_path": "ask",
    "guard_tampering": "block",
    "exfiltration": "block",
    "tool_policy": "block",
    "scan_limit": "ask",
    "detector_error": "block",
}

DEFAULT_THRESHOLD = 0.6


@dataclass
class ToolRules:
    """Glob patterns matched against tool names. Checked deny -> ask -> allow."""

    deny: "list[str]" = field(default_factory=list)
    ask: "list[str]" = field(default_factory=list)
    allow: "list[str]" = field(default_factory=list)
    default: str = "allow"          # action for tools matching no list


@dataclass
class Policy:
    mode: str = "enforce"                                   # "enforce" | "monitor"
    actions: "dict[str, str]" = field(default_factory=dict)  # merged over defaults
    thresholds: "dict[str, float]" = field(default_factory=dict)
    tools: ToolRules = field(default_factory=ToolRules)
    allowed_domains: "list[str]" = field(default_factory=list)
    denied_domains: "list[str]" = field(default_factory=list)
    allowed_paths: "list[str]" = field(default_factory=list)  # globs exempt from path rules
    disabled_rules: "list[str]" = field(default_factory=list)  # rule-id globs
    max_chars: int = 2_000_000
    on_error: str = "block"                                  # "block" | "allow"

    def __post_init__(self) -> None:
        if self.mode not in ("enforce", "monitor"):
            raise ValueError("policy mode must be 'enforce' or 'monitor'")
        if self.on_error not in ("block", "allow"):
            raise ValueError("policy on_error must be 'block' or 'allow'")
        if isinstance(self.tools, dict):
            self.tools = _build(ToolRules, self.tools, "tools")
        self.actions = {**DEFAULT_ACTIONS, **self.actions}
        for value in [*self.actions.values(), self.tools.default]:
            Action.parse(value)

    def action_for(self, category: str, stage: Stage) -> Action:
        value = self.actions.get(f"{category}@{stage.value}") or self.actions.get(category, "warn")
        return Action.parse(value)

    def threshold_for(self, category: str, stage: Stage) -> float:
        return self.thresholds.get(
            f"{category}@{stage.value}", self.thresholds.get(category, DEFAULT_THRESHOLD)
        )

    def rule_disabled(self, rule_id: str) -> bool:
        return any(fnmatchcase(rule_id, pat) for pat in self.disabled_rules)

    # ---- loading -------------------------------------------------------
    @classmethod
    def from_dict(cls, data: dict) -> "Policy":
        return _build(cls, data, "policy")

    @classmethod
    def load(cls, path: "str | os.PathLike") -> "Policy":
        p = Path(path).expanduser()
        raw = p.read_text(encoding="utf-8")
        if p.suffix == ".toml":
            if sys.version_info >= (3, 11):
                import tomllib
            else:  # pragma: no cover - exercised only on 3.10
                import tomli as tomllib
            return cls.from_dict(tomllib.loads(raw))
        return cls.from_dict(json.loads(raw))

    @classmethod
    def discover(cls) -> "Policy":
        """Load the user's policy: ``$MEMBRA_POLICY``, else the user config dir.

        Project directories are intentionally NOT searched: a cloned repository
        must not be able to weaken the guard that protects you from it.
        """
        explicit = os.environ.get("MEMBRA_POLICY")
        if explicit:
            return cls.load(explicit)
        for name in ("policy.toml", "policy.json"):
            candidate = config_dir() / name
            if candidate.is_file():
                return cls.load(candidate)
        return cls()

    def to_dict(self) -> dict:
        return asdict(self)


def _build(cls, data: dict, where: str):
    """Construct a dataclass, rejecting unknown keys so typos are not silent."""
    known = {f.name for f in fields(cls)}
    unknown = set(data) - known
    if unknown:
        raise ValueError(f"unknown {where} key(s): {', '.join(sorted(unknown))}")
    return cls(**data)


def config_dir() -> Path:
    base = os.environ.get("MEMBRA_HOME")
    if base:
        return Path(base).expanduser()
    xdg = os.environ.get("XDG_CONFIG_HOME") or "~/.config"
    return Path(xdg).expanduser() / "membra"


TEMPLATE = """\
# Membra policy. Every key is optional; delete what you do not need.
mode = "enforce"            # "monitor" records decisions but never blocks
on_error = "block"          # what to do if a detector crashes
allowed_domains = []        # e.g. ["api.github.com", "*.mycorp.com"]
denied_domains = []
allowed_paths = []          # globs exempt from sensitive-path rules
disabled_rules = []         # e.g. ["pii.email"]

# allow | warn | redact | ask | block. "category@stage" overrides one stage.
# Stages: input, output, tool_call, tool_result, tool_definition
[actions]
prompt_injection = "block"
secret = "redact"
"secret@tool_call" = "ask"
risky_command = "ask"

[thresholds]
prompt_injection = 0.6

[tools]
deny = []                   # e.g. ["*transfer_funds*"]
ask = []                    # e.g. ["deploy*", "mcp__*__delete*"]
allow = []
default = "allow"           # use "ask" for a strict allow-list setup
"""
