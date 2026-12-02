"""The ``membra`` command."""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from . import __version__
from .audit import AuditLog
from .engine import Guard
from .models import Action, Stage
from .policy import TEMPLATE, Policy, config_dir

_EXIT = {Action.ALLOW: 0, Action.WARN: 0, Action.REDACT: 0, Action.ASK: 3, Action.BLOCK: 2}


def _policy(args) -> Policy:
    return Policy.load(args.policy) if getattr(args, "policy", "") else Policy.discover()


def cmd_check(args) -> int:
    guard = Guard(_policy(args))
    text = args.text if args.text is not None else sys.stdin.read()
    stage = Stage(args.stage)
    if stage is Stage.TOOL_CALL:
        try:
            payload = json.loads(text)
        except ValueError:
            payload = {"command": text}
        decision = guard.check_tool_call(args.tool, payload)
    elif stage is Stage.TOOL_RESULT:
        decision = guard.check_tool_result(args.tool, text)
    elif stage is Stage.TOOL_DEFINITION:
        decision = guard.check_tool_definition(args.tool, text)
    else:
        decision = (guard.check_input if stage is Stage.INPUT else guard.check_output)(text)
    if args.json:
        body = decision.to_dict()
        if decision.redacted:
            body["args" if stage is Stage.TOOL_CALL else "text"] = (
                decision.args if stage is Stage.TOOL_CALL else decision.text)
        print(json.dumps(body, indent=2))
    else:
        print(f"{decision.action.label.upper()}: {decision.reason}")
        if decision.redacted and stage is not Stage.TOOL_CALL:
            print(decision.text)
    return _EXIT[decision.action]


def cmd_hook(args) -> int:
    from .hooks import runner
    return runner.main(args.agent, args.policy)


def cmd_install(args) -> int:
    from .hooks import install
    from .hooks.adapters import canonical
    remove = args.command == "uninstall"
    agents = list(install.INSTALLABLE) if args.agent == "all" else [args.agent]
    status = 0
    for agent in agents:
        try:
            change = install.plan(agent, project=args.project, policy=args.policy, remove=remove)
            if args.dry_run:
                print(f"# would write {change.path}\n{change.rendered}")
                continue
            if remove and change.before is None:
                continue
            backup = install.apply(change)
        except (install.InstallError, OSError, ValueError) as exc:
            print(f"{agent}: {exc}", file=sys.stderr)
            status = 1
            continue
        verb = "removed from" if remove else "installed in"
        print(f"{canonical(agent)}: Membra hooks {verb} {change.path}")
        if backup:
            print(f"  previous file saved as {backup}")
        if not remove:
            print(f"  next: {install.NOTES[canonical(agent)]}")
    return status


def cmd_status(args) -> int:
    from .hooks import install
    policy = _policy(args)
    print(f"membra {__version__}\npolicy mode: {policy.mode}\nconfig dir:  {config_dir()}")
    for agent in install.INSTALLABLE:
        where = [label for label, project in (("user", False), ("project", True))
                 if install.installed(agent, project)]
        print(f"  {agent:12} {'hooks: ' + ', '.join(where) if where else 'not installed'}")
    return 0


def cmd_gateway(args) -> int:
    from .gateway import GatewayConfig, create_server
    config = GatewayConfig(token=os.environ.get("MEMBRA_GATEWAY_TOKEN", ""))
    for name in config.upstreams:
        value = getattr(args, f"{name}_upstream") or os.environ.get(f"MEMBRA_{name.upper()}_UPSTREAM")
        if value:
            config.upstreams[name] = value
    guard = Guard(_policy(args), audit=AuditLog(source="gateway"))
    try:
        server = create_server(guard, args.host, args.port, config)
    except (ValueError, OSError) as exc:
        print(f"membra gateway: {exc}", file=sys.stderr)
        return 1
    host, port = server.server_address[:2]
    print(f"Membra gateway on http://{host}:{port}", file=sys.stderr)
    for name, url in config.upstreams.items():
        print(f"  {name:10} -> {url}", file=sys.stderr)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


