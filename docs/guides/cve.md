# Vulnerability scanning

```bash
membra scan                          # this environment, agent CLIs, global npm, MCP configs
membra scan uv.lock package-lock.json
membra scan --site-packages /path/to/venv/lib/python3.12/site-packages
membra scan --online                 # every package against osv.dev
membra cve search CVE-2025-6514
membra cve update                    # refresh the offline snapshot
```

Exit code 2 when an issue at or above `--fail-on` (default `high`) is found, for CI.

- **Offline** mode covers only the watchlist in `membra/cve/db.py` and tells you how many
  packages it skipped. Its accuracy is as of the snapshot date it prints.
- **Online** mode sends package names and versions to osv.dev and downloads the CISA KEV list.
- Advisories with no severity show as `UNKNOWN` and do not trip `--fail-on high`;
  use `--fail-on any` for strict CI.
- Version matching is implemented in-house; `fixed in` lists fixes across release branches.
- A clean report means no *published, matching* advisory, not "secure".

Payload ("virtual patching") rules live in `membra/detectors/exploit.py`. To add one, include
the CVE or CWE reference and a test.
