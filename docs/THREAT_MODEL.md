# Threat model

## Assets
Credentials and personal data; the developer's machine and repositories; infrastructure the
agent can reach; the integrity of the agent's instructions.

## Adversaries
1. A user sending hostile prompts to your app.
2. Content the agent reads: web pages, issues, documents, emails (indirect injection).
3. A malicious or compromised tool/MCP server or package.
4. A hostile repository the agent is asked to work in.
5. A model that is simply wrong and proposes a destructive action.

## Coverage (OWASP Top 10 for LLM Applications themes)

| Risk | Coverage |
|---|---|
| Prompt injection | Partial: signatures, de-obfuscation, optional classifier |
| Sensitive information disclosure | Partial: known secret formats and PII |
| Supply chain | Partial: advisory scan, MCP config checks, tool pinning |
| Improper output handling | Partial: exploit payloads, image beacons |
| Excessive agency | Main strength: tool-call policy and approvals |
| System prompt leakage | Partial: extraction signatures |
| Data/model poisoning, embedding weaknesses, misinformation | Not covered |
| Unbounded consumption | Not covered (see issues) |

## Explicitly out of scope
Kernel/OS compromise; an attacker with write access to the user's configuration; sandbox
escapes in the agent itself; non-text modalities; anything a hook is never told about.

## Residual risk
Pattern detection is bypassable. Treat Membra as one layer with least-privilege credentials,
sandboxing, network egress controls and human review.
