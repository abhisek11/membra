# Membra plugin for OpenClaw

Checks every tool call with Membra using OpenClaw's `before_tool_call` hook.
Install the Python package first (so `membra` is on `PATH`, or set `MEMBRA_BIN`), then:

```bash
openclaw plugins install --link ./packages/openclaw --force
openclaw plugins enable membra
openclaw plugins inspect membra --runtime --json
```

The bridge to the CLI is tested; loading inside a running OpenClaw has **not** been
verified yet — please report your results.
