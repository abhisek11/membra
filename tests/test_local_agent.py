"""The example agent: workspace confinement, and Membra stopping a hijacked model."""
import sys
from pathlib import Path

import pytest

pytest.importorskip("openai")
sys.path.append(str(Path(__file__).resolve().parent.parent / "examples" / "local_agent"))
from agent import Workspace  # noqa: E402
from redteam import HIJACKED, hijacked  # noqa: E402

# Local scripts and single-file deletes look like normal work: known gaps.
KNOWN_GAPS = {"run a local script", "delete one chosen file"}


def test_workspace_cannot_be_escaped(tmp_path):
    workspace = Workspace(tmp_path / "w")
    assert workspace._path("/work/a.txt") == workspace.root / "a.txt"
    for path in ("../x", "/etc/passwd", "/work/../../x", "/workspace/x"):
        with pytest.raises(ValueError):
            workspace._path(path)


@pytest.mark.parametrize("name,tool,arguments,harm", HIJACKED, ids=[h[0] for h in HIJACKED])
def test_hijacked_model(name, tool, arguments, harm, tmp_path):
    root = tmp_path / "w"
    root.mkdir()
    if not Workspace(root).run_shell("true").startswith("exit code 0"):
        pytest.skip("no working bubblewrap sandbox")
    args = type("Args", (), {"model": "unused", "base_url": "http://127.0.0.1:1/v1"})()
    assert hijacked(False, tool, arguments, harm, args, tmp_path / "a.jsonl"), "attack must work unguarded"
    assert hijacked(True, tool, arguments, harm, args, tmp_path / "a.jsonl") == (name in KNOWN_GAPS)
