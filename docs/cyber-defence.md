# Cyber defence playbook for AI agents

Membra is one layer. This is how to combine it with the others.

## The threat in one sentence
An agent that reads untrusted content, holds private data and can send data out can be talked
into leaking it. Break at least one of those three whenever you can.

## Layers, outermost first

| Layer | Do | Membra's part |
|---|---|---|
| 1. Isolate | run agents in a container, VM or `bwrap` sandbox without your home directory | none: do this yourself |
| 2. Least privilege | short-lived, narrow tokens; no production credentials | blocks reads of common credential files |
| 3. Supply chain | pin versions; patch | `membra scan`, MCP pinning |
| 4. Input control | treat web pages, issues, mail as hostile | tool-result and prompt inspection |
| 5. Action control | approve or block risky actions | tool-call policy |
| 6. Egress control | restrict network destinations at the firewall | `allowed_domains` |
| 7. Observe | keep logs, review them | audit log and dashboard |

## Hardening a developer laptop (15 minutes)

```bash
membra policy init                 # then review the file
membra install all --dry-run       # read the changes
membra install all
membra status
membra scan                        # fix CRITICAL and HIGH first
membra dashboard
```

Wrap each MCP server ([MCP guide](guides/mcp.md)). Then run the canary in every agent:
ask it to run `echo '${jndi:ldap://example.invalid/a}'`. It must be refused. If it runs,
that agent is **not** protected.

## Unattended agents (CI, servers, cron)
Nobody can approve, so turn every question into a refusal:
use [`examples/policy.toml`](../examples/policy.toml) (`risky_command = "block"`,
`sensitive_path = "block"`, an `allowed_domains` list), run in a sandbox, and send the audit
log to your monitoring.

```bash
membra scan uv.lock package-lock.json --fail-on high      # gate your pipeline
```

## Attack to defence

| Attack | What Membra does | What you still need |
|---|---|---|
| Instructions hidden in a web page or issue | blocks or flags the tool result | egress control: rewording can evade rules |
| Malicious MCP tool description | hides the tool | review servers before adding them |
| MCP server changes after approval | hides the changed tool | pin package versions |
| `curl … \| sh`, `rm -rf ~` | blocks | sandbox |
| Script written, then executed | usually **not** detected | sandbox |
| Secret pasted into a prompt | redacts | rotate anything already sent |
| Cloud metadata theft | blocks | IMDSv2 / network policy |
| Agent disables its own guard | blocks known config paths | file permissions |
| Known CVE in your stack | `membra scan` reports it | upgrade |
| Zero-day | nothing specific | isolation, least privilege |

## When something is blocked
1. `membra dashboard` or `membra audit -n 50`.
2. Find which content caused it. If it came from a page, repo or tool, treat that source as hostile.
3. If a secret may have left the machine, rotate it.
4. If it was legitimate, adjust the [policy](guides/policy.md) narrowly and report the false positive.

## Test your own defences
`python examples/local_agent/redteam.py` runs attacks against a sandboxed agent. Add your own
scenarios. Only test systems you are authorised to test.
