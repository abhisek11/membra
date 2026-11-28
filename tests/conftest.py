import pytest

from membra import Guard

# Assembled at runtime so repository secret scanners do not flag the tests.
FAKE_OPENAI_KEY = "sk-" + "proj-" + "Ab3dEf6hIj9kLm2n" * 3
FAKE_GITHUB_TOKEN = "ghp_" + "a1B2c3D4e5F6" * 3
FAKE_AWS_KEY = "AKIA" + "ABCDEFGHIJKLMNOP"


@pytest.fixture(autouse=True)
def isolated_home(tmp_path, monkeypatch):
    """No test may read or write the developer's real configuration."""
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.setenv("MEMBRA_HOME", str(home / ".config" / "membra"))
    for name in ("MEMBRA_POLICY", "MEMBRA_AUDIT", "CODEX_HOME", "XDG_CONFIG_HOME"):
        monkeypatch.delenv(name, raising=False)
    return home


@pytest.fixture
def guard():
    return Guard()
