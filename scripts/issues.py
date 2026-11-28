#!/usr/bin/env python3
"""The project backlog lives in .github/issues.json.

    python scripts/issues.py --write     # regenerate docs/ISSUES.md
    python scripts/issues.py --check     # CI: validate and confirm it is current
    python scripts/issues.py --create    # preview GitHub issues (no changes)
    python scripts/issues.py --create --yes     # create them with the `gh` CLI
"""
import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE, TARGET = ROOT / ".github" / "issues.json", ROOT / "docs" / "ISSUES.md"
COLOURS = {"good first issue": "7057ff", "help wanted": "008672", "verification": "d93f0b",
           "research": "5319e7", "testing": "bfd4f2"}


def load() -> list:
    issues = json.loads(SOURCE.read_text("utf-8"))
    titles = [i["title"] for i in issues]
    if len(titles) != len(set(titles)):
        raise SystemExit("duplicate issue titles")
    for issue in issues:
        missing = {"title", "labels", "milestone", "why", "done"} - issue.keys()
        if missing or not issue["done"]:
            raise SystemExit(f"{issue.get('title')}: incomplete ({missing})")
    return issues


def body(issue: dict) -> str:
    text = f"{issue['why']}\n\n**Done when**\n" + "".join(f"- [ ] {d}\n" for d in issue["done"])
    if issue.get("files"):
        text += f"\n**Start in:** `{issue['files']}`\n"
    return text + "\nSee CONTRIBUTING.md.\n"


def render(issues: list) -> str:
    first = sum("good first issue" in i["labels"] for i in issues)
    lines = ["# Issues and roadmap", "",
             "<!-- Generated from .github/issues.json by scripts/issues.py. Edit the JSON. -->", "",
             f"{len(issues)} open work items, {first} marked **good first issue**. "
             "Comment on the GitHub issue before starting.", ""]
    for milestone in sorted({i["milestone"] for i in issues}):
        group = [(n, i) for n, i in enumerate(issues, 1) if i["milestone"] == milestone]
        lines += [f"## Milestone {milestone}", "", "| # | Issue | Labels |", "|---|---|---|"]
        lines += [f"| {n} | [{i['title']}](#m{n}) | {', '.join(i['labels'])} |" for n, i in group]
        lines.append("")
    lines += ["## Details", ""]
    for n, issue in enumerate(issues, 1):
        lines += [f'<a id="m{n}"></a>', "", f"### {n}. {issue['title']}", "", body(issue)]
    return "\n".join(lines)


def gh(*args: str, attempts: int = 4) -> str:
    """Run `gh`, waiting and retrying when GitHub says we are going too fast."""
    for attempt in range(1, attempts + 1):
        done = subprocess.run(["gh", *args], capture_output=True, text=True, cwd=ROOT)
        if done.returncode == 0:
            return done.stdout
        limited = any(t in done.stderr.lower() for t in ("rate limit", "too quickly", "abuse"))
        if not limited or attempt == attempts:
            print(f"::error title=gh {args[0]} {args[1]}::{done.stderr.strip()[:300]}")
            raise SystemExit(done.stderr.strip() or f"gh failed: {args[:2]}")
        time.sleep(60 * attempt)
    raise AssertionError("unreachable")  # pragma: no cover


def create(issues: list, confirmed: bool) -> None:
    if not confirmed:
        for issue in issues:
            print(f"[{issue['milestone']}] {issue['title']}  ({', '.join(issue['labels'])})")
        print(f"\nPreview only: {len(issues)} issues. Add --yes to create them.")
        return
    existing = {i["title"] for i in json.loads(
        gh("issue", "list", "--state", "all", "--limit", "1000", "--json", "title"))}
    for label in sorted({label for i in issues for label in i["labels"]}):
        gh("label", "create", label, "--force", "--color", COLOURS.get(label, "ededed"))
    milestones = {m["title"] for m in json.loads(
        gh("api", "repos/{owner}/{repo}/milestones?state=all&per_page=100"))}
    for name in sorted({i["milestone"] for i in issues} - milestones):
        gh("api", "repos/{owner}/{repo}/milestones", "-f", f"title={name}")
    for issue in issues:
        if issue["title"] in existing:
            print(f"exists:  {issue['title']}")
            continue
        args = ["issue", "create", "--title", issue["title"], "--body", body(issue),
                "--milestone", issue["milestone"]]
        for label in issue["labels"]:
            args += ["--label", label]
        print(gh(*args).strip(), flush=True)
        time.sleep(3)               # stay under GitHub's content-creation limit


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    for flag in ("--write", "--check", "--create"):
        mode.add_argument(flag, action="store_true")
    parser.add_argument("--yes", action="store_true")
    args = parser.parse_args()
    issues = load()
    if args.write:
        TARGET.write_text(render(issues), "utf-8")
    elif args.check:
        if not TARGET.is_file() or TARGET.read_text("utf-8") != render(issues):
            print("docs/ISSUES.md is stale: run python scripts/issues.py --write", file=sys.stderr)
            return 1
    else:
        create(issues, args.yes)
    return 0


if __name__ == "__main__":
    sys.exit(main())
