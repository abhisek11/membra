# Getting started

Requires Python 3.10 or newer.

## Install

Until the first PyPI release, install from source:

```bash
git clone https://github.com/abhisek11/membra && cd membra
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install .
```

Or directly from GitHub (once the code is on the default branch):

```bash
pip install "git+https://github.com/abhisek11/membra.git"
```

After publishing to PyPI it will be:

```bash
pip install membra-guard
pip install "membra-guard[openai,anthropic,gemini,langchain,crewai]"   # optional SDKs
pipx install membra-guard          # command line only, in its own environment
```

For agent hooks, install somewhere permanent (a virtualenv you keep, or `pipx`): the hook
records that Python's path.

## Check it works

```bash
membra --version
membra demo --record               # ten scenarios; nothing is executed
membra dashboard --open
membra check --stage tool_call "rm -rf ~"        # BLOCK, exit code 2
membra check "my mail is someone@corp.io"        # REDACT
```

Exit codes of `membra check`: `0` allowed, warned or redacted · `3` needs approval · `2` blocked.

## Choose how to protect your agent

| You have | Use | Effort |
|---|---|---|
| Python code calling a model | [`protect(client)`](sdk.md) | one line |
| Your own tools | [`@guard_tool()`](sdk.md#guard-your-tools) | one line per tool |
| Claude Code, Codex, Gemini, agy, Grok | [`membra install`](guides/agent-clis.md) | one command |
| Another language | [gateway](guides/gateway.md) | change a base URL |
| MCP servers | [`membra mcp`](guides/mcp.md) | edit the config |
| LangChain, CrewAI | [integrations](guides/frameworks.md) | one line |

## Roll out safely

1. `membra policy init`, set `mode = "monitor"`.
2. Work normally for a few days; review `membra dashboard`.
3. Fix false positives ([policy](guides/policy.md)), then set `mode = "enforce"`.

## Remove

```bash
membra uninstall all               # do this BEFORE removing the package
pip uninstall membra-guard
```

Config and logs live in `~/.config/membra/` (override with `MEMBRA_HOME`).
