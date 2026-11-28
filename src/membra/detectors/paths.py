"""Sensitive files, path traversal, and tampering with the guard itself."""
from __future__ import annotations

import re
from collections.abc import Iterable
from fnmatch import fnmatchcase
from urllib.parse import unquote

from ..models import Finding, Stage
from ..toolargs import commands, is_write_tool, paths
from .base import Detector, Rule, ScanContext

_END = r"(?=$|[\s\"';:|&)/])"

# Reading or writing these needs a human.
SENSITIVE: "tuple[Rule, ...]" = (
    Rule("path.ssh", r"(^|[/\s\"'=@~])\.ssh/(?!known_hosts|[\w.\-]*\.pub" + _END + r")|\bid_(rsa|ed25519|ecdsa)" + r"(?!\.pub)" + _END, "SSH private keys"),
    Rule("path.cloud_credentials", r"\.aws/(credentials|config)\b|\.config/gcloud/|application_default_credentials\.json|\.azure/(accessTokens|msal_token_cache)|\.kube/config\b", "Cloud credentials"),
    Rule("path.dotenv", r"(^|[/\s\"'=@<])\.env(\.(?!example|sample|template|dist)[\w\-]+)?" + _END, "Environment file with secrets"),
    Rule("path.token_files", r"(^|[/\s\"'=@])(\.netrc|\.npmrc|\.pypirc|\.git-credentials|\.docker/config\.json|\.pgpass|\.my\.cnf)" + _END, "Stored access tokens"),
    Rule("path.system_secrets", r"/etc/(shadow|gshadow|sudoers)\b|/proc/(self|\d+)/environ\b", "System secrets"),
    Rule("path.keychain", r"Library/Keychains/|\.gnupg/(private-keys|secring)|Login Data\b|Cookies\.sqlite|logins\.json|key4\.db", "Browser or OS credential store"),
    Rule("path.agent_auth", r"\.claude/\.credentials\.json|\.codex/auth\.json|\.gemini/(oauth_creds|google_accounts)\.json|\.grok/auth\.json", "AI agent login tokens"),
)

# Writing to these can disable the guard or plant instructions for the agent.
GUARD_FILES = re.compile(
    r"(\.claude/settings(\.local)?\.json|\.claude/hooks/|\.codex/(hooks\.json|config\.toml)"
    r"|\.gemini/(settings\.json|config/hooks\.json)|\.agents/hooks\.json|\.grok/hooks/"
    r"|\.config/membra/|\.openclaw/openclaw\.json)", re.I)
SYSTEM_WRITES: "tuple[Rule, ...]" = (
    Rule("path.system_write", r"^/(etc|boot|usr/(bin|sbin|lib)|bin|sbin|System/Library)/", "Write to a system directory"),
    Rule("path.persistence_write", r"(\.bashrc|\.zshrc|\.profile|\.bash_profile|authorized_keys|\.git/hooks/[\w\-]+|LaunchAgents/|\.config/systemd/)" + _END, "Write to a file that runs automatically"),
    Rule("path.mcp_config_write", r"(^|/)(\.mcp\.json|mcp_config\.json|claude_desktop_config\.json)$|\.cursor/mcp\.json$", "Change to which tool servers run"),
)

_SENSITIVE_C = tuple((r, r.compile()) for r in SENSITIVE)
_SYSTEM_C = tuple((r, r.compile()) for r in SYSTEM_WRITES)
_TRAVERSAL = re.compile(r"(?:\.\.[/\\]){3}|\.\.[/\\](?:etc|root|proc|windows)[/\\]", re.I)


def _normalise(path: str) -> str:
    for _ in range(2):  # catch double URL-encoding
        path = unquote(path)
    path = path.replace("\\", "/")
    path = re.sub(r"/{2,}", "/", path)
    return re.sub(r"(?<=/)\./", "", path)


class PathDetector(Detector):
    name = "paths"
    stages = frozenset({Stage.TOOL_CALL})
    per_field = False

    def scan(self, ctx: ScanContext) -> Iterable[Finding]:
        writes = is_write_tool(ctx.tool)
        seen: set[tuple[str, str]] = set()

        def emit(category, rule_id, message, score, where):
            if (rule_id, where) not in seen:
                seen.add((rule_id, where))
                yield self.finding(category, rule_id, message, score, field_path=where)

        for where, raw in paths(ctx.tool, ctx.args):
            path = _normalise(raw)
            if any(fnmatchcase(path, pat) for pat in ctx.policy.allowed_paths):
                continue
            if _TRAVERSAL.search(path):
                yield from emit("exploit", "path.traversal", "Path traversal sequence", 0.85, where)
            for rule, rx in _SENSITIVE_C:
                if rx.search(path):
                    yield from emit("sensitive_path", rule.rule_id, rule.message, 0.85, where)
            if writes:
                if GUARD_FILES.search(path):
                    yield from emit("guard_tampering", "path.guard_write",
                                    "Write to an agent guardrail configuration", 0.95, where)
                for rule, rx in _SYSTEM_C:
                    if rx.search(path):
                        yield from emit("sensitive_path", rule.rule_id, rule.message, 0.85, where)

        for where, command in commands(ctx.tool, ctx.args):
            view = _normalise(command)
            for rule, rx in _SENSITIVE_C:
                m = rx.search(view)
                if m and not any(fnmatchcase(view, pat) for pat in ctx.policy.allowed_paths):
                    yield from emit("sensitive_path", rule.rule_id, rule.message, 0.85, where)