def cmd_mcp(args) -> int:
    if args.server[:1] in (["wrap"], ["unwrap"]):
        from .mcp_wrap import run as run_mcp_wrap

        action = args.server[0]
        wrap_parser = argparse.ArgumentParser(prog=f"membra mcp {action}")
        wrap_parser.add_argument("--dry-run", action="store_true", help="print changes without writing")
        wrap_parser.add_argument("--no-backup", action="store_true", help="do not create a .membra.bak copy")
        wrap_parser.add_argument("--config", action="append", default=[], help="extra config file to rewrite")
        wrap_parser.add_argument("--project", default="", help="project directory for config discovery")
        options = wrap_parser.parse_args(args.server[1:])
        return run_mcp_wrap(
            explicit=options.config,
            project=options.project,
            dry_run=options.dry_run,
            no_backup=options.no_backup,
            unwrap=action == "unwrap",
        )

    from .integrations.mcp import ToolPins, run_proxy, server_id
    command = args.server[1:] if args.server[:1] == ["--"] else args.server
    if not command:
        print("usage: membra mcp [--repin] -- <server command> [args...]", file=sys.stderr)
        return 1
    pins = ToolPins(server_id(command))
    if args.repin and pins.path.is_file():
        data = json.loads(pins.path.read_text(encoding="utf-8"))
        data.pop(pins.server_id, None)
        pins.path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    guard = Guard(_policy(args), audit=AuditLog(source="mcp", log_clean=False))
    try:
        return run_proxy(command, guard, pins=pins)
    except OSError as exc:
        print(f"membra mcp: cannot start server: {exc}", file=sys.stderr)
        return 1


def cmd_scan(args) -> int:
    from .cve import scanner
    packages: list = []
    configs: "list[Path]" = []
    try:
        for name in args.files:
            packages += scanner.file_packages(Path(name))
        if args.site_packages:
            packages += scanner.python_packages(args.site_packages)
        # With no explicit target, scan this machine.
        if not args.files and not args.site_packages:
            packages += scanner.python_packages() + scanner.agent_cli_packages() \
                + scanner.global_npm_packages()
            configs = scanner.mcp_config_paths()
        configs += [Path(p) for p in args.mcp_config]
        report = scanner.scan(packages, mcp_configs=configs, online=args.online)
    except (OSError, ValueError) as exc:
        print(f"membra scan: {exc}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps({"database": report.database_date, "packages": report.packages_checked,
                          "notes": report.notes, "issues": [i.to_dict() for i in report.issues]}, indent=2))
    else:
        for issue in report.issues:
            flag = " [KNOWN EXPLOITED]" if issue.exploited else ""
            print(f"{issue.severity:9} {issue.subject}{flag}")
            ids = " ".join(issue.ids)
            print(f"          {issue.summary}" + (f"  ({ids})" if ids else ""))
            if issue.fixed_in:
                print(f"          fixed in: {issue.fixed_in}")
            if issue.kind == "mcp":
                print(f"          in: {issue.where}")
        print(f"\n{len(report.issues)} issue(s); {report.packages_checked} packages and "
              f"{len(configs)} MCP config(s) checked; advisory data: {report.database_date}")
        for note in report.notes:
            print(f"note: {note}")
    threshold = {"critical": 4, "high": 3, "moderate": 2, "low": 1, "any": 0}[args.fail_on]
    return 2 if report.worst() >= threshold else 0


def cmd_cve(args) -> int:
    from .cve import db as cvedb
    if args.cve_command == "update":
        from .cve import osv
        try:
            snapshot = osv.build_snapshot(cvedb.WATCHLIST)
        except (OSError, ValueError) as exc:
            print(f"membra cve update failed: {exc}", file=sys.stderr)
            return 1
        path = cvedb.user_snapshot_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        osv.write_snapshot(snapshot, path)
        print(f"{len(snapshot['advisories'])} advisories saved to {path}")
        return 0
    found = cvedb.AdvisoryDB.load().search(args.term)
    for a in found:
        fixed = ", ".join(sorted({r[1] for r in a["ranges"] if r[1]})) or "no fixed version listed"
        print(f"{a['id']} {a['severity']} {a['pkg']} -- {a['summary']} (fixed: {fixed})")
    if not found:
        print("nothing in the offline snapshot; try `membra scan --online` or https://osv.dev")
    return 0


def cmd_policy(args) -> int:
    if args.policy_command == "show":
        print(json.dumps(_policy(args).to_dict(), indent=2))
        return 0
    path = Path(args.path) if args.path else config_dir() / "policy.toml"
    if path.exists() and not args.force:
        print(f"{path} exists; use --force to replace it", file=sys.stderr)
        return 1
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(TEMPLATE, encoding="utf-8")
    print(f"wrote {path}")
    return 0


def cmd_audit(args) -> int:
    log = AuditLog(args.file or None)
    for record in log.tail(args.n):
        print(json.dumps(record))
    return 0


def cmd_demo(args) -> int:
    from .demo import run
    if not args.record:
        return run()
    log = AuditLog(args.file or None, source="demo")
    status = run(Guard(audit=log))
    print(f"\nrecorded to {log.path}; view it with: membra dashboard")
    return status


