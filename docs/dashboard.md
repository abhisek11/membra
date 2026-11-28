# Dashboard

![Dashboard](assets/dashboard.png)

```bash
membra dashboard                     # prints a private URL
membra dashboard --open              # and opens your browser
membra dashboard --file audit.jsonl --port 9000
membra demo --record                 # sample data
```

Open **the exact URL printed**; it carries a one-time token after `#`.

| Panel | Shows |
|---|---|
| Tiles | checks, stopped or cleaned, blocked, needing approval, redacted |
| Activity | verdicts over time; hover a bar for counts |
| Top rules | what fires most — start tuning here |
| Sources | which front door: `hook:claude`, `gateway`, `mcp`, your app |
| Try a check | test a command or prompt against your policy; nothing is executed or logged |
| Flagged events | newest first, filterable |

## Where data comes from
The audit log (`~/.config/membra/audit.jsonl`, or `MEMBRA_AUDIT`). Hooks, the gateway and the
MCP proxy write it automatically. In code, add `Guard(audit=AuditLog())`.

- Hooks and the MCP proxy record **only flagged** checks, so their "allowed" counts are not totals.
- The newest 5,000 records are shown.
- In monitor mode the verdict shown is what enforce mode would have done.
- Raw prompts and secrets are never stored. Reasons can include tool names and host names.

## Security and remote access
Loopback only, token required, foreign `Host` and cross-origin requests refused, strict content
security policy. To view a server's dashboard, tunnel it:

```bash
ssh -L 8200:127.0.0.1:8200 you@server       # then open the printed URL locally
```

It is read-only: policy changes are made in the policy file.
