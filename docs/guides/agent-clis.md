# Coding-agent CLIs

```bash
membra install claude --dry-run    # see the exact change first
membra install claude              # user-wide; --project for this directory only
membra uninstall claude
membra status
```

Existing settings are kept, and the previous file is saved as `*.membra.bak`.

| Agent | Config written | Tool calls | Prompts | Tool results | "Ask" | Caveats |
|---|---|---|---|---|---|---|
| Claude Code | `~/.claude/settings.json` | block | block secrets/injection | warn the model | yes | `onFailure: block` needs a recent version; older ones continue if a hook times out |
| Codex | `~/.codex/hooks.json` | block | block | warn | no, becomes deny | Trust the hooks with `/hooks`. Old releases have no hooks. Not every tool path is intercepted. Hook errors can let a call run |
| Gemini CLI | `~/.gemini/settings.json` | block | block | block | no, becomes deny | Only exit code 2 or a deny reply blocks |
| Antigravity (`agy`) | `~/.gemini/config/hooks.json` | block | not possible | not possible | yes (`force_ask`) | May be skipped by `--dangerously-skip-permissions` |
| Grok Build | `~/.grok/hooks/membra.json` | block | not possible | not possible | no, becomes deny | Fails open on crash or timeout. Also reads Claude hook files |

**Verification status:** the **Claude Code** adapter has been run inside Claude Code 2.1.332
(prompt, tool call, `ask` in non-interactive mode, and tool result). The others follow each
vendor's hook documentation as of November 2026 and are tested with those payload shapes only;
one headless `agy` attempt was inconclusive (the CLI could not spawn the command, and no hook
event was recorded). After installing, confirm it works: ask the agent to run `echo ${jndi:ldap://example.invalid/a}`
(harmless; Membra should refuse it). If it runs, the hook is not active — please open an issue.

Antigravity and Grok cannot see tool results through blocking hooks. Wrap MCP servers with
[`membra mcp`](mcp.md), which filters results for any client.

The hook command records the absolute path of the Python that installed it. If you delete or
move that environment, re-run `membra install`: most agents **continue** when a hook cannot start.

Hooks run your policy from `~/.config/membra/policy.toml` (or `--policy`). Project folders
are never searched, so a cloned repository cannot relax the rules. Verdicts are logged to
`~/.config/membra/audit.jsonl` (`membra audit`).

For OpenClaw use the [plugin](../../packages/openclaw/README.md).
