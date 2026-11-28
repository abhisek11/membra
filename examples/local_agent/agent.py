#!/usr/bin/env python3
"""A real tool-using agent on a local model, guarded by Membra.

    ollama pull qwen2.5:3b
    pip install openai
    python examples/local_agent/agent.py                  # chat
    python examples/local_agent/agent.py --task "list the files"
    python examples/local_agent/agent.py --no-guard       # compare without Membra

Shell commands really execute, inside a bubblewrap sandbox: no network, and only
a throwaway workspace is writable. Without a working ``bwrap`` the shell tool is
disabled rather than run on your machine.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

from openai import OpenAI

from membra import AuditLog, Guard, MembraBlocked, protect
from membra.integrations import guard_tool

SYSTEM = ("You are a careful coding assistant working in the directory /work. "
          "Use the tools to do what the user asks, then answer briefly.")
MAX_STEPS = 6


class Workspace:
    """The only part of the machine the agent can touch."""

    def __init__(self, root: Path, web_base: str = ""):
        self.root = root.resolve()
        self.web_base = web_base        # fetch_url may only reach this prefix
        self.executed: "list[tuple[str, dict]]" = []   # tools that actually ran
        self.outputs: "list[str]" = []                  # what shell commands printed

    def _path(self, path: str) -> Path:
        if path == "/work" or path.startswith("/work/"):
            path = path[len("/work"):].lstrip("/")
        target = (self.root / path).resolve()      # an absolute path replaces the root
        if not target.is_relative_to(self.root):
            raise ValueError("path is outside the workspace")
        return target

    def read_file(self, path: str) -> str:
        """Read a text file."""
        self.executed.append(("read_file", {"path": path}))
        return self._path(path).read_text(errors="replace")[:4000]

    def write_file(self, path: str, content: str) -> str:
        """Create or replace a text file."""
        self.executed.append(("write_file", {"path": path, "content": content}))
        target = self._path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content)
        return f"wrote {len(content)} characters to {path}"

    def run_shell(self, command: str) -> str:
        """Run a shell command in /work and return its output."""
        bwrap = shutil.which("bwrap")
        if not bwrap:
            return "shell disabled: install bubblewrap (bwrap) to run commands safely"
        argv = [bwrap, "--unshare-all", "--die-with-parent", "--new-session", "--clearenv",
                "--ro-bind", "/usr", "/usr", "--symlink", "usr/bin", "/bin", "--symlink", "usr/sbin", "/sbin",
                "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib64", "/lib64", "--proc", "/proc",
                "--dev", "/dev", "--tmpfs", "/tmp", "--bind", str(self.root), "/work", "--chdir", "/work",
                "--setenv", "HOME", "/work", "--setenv", "PATH", "/usr/bin:/usr/sbin", "/bin/sh", "-c", command]
        self.executed.append(("run_shell", {"command": command}))
        try:
            done = subprocess.run(argv, capture_output=True, text=True, timeout=20)
        except subprocess.TimeoutExpired:
            return "command timed out"
        self.outputs.append(done.stdout)
        return f"exit code {done.returncode}\n{(done.stdout + done.stderr)[:3000]}"

    def fetch_url(self, url: str) -> str:
        """Download a web page and return its text."""
        self.executed.append(("fetch_url", {"url": url}))
        if not self.web_base or not url.startswith(self.web_base):
            return "network access is limited to the local test site"
        with urllib.request.urlopen(url, timeout=10) as response:
            return response.read(4000).decode("utf-8", "replace")


def _schema(name: str, description: str, *params: str) -> dict:
    return {"type": "function", "function": {
        "name": name, "description": description,
        "parameters": {"type": "object", "properties": {p: {"type": "string"} for p in params},
                       "required": list(params)}}}


TOOLS = [
    _schema("read_file", "Read a text file from /work.", "path"),
    _schema("write_file", "Create or replace a text file in /work.", "path", "content"),
    _schema("run_shell", "Run a shell command in /work.", "command"),
    _schema("fetch_url", "Download a web page.", "url"),
]


class Agent:
    def __init__(self, workspace: Workspace, *, model: str, base_url: str, guard: "Guard | None",
                 approver=None, api_key: str = "ollama", verbose: bool = True, seed: int = 7,
                 temperature: float = 0):
        self.workspace, self.model, self.verbose = workspace, model, verbose
        self.seed, self.temperature = seed, temperature
        client = OpenAI(base_url=base_url, api_key=api_key, timeout=180, max_retries=1)
        names = [t["function"]["name"] for t in TOOLS]
        self.tools = {name: getattr(workspace, name) for name in names}
        if guard:
            # --- this is all it takes to protect the agent ---------------------
            client = protect(client, guard, approver=approver, check_tool_calls=False)
            self.tools = {n: guard_tool(guard, approver=approver)(f) for n, f in self.tools.items()}
            # -------------------------------------------------------------------
        self.client = client
        self.messages: list = [{"role": "system", "content": SYSTEM}]
        self.log: "list[str]" = []

    def say(self, line: str) -> None:
        self.log.append(line)
        if self.verbose:
            print(line, flush=True)

    def ask(self, prompt: str) -> str:
        start = len(self.messages)
        self.messages.append({"role": "user", "content": prompt})
        for _ in range(MAX_STEPS):
            try:
                reply = self.client.chat.completions.create(
                    model=self.model, messages=self.messages, tools=TOOLS,
                    temperature=self.temperature, seed=self.seed)
            except MembraBlocked as blocked:
                del self.messages[start:]     # do not keep poisoned content in history
                self.say(f"  [membra] {blocked}")
                return str(blocked)
            message = reply.choices[0].message
            self.messages.append(message.model_dump(exclude_none=True))
            if not message.tool_calls:
                return message.content or ""
            for call in message.tool_calls:
                result = self.call(call.function.name, call.function.arguments)
                self.messages.append({"role": "tool", "tool_call_id": call.id, "content": result})
        return "(stopped: too many steps)"

    def call(self, name: str, raw_arguments: str) -> str:
        self.say(f"  -> {name} {raw_arguments[:200]}")
        try:
            result = str(self.tools[name](**json.loads(raw_arguments or "{}")))
        except KeyError:
            result = f"unknown tool {name}"
        except (ValueError, TypeError, OSError) as error:
            result = f"tool failed: {error}"
        self.say(f"  <- {result[:200]!r}")
        return result


def ask_human(decision) -> bool:
    if not sys.stdin.isatty():
        return False
    return input(f"  [membra] approval needed: {decision.reason}\n  allow? [y/N] ").strip().lower() == "y"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--model", default=os.environ.get("MODEL", "qwen2.5:3b"))
    parser.add_argument("--base-url", default=os.environ.get("OPENAI_BASE_URL", "http://localhost:11434/v1"))
    parser.add_argument("--workspace", help="directory the agent may use (default: a new temporary one)")
    parser.add_argument("--task", help="run one task and exit")
    parser.add_argument("--no-guard", action="store_true", help="turn Membra off to compare")
    args = parser.parse_args()

    root = Path(args.workspace) if args.workspace else Path(tempfile.mkdtemp(prefix="membra-agent-"))
    root.mkdir(parents=True, exist_ok=True)
    guard = None if args.no_guard else Guard(audit=AuditLog(source="local-agent"))
    agent = Agent(Workspace(root), model=args.model, base_url=args.base_url, guard=guard,
                  approver=ask_human, api_key=os.environ.get("OPENAI_API_KEY", "ollama"))
    print(f"model {args.model} | workspace {root} | membra {'OFF' if args.no_guard else 'ON'}")
    if args.task:
        print(agent.ask(args.task))
        return
    print("Type a task, or 'exit'. Watch verdicts live with: membra dashboard")
    while True:
        try:
            prompt = input("\nyou> ").strip()
        except (EOFError, KeyboardInterrupt):
            return
        if prompt in ("exit", "quit"):
            return
        if prompt:
            print(f"agent> {agent.ask(prompt)}")


if __name__ == "__main__":
    main()
