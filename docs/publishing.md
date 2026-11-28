# Publishing to PyPI

Publishing is public and a version number can never be reused. Do a TestPyPI run first.

## Before the first release
1. Merge your work into `main` and make sure CI is green. The PyPI page links to files on `main`.
2. Check the name is still free: <https://pypi.org/project/membra-guard/> should show "not found".
   To use another name, change `name` in `pyproject.toml`.
3. Create accounts on <https://pypi.org> and <https://test.pypi.org> (separate) and enable 2FA.

## Release checklist
```bash
# 1. set the version in src/membra/__init__.py and update CHANGELOG.md
pip install -e ".[dev]"
pytest && ruff check src tests scripts benchmarks examples
python scripts/smoke_test.py

# 2. build and validate
rm -rf dist
python -m build
twine check dist/*

# 3. test the built package in a clean environment
python -m venv /tmp/rel && /tmp/rel/bin/pip install dist/*.whl
/tmp/rel/bin/python scripts/smoke_test.py
```

## Option A: upload by hand

Create an API token on each site (Account settings → API tokens). `twine` asks for it; the
username is `__token__`. Never commit a token or paste it into chat.

```bash
twine upload --repository testpypi dist/*
pip install --index-url https://test.pypi.org/simple/ --no-deps membra-guard   # in a clean venv
twine upload dist/*                                                           # real PyPI
```

(`--no-deps` avoids pulling dependencies from TestPyPI, where anyone can upload any name.)

After the first upload, replace the account-wide token with one scoped to this project.

## Option B: trusted publishing (recommended, no tokens)

The workflow `.github/workflows/publish.yml` publishes when you create a GitHub release.

1. On PyPI: **Your account → Publishing → Add a pending publisher**
   - PyPI project name: `membra-guard`
   - Owner: `abhisek11`
   - Repository name: `membra`
   - Workflow name: `publish.yml`
   - Environment name: `pypi`
2. On GitHub: **Settings → Environments → New environment** `pypi`
   (add yourself as a required reviewer to approve each release).
3. **Releases → Draft a new release**, tag `v0.2.0`, publish.
4. Check <https://pypi.org/project/membra-guard/>.

A pending publisher does not reserve the name; it is claimed at the first successful upload.

## After the release
```bash
pip install membra-guard
```
Update the install instructions in `README.md` and `docs/getting-started.md`.

A bad release can be **yanked** (hidden from new installs) on PyPI, but the version cannot be
re-uploaded. Fix and release the next version.

## JavaScript packages (npm)
```bash
cd packages/js && npm test            # needs MEMBRA_PYTHON
npm login
npm publish --dry-run
npm publish --access public
```
Repeat in `packages/openclaw` only after verifying it in a running OpenClaw.
