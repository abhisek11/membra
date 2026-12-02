"""Rewrite MCP client configs so stdio servers launch through ``membra mcp``.

Only JSON configs are rewritten; TOML files are reported as skipped rather than
risking a lossy round trip. Every write keeps a ``.membra.bak`` copy unless
``--no-backup`` is passed.
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

WRAPPER = "membra"
MARKER = "mcp"


def _scopes(data: dict) -> "list[dict]":
    scopes = [data]
    projects = data.get("projects")
    if isinstance(projects, dict):
        scopes.extend(v for v in projects.values() if isinstance(v, dict))
    return scopes


def _servers(scope: dict):
    for key in ("mcpServers", "servers"):
        servers = scope.get(key)
        if isinstance(servers, dict):
            for name, spec in servers.items():
                if isinstance(spec, dict):
                    yield key, name, spec


def is_wrapped(spec: dict) -> bool:
    command = spec.get("command")
    args = [str(a) for a in (spec.get("args") or [])]
    return (
        isinstance(command, str)
        and Path(command).name == WRAPPER
        and args[:1] == [MARKER]
        and MARKER_SEPARATOR in args[1:]
    )


MARKER_SEPARATOR = "--"


def wrap_spec(spec: dict) -> "dict | None":
    """Return a wrapped copy, or None when no change is needed."""
    command = spec.get("command")
    if not isinstance(command, str) or is_wrapped(spec):
        return None
    args = [str(a) for a in (spec.get("args") or [])]
    updated = dict(spec)
    updated["command"] = WRAPPER
    updated["args"] = [MARKER, MARKER_SEPARATOR, command, *args]
    return updated


def unwrap_spec(spec: dict) -> "dict | None":
    """Return the original command spec, or None when this spec is not a wrapper."""
    if not is_wrapped(spec):
        return None
    args = [str(a) for a in (spec.get("args") or [])]
    index = args.index(MARKER_SEPARATOR, 1)
    original = args[index + 1:]
    if not original:
        return None
    updated = dict(spec)
    updated["command"] = original[0]
    updated["args"] = original[1:]
    return updated


def transform(data: dict, unwrap: bool = False) -> "tuple[bool, list[str]]":
    changed = False
    details: list[str] = []
    for scope in _scopes(data):
        for key, name, spec in _servers(scope):
            updated = unwrap_spec(spec) if unwrap else wrap_spec(spec)
            if updated is None:
                continue
            scope[key][name] = updated
            changed = True
            if unwrap:
                details.append(
                    f"  - {name}: {spec.get('command')} -> {updated['command']} "
                    f"{updated.get('args', [])}"
                )
            else:
                details.append(
                    f"  + {name}: {spec.get('command')} {spec.get('args', [])} -> "
                    f"{updated['command']} {updated['args']}"
                )
    return changed, details


def config_paths(explicit: "list[str] | None", project: str = "") -> "list[Path]":
    from .cve.scanner import mcp_config_paths

    paths = mcp_config_paths(Path(project) if project else None)
    paths.extend(Path(p).expanduser() for p in (explicit or []))
    seen: "dict[Path, None]" = {}
    for path in paths:
        seen.setdefault(path, None)
    return list(seen)


def run(
    explicit: "list[str] | None" = None,
    project: str = "",
    dry_run: bool = False,
    no_backup: bool = False,
    unwrap: bool = False,
) -> int:
    paths = config_paths(explicit, project)
    if not paths:
        print("membra mcp wrap: no MCP config files found", file=sys.stderr)
        return 1

    action = "unwrap" if unwrap else "wrap"
    touched = 0
    for path in paths:
        if not path.is_file():
            print(f"{path}: missing (skipped)")
            continue
        if path.suffix != ".json":
            print(f"{path}: TOML config skipped (use manual edit)")
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            print(f"{path}: cannot read config ({exc})", file=sys.stderr)
            continue
        if not isinstance(data, dict):
            print(f"{path}: expected a JSON object (skipped)")
            continue
        changed, details = transform(data, unwrap=unwrap)
        print(f"{path}:")
        if not changed:
            print("  ~ no servers need changing")
            continue
        for line in details:
            print(line)
        if dry_run:
            print("  (dry run, nothing written)")
            continue
        backup = path.with_suffix(path.suffix + ".membra.bak")
        if not no_backup and not backup.exists():
            shutil.copy2(path, backup)
            print(f"  backup: {backup}")
        path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        touched += 1

    if dry_run:
        print(f"membra mcp {action}: dry run complete")
    else:
        print(f"membra mcp {action}: updated {touched} config file(s)")
    return 0
