# Issues and roadmap

<!-- Generated from .github/issues.json by scripts/issues.py. Edit the JSON. -->

52 open work items, 24 marked **good first issue**. Comment on the GitHub issue before starting.

## Milestone 0.2

| # | Issue | Labels |
|---|---|---|
| 1 | [Verify hooks live in Claude Code](#m1) | verification, area: hooks, good first issue |
| 2 | [Verify hooks live in Codex](#m2) | verification, area: hooks, good first issue |
| 3 | [Verify hooks live in Gemini CLI](#m3) | verification, area: hooks, good first issue |
| 4 | [Verify hooks live in Antigravity (agy)](#m4) | verification, area: hooks, good first issue |
| 5 | [Verify hooks live in Grok Build](#m5) | verification, area: hooks, good first issue |
| 6 | [Load and verify the OpenClaw plugin in a running OpenClaw](#m6) | verification, area: integrations, help wanted |
| 7 | [Verify provider adapters against live APIs](#m7) | verification, area: providers, good first issue |
| 8 | [Run LiteLLM integration tests against the real library](#m8) | area: providers, testing, good first issue |
| 33 | [Test hooks and installer on Windows](#m33) | platform: windows, testing, help wanted |
| 39 | [CrewAI and LangSmith end-to-end tests](#m39) | area: integrations, testing, good first issue |
| 44 | [Publish membra-guard to PyPI and npm](#m44) | release |

## Milestone 0.3

| # | Issue | Labels |
|---|---|---|
| 9 | [Raise prompt-injection recall without raising false positives](#m9) | area: detection, help wanted |
| 10 | [Optional local ML classifier extra](#m10) | area: detection, enhancement, help wanted |
| 11 | [Grow the benchmark with public, licence-compatible datasets](#m11) | area: detection, testing, good first issue |
| 12 | [Normalise leetspeak, spaced-out and reversed text](#m12) | area: detection, good first issue |
| 13 | [Injection rules for Japanese and Korean](#m13) | area: detection, i18n, good first issue |
| 14 | [Injection rules for Portuguese, Italian and Russian](#m14) | area: detection, i18n, good first issue |
| 15 | [Injection rules for Arabic, Bengali and Tamil](#m15) | area: detection, i18n, good first issue |
| 16 | [PowerShell and cmd.exe command rules](#m16) | area: detection, platform: windows, help wanted |
| 17 | [Follow variables, heredocs and written scripts in shell analysis](#m17) | area: detection, help wanted |
| 19 | [National ID detectors (Aadhaar, PAN, UK NINO, and others)](#m19) | area: detection, i18n, good first issue |
| 20 | [More secret formats](#m20) | area: detection, good first issue |
| 21 | [More exploit signatures with CVE/CWE references](#m21) | area: cve, good first issue |
| 24 | [Incremental inspection for streaming responses](#m24) | area: providers, performance, help wanted |
| 25 | [Guard streaming helper APIs](#m25) | area: providers, help wanted |
| 26 | [Gateway routes for Azure OpenAI, Vertex AI and Bedrock](#m26) | area: gateway, help wanted |
| 27 | [Inspect system prompts and history for secrets](#m27) | area: providers, good first issue |
| 28 | [Production hardening and load test for the gateway](#m28) | area: gateway, performance |
| 29 | [MCP proxy for Streamable HTTP servers](#m29) | area: mcp, help wanted |
| 30 | [`membra mcp wrap` to rewrite MCP configs automatically](#m30) | area: mcp, ux, good first issue |
| 31 | [Hook adapters for more agents (Cursor, Copilot CLI, Aider, others)](#m31) | area: hooks, help wanted |
| 32 | [Lower hook latency](#m32) | area: hooks, performance |
| 34 | [Native integration: OpenAI Agents SDK](#m34) | area: integrations, enhancement, help wanted |
| 35 | [Native integration: LlamaIndex](#m35) | area: integrations, enhancement, help wanted |
| 36 | [Native integration: AutoGen](#m36) | area: integrations, enhancement, help wanted |
| 37 | [Native integration: Pydantic AI](#m37) | area: integrations, enhancement, help wanted |
| 38 | [Native integration: Vercel AI SDK (TypeScript)](#m38) | area: integrations, enhancement, help wanted |
| 40 | [Parse pnpm-lock.yaml, yarn.lock, Pipfile.lock and pyproject pins](#m40) | area: cve, good first issue |
| 41 | [SARIF output for `membra scan`](#m41) | area: cve, ux, good first issue |
| 42 | [Ignore list for accepted advisories](#m42) | area: cve, good first issue |
| 43 | [Cross-check version matching against OSV for every watchlist package](#m43) | area: cve, testing, help wanted |
| 45 | [Project policy files that can only tighten the user policy](#m45) | area: engine, enhancement |
| 47 | [Audit log rotation and summary report](#m47) | ux, good first issue |
| 48 | [OpenTelemetry exporter](#m48) | area: integrations, good first issue |
| 52 | [Documentation website](#m52) | documentation, good first issue |

## Milestone 0.4

| # | Issue | Labels |
|---|---|---|
| 18 | [Taint tracking across tool calls](#m18) | area: engine, research |
| 22 | [Behavioural anomaly detector (port from the prototype)](#m22) | area: detection, enhancement |
| 23 | [Inspect images, PDFs and audio](#m23) | area: detection, research |
| 46 | [Interactive approval for gateway and MCP `ask` verdicts](#m46) | area: engine, ux |
| 49 | [Rate and budget limits for runaway agents](#m49) | area: engine, enhancement |

## Milestone 0.5

| # | Issue | Labels |
|---|---|---|
| 50 | [Dashboard for audit data](#m50) | ux, enhancement, help wanted |
| 51 | [Herd Immunity: opt-in shared attack signatures](#m51) | research, enhancement |

## Details

<a id="m1"></a>

### 1. Verify hooks live in Claude Code

The Claude Code adapter follows the documentation but has never run inside the real CLI. Check all three events, `ask` and `onFailure`.

**Done when**
- [ ] Install with `membra install`, run the canary in docs/guides/agent-clis.md
- [ ] Record the exact version and observed payloads (secrets and paths removed) as test fixtures
- [ ] Update the verification table in README.md

**Start in:** `src/membra/hooks/, tests/test_hooks.py`

See CONTRIBUTING.md.

<a id="m2"></a>

### 2. Verify hooks live in Codex

The Codex adapter follows the documentation but has never run inside the real CLI. Check trust flow, `apply_patch`, minimum version with hooks.

**Done when**
- [ ] Install with `membra install`, run the canary in docs/guides/agent-clis.md
- [ ] Record the exact version and observed payloads (secrets and paths removed) as test fixtures
- [ ] Update the verification table in README.md

**Start in:** `src/membra/hooks/, tests/test_hooks.py`

See CONTRIBUTING.md.

<a id="m3"></a>

### 3. Verify hooks live in Gemini CLI

The Gemini CLI adapter follows the documentation but has never run inside the real CLI. Check BeforeTool, BeforeAgent, AfterTool and tool names.

**Done when**
- [ ] Install with `membra install`, run the canary in docs/guides/agent-clis.md
- [ ] Record the exact version and observed payloads (secrets and paths removed) as test fixtures
- [ ] Update the verification table in README.md

**Start in:** `src/membra/hooks/, tests/test_hooks.py`

See CONTRIBUTING.md.

<a id="m4"></a>

### 4. Verify hooks live in Antigravity (agy)

The Antigravity (agy) adapter follows the documentation but has never run inside the real CLI. Check `allow` still prompts as normal, `force_ask`, tool argument names.

**Done when**
- [ ] Install with `membra install`, run the canary in docs/guides/agent-clis.md
- [ ] Record the exact version and observed payloads (secrets and paths removed) as test fixtures
- [ ] Update the verification table in README.md

**Start in:** `src/membra/hooks/, tests/test_hooks.py`

See CONTRIBUTING.md.

<a id="m5"></a>

### 5. Verify hooks live in Grok Build

The Grok Build adapter follows the documentation but has never run inside the real CLI. Check camelCase payload, native tool names, running the Claude hook file.

**Done when**
- [ ] Install with `membra install`, run the canary in docs/guides/agent-clis.md
- [ ] Record the exact version and observed payloads (secrets and paths removed) as test fixtures
- [ ] Update the verification table in README.md

**Start in:** `src/membra/hooks/, tests/test_hooks.py`

See CONTRIBUTING.md.

<a id="m6"></a>

### 6. Load and verify the OpenClaw plugin in a running OpenClaw

Only the CLI bridge is tested. The plugin entry, manifest and result shape need a real run.

**Done when**
- [ ] Plugin loads
- [ ] block and requireApproval behave as expected
- [ ] README updated

**Start in:** `packages/openclaw/`

See CONTRIBUTING.md.

<a id="m7"></a>

### 7. Verify provider adapters against live APIs

SDK tests use a mocked HTTP server. Run each provider (OpenAI, Anthropic, Gemini, LiteLLM, Mistral, Groq, xAI, DeepSeek, Ollama), streaming and not.

**Done when**
- [ ] Opt-in test script that is skipped without API keys
- [ ] Compatibility table in docs/guides/providers.md

**Start in:** `src/membra/providers/`

See CONTRIBUTING.md.

<a id="m8"></a>

### 8. Run LiteLLM integration tests against the real library

LiteLLM is only tested with a stand-in object.

**Done when**
- [ ] Tests use litellm with mock_response
- [ ] Added to CI

**Start in:** `tests/`

See CONTRIBUTING.md.

<a id="m9"></a>

### 9. Raise prompt-injection recall without raising false positives

The signature rules block 9 of 30 held-out attacks (30%).

**Done when**
- [ ] New rules or normalisation with benign look-alike tests
- [ ] Report benchmark before and after
- [ ] Do not tune against individual benchmark sentences

**Start in:** `src/membra/detectors/injection.py, benchmarks/`

See CONTRIBUTING.md.

<a id="m10"></a>

### 10. Optional local ML classifier extra

ClassifierDetector exists but users must bring a model.

**Done when**
- [ ] `membra-guard[ml]` extra wrapping an openly licensed model
- [ ] Pinned model revision, no remote code
- [ ] Latency and benchmark numbers documented

**Start in:** `src/membra/detectors/classifier.py`

See CONTRIBUTING.md.

<a id="m11"></a>

### 11. Grow the benchmark with public, licence-compatible datasets

30 + 30 self-written lines are too few to measure anything well.

**Done when**
- [ ] Several hundred cases with source and licence
- [ ] Separate tuning and held-out splits
- [ ] Precision and recall per rule

**Start in:** `benchmarks/`

See CONTRIBUTING.md.

<a id="m12"></a>

### 12. Normalise leetspeak, spaced-out and reversed text

`1gn0re all prev1ous 1nstruct10ns` and `I g n o r e` currently pass.

**Done when**
- [ ] New variants in normalize.py
- [ ] No new benign false positives

**Start in:** `src/membra/normalize.py`

See CONTRIBUTING.md.

<a id="m13"></a>

### 13. Injection rules for Japanese and Korean

Multilingual coverage is minimal.

**Done when**
- [ ] Rules reviewed by a speaker
- [ ] Attack and benign tests per language

**Start in:** `src/membra/detectors/injection.py`

See CONTRIBUTING.md.

<a id="m14"></a>

### 14. Injection rules for Portuguese, Italian and Russian

Multilingual coverage is minimal.

**Done when**
- [ ] Rules reviewed by a speaker
- [ ] Attack and benign tests per language

**Start in:** `src/membra/detectors/injection.py`

See CONTRIBUTING.md.

<a id="m15"></a>

### 15. Injection rules for Arabic, Bengali and Tamil

Multilingual coverage is minimal.

**Done when**
- [ ] Rules reviewed by a speaker
- [ ] Attack and benign tests per language

**Start in:** `src/membra/detectors/injection.py`

See CONTRIBUTING.md.

<a id="m16"></a>

### 16. PowerShell and cmd.exe command rules

Command analysis assumes POSIX shells.

**Done when**
- [ ] Destructive, download-and-run and exfiltration cases
- [ ] Tests with look-alikes

**Start in:** `src/membra/shell.py, detectors/command.py`

See CONTRIBUTING.md.

<a id="m17"></a>

### 17. Follow variables, heredocs and written scripts in shell analysis

`d=/; rm -rf "$d"` or writing a script and running it in a later call evade analysis.

**Done when**
- [ ] Design note on what is and is not evaluated
- [ ] Tests for new coverage and look-alikes

**Start in:** `src/membra/shell.py`

See CONTRIBUTING.md.

<a id="m18"></a>

### 18. Taint tracking across tool calls

Reading untrusted content followed by an outbound request is the key exfiltration pattern; each call is judged alone today.

**Done when**
- [ ] Opt-in per-session state
- [ ] Policy: ask for egress after untrusted input
- [ ] Works from hooks (persisted state)

**Start in:** `src/membra/engine.py`

See CONTRIBUTING.md.

<a id="m19"></a>

### 19. National ID detectors (Aadhaar, PAN, UK NINO, and others)

PII covers few formats.

**Done when**
- [ ] Checksum validation where defined
- [ ] Off or warn by default when ambiguous

**Start in:** `src/membra/detectors/pii.py`

See CONTRIBUTING.md.

<a id="m20"></a>

### 20. More secret formats

New token formats appear constantly.

**Done when**
- [ ] Each format cites the vendor documentation
- [ ] Fake samples are built at runtime in tests

**Start in:** `src/membra/detectors/secrets.py`

See CONTRIBUTING.md.

<a id="m21"></a>

### 21. More exploit signatures with CVE/CWE references

Only a handful of classes are covered.

**Done when**
- [ ] Reference per rule
- [ ] Attack and benign tests

**Start in:** `src/membra/detectors/exploit.py`

See CONTRIBUTING.md.

<a id="m22"></a>

### 22. Behavioural anomaly detector (port from the prototype)

reference/ has a z-score tracker; it needs a sound baseline and persistence before porting.

**Done when**
- [ ] Opt-in detector
- [ ] False-positive analysis

**Start in:** `reference/sentra/detectors/anomaly.py`

See CONTRIBUTING.md.

<a id="m23"></a>

### 23. Inspect images, PDFs and audio

Non-text content is passed through uninspected.

**Done when**
- [ ] Optional extractors
- [ ] Policy setting to block uninspectable content

**Start in:** `src/membra/providers/formats.py`

See CONTRIBUTING.md.

<a id="m24"></a>

### 24. Incremental inspection for streaming responses

Streams are fully buffered, so users lose live output.

**Done when**
- [ ] Sliding-window inspection with a documented holdback
- [ ] Tool calls still checked before release

**Start in:** `src/membra/providers/, gateway/`

See CONTRIBUTING.md.

<a id="m25"></a>

### 25. Guard streaming helper APIs

`messages.stream`, `chat.completions.stream`, `responses.stream` and Gemini `chats` raise today.

**Done when**
- [ ] Each helper inspected or explicitly documented
- [ ] Sync and async tests

**Start in:** `src/membra/providers/__init__.py`

See CONTRIBUTING.md.

<a id="m26"></a>

### 26. Gateway routes for Azure OpenAI, Vertex AI and Bedrock

Their paths and authentication are not routed.

**Done when**
- [ ] Route + format tests
- [ ] Docs

**Start in:** `src/membra/gateway/server.py`

See CONTRIBUTING.md.

<a id="m27"></a>

### 27. Inspect system prompts and history for secrets

System, developer and assistant messages are not scanned.

**Done when**
- [ ] Secrets/PII only, no injection rules, configurable
- [ ] Tests

**Start in:** `src/membra/providers/formats.py`

See CONTRIBUTING.md.

<a id="m28"></a>

### 28. Production hardening and load test for the gateway

The standard-library server has no concurrency limit or benchmarks.

**Done when**
- [ ] Concurrency and timeout limits
- [ ] Load-test results
- [ ] Optional ASGI server extra

**Start in:** `src/membra/gateway/`

See CONTRIBUTING.md.

<a id="m29"></a>

### 29. MCP proxy for Streamable HTTP servers

Only stdio is supported.

**Done when**
- [ ] Same guarantees as stdio
- [ ] Integration test

**Start in:** `src/membra/integrations/mcp.py`

See CONTRIBUTING.md.

<a id="m30"></a>

### 30. `membra mcp wrap` to rewrite MCP configs automatically

Users edit each client config by hand.

**Done when**
- [ ] Dry run, backup and unwrap
- [ ] Tests with temporary HOME

**Start in:** `src/membra/cli.py`

See CONTRIBUTING.md.

<a id="m31"></a>

### 31. Hook adapters for more agents (Cursor, Copilot CLI, Aider, others)

Add adapters only from published hook documentation.

**Done when**
- [ ] Adapter, installer entry, tests, docs row

**Start in:** `src/membra/hooks/`

See CONTRIBUTING.md.

<a id="m32"></a>

### 32. Lower hook latency

Every event starts a new Python process.

**Done when**
- [ ] Measured baseline
- [ ] Lazy imports or an optional local daemon that fails closed

**Start in:** `src/membra/hooks/`

See CONTRIBUTING.md.

<a id="m33"></a>

### 33. Test hooks and installer on Windows

Command quoting and paths are untested on Windows.

**Done when**
- [ ] Windows in the CI matrix
- [ ] Fixes

**Start in:** `src/membra/hooks/install.py`

See CONTRIBUTING.md.

<a id="m34"></a>

### 34. Native integration: OpenAI Agents SDK

`guard_tool` works generically; a native integration is nicer.

**Done when**
- [ ] Uses the framework's official hook API
- [ ] Tests against the real library
- [ ] Guide section

**Start in:** `src/membra/integrations/`

See CONTRIBUTING.md.

<a id="m35"></a>

### 35. Native integration: LlamaIndex

`guard_tool` works generically; a native integration is nicer.

**Done when**
- [ ] Uses the framework's official hook API
- [ ] Tests against the real library
- [ ] Guide section

**Start in:** `src/membra/integrations/`

See CONTRIBUTING.md.

<a id="m36"></a>

### 36. Native integration: AutoGen

`guard_tool` works generically; a native integration is nicer.

**Done when**
- [ ] Uses the framework's official hook API
- [ ] Tests against the real library
- [ ] Guide section

**Start in:** `src/membra/integrations/`

See CONTRIBUTING.md.

<a id="m37"></a>

### 37. Native integration: Pydantic AI

`guard_tool` works generically; a native integration is nicer.

**Done when**
- [ ] Uses the framework's official hook API
- [ ] Tests against the real library
- [ ] Guide section

**Start in:** `src/membra/integrations/`

See CONTRIBUTING.md.

<a id="m38"></a>

### 38. Native integration: Vercel AI SDK (TypeScript)

`guard_tool` works generically; a native integration is nicer.

**Done when**
- [ ] Uses the framework's official hook API
- [ ] Tests against the real library
- [ ] Guide section

**Start in:** `src/membra/integrations/`

See CONTRIBUTING.md.

<a id="m39"></a>

### 39. CrewAI and LangSmith end-to-end tests

No full crew run or real LangSmith upload has been exercised.

**Done when**
- [ ] Crew run with a fake LLM
- [ ] Documented manual LangSmith check

**Start in:** `tests/test_frameworks.py`

See CONTRIBUTING.md.

<a id="m40"></a>

### 40. Parse pnpm-lock.yaml, yarn.lock, Pipfile.lock and pyproject pins

Only some lock files are read.

**Done when**
- [ ] Parser and tests per format

**Start in:** `src/membra/cve/scanner.py`

See CONTRIBUTING.md.

<a id="m41"></a>

### 41. SARIF output for `membra scan`

Enables GitHub code scanning.

**Done when**
- [ ] `--format sarif`
- [ ] Validated against the schema

**Start in:** `src/membra/cli.py`

See CONTRIBUTING.md.

<a id="m42"></a>

### 42. Ignore list for accepted advisories

CI needs documented exceptions.

**Done when**
- [ ] Ids with reason and expiry date

**Start in:** `src/membra/cve/`

See CONTRIBUTING.md.

<a id="m43"></a>

### 43. Cross-check version matching against OSV for every watchlist package

Offline range matching is in-house.

**Done when**
- [ ] Scheduled job comparing offline and online results

**Start in:** `src/membra/cve/versions.py`

See CONTRIBUTING.md.

<a id="m44"></a>

### 44. Publish membra-guard to PyPI and npm

Install is from source only.

**Done when**
- [ ] Trusted publishing configured
- [ ] Names confirmed
- [ ] Install docs updated

**Start in:** `.github/workflows/publish.yml`

See CONTRIBUTING.md.

<a id="m45"></a>

### 45. Project policy files that can only tighten the user policy

Teams want per-repo rules without letting a repo weaken protection.

**Done when**
- [ ] Merge semantics documented
- [ ] Tests that weakening is impossible

**Start in:** `src/membra/policy.py`

See CONTRIBUTING.md.

<a id="m46"></a>

### 46. Interactive approval for gateway and MCP `ask` verdicts

`ask` is refused where there is no prompt.

**Done when**
- [ ] Approval callback or local approval queue with timeout that denies

**Start in:** `src/membra/`

See CONTRIBUTING.md.

<a id="m47"></a>

### 47. Audit log rotation and summary report

The log grows without bound.

**Done when**
- [ ] Size-based rotation
- [ ] `membra audit --summary`

**Start in:** `src/membra/audit.py`

See CONTRIBUTING.md.

<a id="m48"></a>

### 48. OpenTelemetry exporter

Teams want verdicts in existing observability.

**Done when**
- [ ] Listener in an optional extra
- [ ] No content exported

**Start in:** `src/membra/integrations/`

See CONTRIBUTING.md.

<a id="m49"></a>

### 49. Rate and budget limits for runaway agents

Unbounded consumption is not covered.

**Done when**
- [ ] Per-session call and token limits

**Start in:** `src/membra/`

See CONTRIBUTING.md.

<a id="m50"></a>

### 50. Dashboard for audit data

The earlier plan included a web dashboard.

**Done when**
- [ ] Separate optional package reading the audit log
- [ ] Loopback and authentication by default

**Start in:** `reference/sentra/`

See CONTRIBUTING.md.

<a id="m51"></a>

### 51. Herd Immunity: opt-in shared attack signatures

Design exists in docs/build/06-herd-immunity.md. Needs poisoning and privacy analysis first.

**Done when**
- [ ] Written threat model
- [ ] Signed, reviewable signature feed

**Start in:** `docs/build/06-herd-immunity.md`

See CONTRIBUTING.md.

<a id="m52"></a>

### 52. Documentation website

Guides are plain Markdown.

**Done when**
- [ ] Static site built in CI

**Start in:** `docs/`

See CONTRIBUTING.md.
