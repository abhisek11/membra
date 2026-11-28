# Security policy

## Reporting

Use GitHub **private vulnerability reporting**: repository → Security → "Report a vulnerability".
Please do not open a public issue for:

- a way to get a command, path or URL that should be blocked past Membra;
- a way to make a front door skip inspection or fail open;
- secrets appearing in logs;
- vulnerabilities in the gateway, hooks, installer or MCP proxy.

Include the version, a minimal reproduction and the impact. We aim to acknowledge within
7 days; this is a volunteer project, so timelines are best effort.

## Supported versions

Only the latest release while the project is pre-1.0.

## Known limitations (not vulnerabilities)

See [the threat model](docs/THREAT_MODEL.md). Paraphrased prompt injection evading the
signature rules is expected; improvements are welcome as normal issues and PRs.
