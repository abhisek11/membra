# Policy

```bash
membra policy init      # writes a commented ~/.config/membra/policy.toml
membra policy show
```

Resolution: `--policy FILE` > `$MEMBRA_POLICY` > user config directory > built-in defaults.
Unknown keys are errors, so typos do not silently disable protection.

| Key | Meaning |
|---|---|
| `mode` | `enforce`, or `monitor` to record without blocking (good for a first week) |
| `actions` | category to `allow`/`warn`/`redact`/`ask`/`block`; `"category@stage"` for one stage |
| `thresholds` | score a category needs before its action applies (default 0.6); lower scores warn |
| `tools.deny/ask/allow/default` | glob patterns on tool names |
| `allowed_domains` | if set, other domains in tool calls are blocked |
| `denied_domains` | always blocked |
| `allowed_paths` | globs exempt from sensitive-path rules |
| `disabled_rules` | rule-id globs, e.g. `pii.email` |
| `on_error` | `block` (default) or `allow` when a detector crashes |
| `max_chars` | larger content needs approval instead of being scanned partially |

Categories: `prompt_injection`, `hidden_text`, `tool_poisoning`, `secret`, `pii`,
`dangerous_command`, `risky_command`, `exploit`, `ssrf`, `private_network`, `sensitive_path`,
`guard_tampering`, `exfiltration`, `scan_limit`, `detector_error`.

Fixing a false positive: run `membra check "..."` to find the rule id, then disable that rule
or lower the action for one stage — and please report it.
