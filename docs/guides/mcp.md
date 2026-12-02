# MCP servers

Put Membra between your client and any **stdio** MCP server:

```json
{
  "mcpServers": {
    "files": {
      "command": "membra",
      "args": ["mcp", "--", "npx", "-y", "@modelcontextprotocol/server-filesystem@<version>", "/work"]
    }
  }
}
```

What it does:

1. Hides tools whose description or schema carries injected instructions.
2. Pins each tool definition on first use and hides it if it later changes (rug pull).
   After reviewing a legitimate update: `membra mcp --repin -- <same command>`.
3. Checks every `tools/call` before it reaches the server. `ask` verdicts are refused,
   because a proxy cannot prompt you.
4. Scans results, resources, prompts and sampling requests before the model sees them.

First use is trusted: pinning cannot tell whether the first definition was honest.
Streamable HTTP / SSE servers are not supported yet. `membra scan` reviews your MCP configs.

## Rewrite client configs

Instead of editing each client by hand, let Membra wrap the stdio servers it finds:

```bash
# Preview the exact changes
membra mcp wrap --dry-run

# Rewrite discovered JSON configs (keeps a .membra.bak next to each file)
membra mcp wrap

# Restore the original command/args
membra mcp unwrap

# Work with an explicit file or a different project directory
membra mcp wrap --config ./mcp.json --project ./my-app
```

The command is idempotent: already-wrapped servers are skipped. TOML configs (for example
Codex) are reported as skipped rather than rewritten with a lossy conversion — edit those
manually using the JSON example above. Pass `--no-backup` only when you already have the
config under version control.
