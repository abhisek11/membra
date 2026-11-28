# Contributing to Membra

Thanks for helping. Bug reports, bypasses, false positives, docs and live-CLI verification
are all valuable.

## Set up

```bash
git clone https://github.com/abhisek11/membra && cd membra
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pytest                     # framework tests skip if the framework is missing
ruff check src tests scripts benchmarks examples
python benchmarks/run.py
python scripts/smoke_test.py
```

All integrations: `pip install -e ".[dev,openai,anthropic,gemini,langchain,langsmith,crewai]"`.
JavaScript: `cd packages/js && MEMBRA_PYTHON=$(which python) npm test`.
OpenClaw bridge: `cd packages/openclaw && MEMBRA_BIN=$(which membra) npm test`.

## Picking work

Browse the [issue list](docs/ISSUES.md) or GitHub issues; `good first issue` ones need no deep
knowledge. Comment on an issue before starting so work is not duplicated.

Maintainers: add backlog items to `.github/issues.json`, run `python scripts/issues.py --write`,
and merge. The *Sync issues* workflow creates the new ones (matched by title).

## Pull requests

- Branch from `main`; keep one topic per PR.
- Add tests. Security rules need an attack case and a benign case.
- Keep the core free of new dependencies.
- Never commit real secrets. Build fake ones at runtime (see `tests/conftest.py`).
- Update docs, and `CHANGELOG.md` for user-visible changes.
- Say what you verified and how, especially for third-party integrations.

## Security bypasses

A bypass of a blocking rule is a vulnerability: follow [SECURITY.md](SECURITY.md), do not
open a public issue. Weak detection of paraphrased prompts is a known limitation and fine to
discuss publicly.

By contributing you agree your work is licensed under the MIT License.
