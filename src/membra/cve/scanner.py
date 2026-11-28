"""Find vulnerable AI-stack software and risky MCP server configurations."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from dataclasses import asdict, dataclass, field
from importlib import metadata
from pathlib import Path
from urllib.parse import urlsplit

from ..engine import Guard
from .db import AdvisoryDB, normalise

Package = tuple  # (ecosystem, name, version, where)

AGENT_CLIS = {"claude": "@anthropic-ai/claude-code", "codex": "@openai/codex",
              "gemini": "@google/gemini-cli", "openclaw": "openclaw"}
_RANK = {"CRITICAL": 4, "HIGH": 3, "MODERATE": 2, "LOW": 1, "UNKNOWN": 0}


@dataclass
class Issue:
    kind: str                 # "advisory" | "mcp"
    severity: str
    subject: str
    summary: str
    ids: "list[str]" = field(default_factory=list)
    fixed_in: str = ""
    where: str = ""
    exploited: bool = False

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Report:
    issues: "list[Issue]"
    packages_checked: int
    database_date: str
    notes: "list[str]" = field(default_factory=list)

    def worst(self) -> int:
        return max((_RANK.get(i.severity, 0) for i in self.issues), default=-1)


# ------------------------------------------------------------ collectors

def python_packages(site_packages: "str | None" = None) -> "list[Package]":
    kwargs = {"path": [site_packages]} if site_packages else {}
    where = site_packages or sys.prefix
    return [("PyPI", d.metadata["Name"], d.version, where)
            for d in metadata.distributions(**kwargs) if d.metadata["Name"]]


def file_packages(path: Path) -> "list[Package]":
    """Pinned versions from requirements files and common lock files."""
    text, name, where = path.read_text(encoding="utf-8"), path.name, str(path)
    if name == "package-lock.json":
        found = []
        for key, info in json.loads(text).get("packages", {}).items():
            if "node_modules/" in key and info.get("version"):
                package = info.get("name") or key.rsplit("node_modules/", 1)[1]
                found.append(("npm", package, info["version"], where))
        return found
    if name in ("uv.lock", "poetry.lock", "pdm.lock"):
        return [("PyPI", n, v, where) for n, v in re.findall(
            r'^\[\[package\]\]\s*\nname = "([^"]+)"\s*\nversion = "([^"]+)"', text, re.M)]
    if name.endswith(".txt"):
        return [("PyPI", n, v, where) for n, v in re.findall(
            r"^[ \t]*([A-Za-z0-9][\w.\-]*)(?:\[[^\]\n]*\])?[ \t]*==[ \t]*([\w.!+\-]+)", text, re.M)]
    raise ValueError(f"unsupported file: {name} (use requirements*.txt, uv.lock, poetry.lock, "
                     "pdm.lock or package-lock.json)")


def _run(argv: "list[str]") -> str:
    executable = shutil.which(argv[0])
    if not executable:
        return ""
    try:
        return subprocess.run([executable, *argv[1:]], capture_output=True, text=True,
                              timeout=30, cwd=str(Path.home())).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def agent_cli_packages() -> "list[Package]":
    found = []
    for command, package in AGENT_CLIS.items():
        match = re.search(r"\d+\.\d+\.\d+(?:-[\w.]+)?", _run([command, "--version"]))
        if match:
            found.append(("npm", package, match.group(0), f"{command} --version"))
    return found


def global_npm_packages() -> "list[Package]":
    try:
        tree = json.loads(_run(["npm", "ls", "-g", "--depth=0", "--json"]) or "{}")
    except ValueError:
        return []
    return [("npm", n, i["version"], "npm -g") for n, i in tree.get("dependencies", {}).items()
            if i.get("version")]


# ------------------------------------------------------------ MCP configs

def mcp_config_paths(project: "Path | None" = None) -> "list[Path]":
    home, project = Path.home(), project or Path.cwd()
    candidates = [
        project / ".mcp.json", project / ".cursor" / "mcp.json", project / ".gemini" / "settings.json",
        project / ".agents" / "mcp_config.json", project / ".vscode" / "mcp.json",
        home / ".claude.json", home / ".cursor" / "mcp.json", home / ".gemini" / "settings.json",
        home / ".gemini" / "config" / "mcp_config.json", home / ".codex" / "config.toml",
        home / ".grok" / "config.toml", home / ".config" / "Claude" / "claude_desktop_config.json",
        home / "Library" / "Application Support" / "Claude" / "claude_desktop_config.json",
    ]
    return [p for p in dict.fromkeys(candidates) if p.is_file()]


def _servers(path: Path) -> "dict[str, dict]":
    if path.suffix == ".toml":
        if sys.version_info >= (3, 11):
            import tomllib
        else:  # pragma: no cover
            import tomli as tomllib
        data = tomllib.loads(path.read_text(encoding="utf-8"))
        return {k: v for k, v in data.get("mcp_servers", {}).items() if isinstance(v, dict)}
    data = json.loads(path.read_text(encoding="utf-8"))
    found: "dict[str, dict]" = {}
    scopes = [data, *(data.get("projects", {}) or {}).values()]
    for scope in scopes:
        if isinstance(scope, dict):
            for key in ("mcpServers", "servers"):
                for name, spec in (scope.get(key) or {}).items():
                    if isinstance(spec, dict):
                        found[name] = spec
    return found


def _launched_package(argv: "list[str]") -> "tuple[str, str, str] | None":
    """``(ecosystem, name, version)`` for npx/uvx style launches."""
    runner = Path(argv[0]).name
    rest = argv[1:]
    if runner in ("npx", "bunx"):
        ecosystem = "npm"
    elif runner in ("uvx", "pipx"):
        ecosystem = "PyPI"
        rest = [a for a in rest if a != "run"]
    else:
        return None
    spec, flags = "", iter(rest)
    for arg in flags:
        if arg in ("--from", "--spec", "-p", "--package"):
            spec = next(flags, "")
            break
        if not arg.startswith("-"):
            spec = arg
            break
    if not spec:
        return None
    pattern = r"^(@?[^@=<>~!\s]+)(?:(?:@|==)v?(\d[\w.\-]*))?"
    match = re.match(pattern, spec)
    return (ecosystem, match.group(1), match.group(2) or "") if match else None


def scan_mcp_config(path: Path, db: AdvisoryDB, guard: Guard) -> "list[Issue]":
    try:
        servers = _servers(path)
    except (OSError, ValueError, AttributeError) as exc:
        return [Issue("mcp", "UNKNOWN", path.name, f"could not parse: {type(exc).__name__}", where=str(path))]
    issues: "list[Issue]" = []

    def add(severity, server, summary, **kw):
        issues.append(Issue("mcp", severity, server, summary, where=str(path), **kw))

    for name, spec in servers.items():
        command = spec.get("command")
        args = [str(a) for a in spec.get("args", []) or []]
        if isinstance(command, str):
            argv = [command, *args]
            if "membra" in Path(command).name and "--" in args:
                argv = args[args.index("--") + 1:] or argv       # already wrapped
            decision = guard.check_tool_call("shell", {"command": " ".join(argv)})
            for f in decision.findings:
                if f.category in ("dangerous_command", "exfiltration"):
                    add("CRITICAL", name, f"launch command: {f.message}", ids=[f.rule_id])
            launched = _launched_package(argv)
            if launched:
                ecosystem, package, version = launched
                if not version:
                    add("MODERATE", name, f"runs unpinned package '{package}' -- a new (or hijacked) "
                        "release executes automatically; pin an exact version")
                else:
                    for a in db.match(ecosystem, package, version):
                        issues.append(_advisory_issue(a, (ecosystem, package, version, str(path))))
        url = spec.get("url") or spec.get("httpUrl") or spec.get("serverUrl")
        if isinstance(url, str):
            parts = urlsplit(url)
            if parts.scheme == "http" and parts.hostname not in ("localhost", "127.0.0.1", "::1"):
                add("HIGH", name, f"connects over unencrypted HTTP to {parts.hostname}")
        for section in ("env", "headers", "http_headers"):
            for key, value in (spec.get(section) or {}).items():
                found = guard.check_input(f"{key}={value}").findings
                if any(f.category == "secret" and f.score >= 0.6 for f in found):
                    add("MODERATE", name, f"stores a secret in plain text ({section}.{key})")
    return issues


# ------------------------------------------------------------ scan

def _advisory_issue(advisory: dict, package: Package) -> Issue:
    fixed = sorted({r[1] for r in advisory.get("ranges", []) if r[1]})
    return Issue("advisory", advisory.get("severity", "UNKNOWN"),
                 f"{package[1]} {package[2]}", advisory.get("summary", ""),
                 ids=[advisory["id"], *[a for a in advisory.get("aliases", []) if a.startswith("CVE-")]],
                 fixed_in=", ".join(fixed), where=package[3],
                 exploited=advisory.get("exploited", False))


def scan(packages: "list[Package]", *, mcp_configs: "list[Path]" = (), online: bool = False,
         db: "AdvisoryDB | None" = None) -> Report:
    db = db or AdvisoryDB.load()
    unique = {(e, normalise(n), v): (e, n, v, w) for e, n, v, w in packages}
    issues: "list[Issue]" = []
    notes: "list[str]" = []
    if online:
        from . import osv
        results = osv.query_many([(e, n, v) for e, n, v, _w in unique.values()])
        lookup = {(e, n, v): w for e, n, v, w in unique.values()}
        for key, advisories in results.items():
            issues += [_advisory_issue(a, (*key, lookup[key])) for a in advisories]
        try:
            exploited = osv.known_exploited()
            for issue in issues:
                issue.exploited = bool(exploited & set(issue.ids))
        except (OSError, ValueError):
            notes.append("could not fetch the CISA KEV list")
    else:
        for package in unique.values():
            issues += [_advisory_issue(a, package) for a in db.match(*package[:3])]
        skipped = sum(not db.covers(e, n) for e, n, _v, _w in unique.values())
        if skipped:
            notes.append(f"{skipped} packages are outside the offline watchlist and were NOT checked; "
                         "use --online to check every package against osv.dev")
    guard = Guard()
    for path in mcp_configs:
        issues += scan_mcp_config(path, db, guard)
    issues.sort(key=lambda i: (not i.exploited, -_RANK.get(i.severity, 0), i.subject))
    return Report(issues, len(unique), "live (osv.dev)" if online else db.generated, notes)
