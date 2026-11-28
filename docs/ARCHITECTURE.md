# Architecture

```
 SDK wrapper   gateway   CLI hooks   MCP proxy   framework integrations
        \         |          |           |            /
         +------- providers.pipeline / formats ------+
                              |
                        Guard (engine.py)  <--- Policy
                              |
     detectors: injection, unicode, poisoning, secrets, pii,
                command (+ shell.py), paths, network, exploit, your plugins
                              |
                          Decision  ---> listeners: audit log, LangSmith
```

## Flow of one check

1. A front door calls `Guard.check_*` with a stage.
2. Detectors registered for that stage emit `Finding`s (category, rule id, score, span).
3. Scores combine per category (noisy-OR). Above the threshold the policy action applies;
   below it the result is a warning. The most severe action wins.
4. Redaction replaces spans. If a finding that requires redaction cannot be rewritten, the
   decision becomes `block`.
5. Listeners receive the decision, which never contains the matched text.

## Design rules

- The core has no third-party dependencies (only `tomli` on Python 3.10).
- Fail closed: unreadable input, detector crashes and unsupported paths are refused.
- Detectors know nothing about providers; front doors know nothing about patterns.
- Tool-argument naming differences between agents are isolated in `toolargs.py`.
- Regexes must stay fast on hostile input (`test_hostile_input_scans_quickly`).
