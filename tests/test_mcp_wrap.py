"""Tests for `membra mcp wrap` / `unwrap`."""
import json

from membra.cli import main
from membra.mcp_wrap import is_wrapped, unwrap_spec, wrap_spec

SERVER = {
    "command": "npx",
    "args": ["-y", "@modelcontextprotocol/server-filesystem", "/work"],
    "env": {"NO_COLOR": "1"},
}


def write_config(path):
    path.write_text(json.dumps({
        "mcpServers": {
            "files": dict(SERVER),
            "already": {
                "command": "membra",
                "args": ["mcp", "--", "node", "server.js"],
            },
        }
    }), encoding="utf-8")


def test_wrap_spec_is_idempotent_and_keeps_extra_keys():
    wrapped = wrap_spec(SERVER)
    assert wrapped["command"] == "membra"
    assert wrapped["args"] == ["mcp", "--", "npx", "-y",
                               "@modelcontextprotocol/server-filesystem", "/work"]
    assert wrapped["env"] == {"NO_COLOR": "1"}
    assert is_wrapped(wrapped)
    assert wrap_spec(wrapped) is None
    assert unwrap_spec(wrapped) == SERVER


def test_wrap_dry_run_backup_and_unwrap(tmp_path, monkeypatch, capsys):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    config = home / ".claude.json"
    write_config(config)
    original = config.read_text(encoding="utf-8")
    backup = config.with_suffix(".json.membra.bak")

    assert main(["mcp", "wrap", "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "files:" in out
    assert "dry run" in out
    assert config.read_text(encoding="utf-8") == original
    assert not backup.exists()

    assert main(["mcp", "wrap"]) == 0
    capsys.readouterr()
    data = json.loads(config.read_text(encoding="utf-8"))
    assert data["mcpServers"]["files"]["command"] == "membra"
    assert data["mcpServers"]["files"]["args"][:2] == ["mcp", "--"]
    assert data["mcpServers"]["already"]["command"] == "membra"
    assert backup.exists()

    after_wrap = config.read_text(encoding="utf-8")
    assert main(["mcp", "wrap"]) == 0
    capsys.readouterr()
    assert config.read_text(encoding="utf-8") == after_wrap

    assert main(["mcp", "unwrap"]) == 0
    capsys.readouterr()
    restored = json.loads(config.read_text(encoding="utf-8"))
    assert restored["mcpServers"]["files"] == SERVER
    assert restored["mcpServers"]["already"]["command"] == "node"
    assert restored["mcpServers"]["already"]["args"] == ["server.js"]


def test_wrap_explicit_config(tmp_path, monkeypatch, capsys):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    config = tmp_path / "mcp.json"
    write_config(config)

    assert main(["mcp", "wrap", "--config", str(config), "--no-backup"]) == 0
    capsys.readouterr()
    data = json.loads(config.read_text(encoding="utf-8"))
    assert data["mcpServers"]["files"]["command"] == "membra"
    assert not config.with_suffix(".json.membra.bak").exists()
