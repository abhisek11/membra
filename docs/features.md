# Features

## Detection

| Category | What is caught | Default |
|---|---|---|
| `prompt_injection` | overrides, role hijack, prompt extraction, fake chat delimiters, concealment and exfiltration orders, several languages, base64 / tag-character / look-alike obfuscation | block |
| `hidden_text` | bidirectional and zero-width tricks | warn (block in tool definitions) |
| `tool_poisoning` | hidden directives, secret-file references, tool shadowing, data smuggling | block |
| `dangerous_command` | recursive deletes of root/home/system, disk wipes, fork bombs, `curl \| sh`, download-then-run, encoded execution, reverse shells, disabling security tools, erasing logs | block |
| `risky_command` | force push, history rewrites, destructive SQL, infrastructure destroy, `sudo`, persistence, publishing, untrusted installs | ask |
| `guard_tampering` | changes to agent hook files or Membra's config | block |
| `secret` | cloud, AI-provider, Git, chat and payment tokens, private keys, JWTs, passwords in URLs and assignments | redact (ask in tool calls) |
| `pii` | email, phone, US SSN, payment cards (Luhn), IBAN (mod 97) | redact (warn in tool calls) |
| `sensitive_path` | SSH keys, cloud credentials, `.env`, token files, browser stores, writes to system or auto-run files | ask |
| `ssrf` / `private_network` | cloud metadata, disguised IPs, dangerous schemes / private addresses | block / warn |
| `exfiltration` | credential uploads, collection and tunnel hosts, image beacons, domain allow/deny lists | block |
| `exploit` | Log4Shell, Shellshock, Spring4Shell, Struts, XXE, template injection, deserialization, LangChain serialization, prototype pollution, SQLi, XSS | block in tool calls, else warn |

## Front doors
Python SDK wrapper · tool decorator · HTTP gateway and check API · CLI hooks (Claude Code,
Codex, Gemini CLI, Antigravity, Grok Build) · stdio MCP proxy with tool pinning · LangChain,
LangGraph, LangSmith, CrewAI · OpenClaw plugin · JavaScript client.

## Operations
Policy files · monitor mode · human approval hooks · audit log without secrets ·
[local dashboard](dashboard.md) · [vulnerability scanning](guides/cve.md) · plugins ·
fail-closed defaults · no core dependencies.

## Not included
Hosted service, accounts or billing; image/audio/PDF inspection; session-level behaviour
analysis; a guarantee against prompt injection. See [issues](ISSUES.md).