def cmd_dashboard(args) -> int:
    from .dashboard import create_dashboard
    try:
        server, url = create_dashboard(AuditLog(args.file or None), Guard(_policy(args)),
                                       host=args.host, port=args.port)
    except (ValueError, OSError) as exc:
        print(f"membra dashboard: {exc}", file=sys.stderr)
        return 1
    print(f"Membra dashboard: {url}\nKeep this URL private. Press Ctrl+C to stop.", flush=True)
    if args.open:
        import webbrowser
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="membra", description="Guardrails for LLM apps and AI agents.")
    parser.add_argument("--version", action="version", version=f"membra {__version__}")
    sub = parser.add_subparsers(dest="command")

    def add(name, handler, help_text, policy=True):
        p = sub.add_parser(name, help=help_text, description=help_text)
        p.set_defaults(handler=handler)
        if policy:
            p.add_argument("--policy", default="", help="policy file (.toml or .json)")
        return p

    p = add("check", cmd_check, "inspect one piece of text or one tool call")
    p.add_argument("text", nargs="?", help="content (default: read stdin)")
    p.add_argument("--stage", choices=[s.value for s in Stage], default="input")
    p.add_argument("--tool", default="shell", help="tool name for tool stages")
    p.add_argument("--json", action="store_true")

    p = add("hook", cmd_hook, "answer an agent CLI hook (reads JSON on stdin)")
    p.add_argument("agent")

    for name, help_text in (("install", "add Membra hooks to an agent CLI"),
                            ("uninstall", "remove Membra hooks")):
        p = add(name, cmd_install, help_text)
        p.add_argument("agent", help="claude, codex, gemini, antigravity (agy), grok or all")
        p.add_argument("--project", action="store_true", help="this directory instead of your user config")
        p.add_argument("--dry-run", action="store_true", help="print the change without writing")

    add("status", cmd_status, "show which agents are guarded")

    p = add("gateway", cmd_gateway, "run the inline LLM proxy")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8100)
    for name in ("openai", "anthropic", "gemini"):
        p.add_argument(f"--{name}-upstream", default="")

    p = add("mcp", cmd_mcp, "wrap a stdio MCP server with guardrails, or rewrite client configs")
    p.add_argument("--repin", action="store_true", help="accept the server's current tool definitions")
    p.add_argument(
        "server",
        nargs=argparse.REMAINDER,
        help="-- command [args...], or 'wrap'/'unwrap' followed by config options",
    )

    p = add("scan", cmd_scan, "find known-vulnerable software and risky MCP configs", policy=False)
    p.add_argument("files", nargs="*", help="requirements*.txt or lock files (default: this machine)")
    p.add_argument("--site-packages", default="", help="scan another environment's site-packages")
    p.add_argument("--mcp-config", action="append", default=[], help="extra MCP config file")
    p.add_argument("--online", action="store_true", help="query osv.dev (sends package names and versions)")
    p.add_argument("--fail-on", choices=["critical", "high", "moderate", "low", "any"], default="high")
    p.add_argument("--json", action="store_true")

    p = add("cve", cmd_cve, "search or refresh the advisory database", policy=False)
    cve = p.add_subparsers(dest="cve_command", required=True)
    cve.add_parser("update", help="download fresh advisories from osv.dev and CISA")
    cve.add_parser("search", help="look up a package or CVE id").add_argument("term")

    p = add("policy", cmd_policy, "create or show the policy")
    pol = p.add_subparsers(dest="policy_command", required=True)
    init = pol.add_parser("init", help="write a commented policy file")
    init.add_argument("path", nargs="?")
    init.add_argument("--force", action="store_true")
    pol.add_parser("show", help="print the effective policy")

    p = add("audit", cmd_audit, "show recent audit records", policy=False)
    p.add_argument("-n", type=int, default=20)
    p.add_argument("--file", default="")

    p = add("demo", cmd_demo, "run an offline demonstration", policy=False)
    p.add_argument("--record", action="store_true", help="write the verdicts to the audit log")
    p.add_argument("--file", default="", help="audit log to write")

    p = add("dashboard", cmd_dashboard, "local web view of the audit log")
    p.add_argument("--host", default="127.0.0.1", help="loopback address only")
    p.add_argument("--port", type=int, default=8200)
    p.add_argument("--file", default="", help="audit log to read")
    p.add_argument("--open", action="store_true", help="open it in your browser")
    return parser


def main(argv: "list[str] | None" = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not args.command:
        parser.print_help()
        return 1
    try:
        return args.handler(args)
    except (OSError, ValueError) as exc:
        print(f"membra: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
