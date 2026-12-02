# Changelog

## 0.2.0 (unreleased)

First version of the `membra` package, rebuilt from the archived prototype.

- `Guard` engine with TOML/JSON policy, redaction, approvals, monitor mode, audit log.
- Detectors: injection, hidden Unicode, tool poisoning, secrets, PII, shell commands,
  sensitive paths, SSRF/exfiltration, exploit payloads; plugin and classifier interfaces.
- `protect()` for OpenAI, Anthropic, Google GenAI and LiteLLM; HTTP gateway.
- LangChain, LangGraph, LangSmith, CrewAI and generic tool integrations; stdio MCP proxy.
- Hooks for Claude Code, Codex, Gemini CLI, Antigravity and Grok Build; OpenClaw plugin.
- `membra mcp wrap` / `unwrap` to rewrite JSON MCP client configs with dry-run and backups.
- `membra scan` with an OSV/CISA KEV snapshot.
- JavaScript gateway client.
- `membra dashboard`: local web view of the audit log.
- `protect(..., check_tool_calls=False)` for agents that guard their own tools.
- A sandboxed local-model agent with a red-team harness, and `scripts/smoke_test.py`.
