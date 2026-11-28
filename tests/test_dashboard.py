import json
import threading
import time
import urllib.error
import urllib.request

import pytest
from conftest import FAKE_OPENAI_KEY

from membra import AuditLog, Guard
from membra.cli import main
from membra.dashboard import create_dashboard, summarise


@pytest.fixture
def dashboard(tmp_path):
    log = AuditLog(tmp_path / "audit.jsonl", source="test")
    guard = Guard(audit=log)
    guard.check_input("hello")
    guard.check_tool_call("<img src=x onerror=alert(1)>", {"command": "rm -rf /"})
    guard.check_input(f"key {FAKE_OPENAI_KEY}")
    server, url = create_dashboard(log, port=0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base, token = url.split("/#")
    yield base, token, log
    server.shutdown()
    server.server_close()


def fetch(url, token="", data=None, headers=None):
    all_headers = {**({"X-Membra-Token": token} if token else {}), **(headers or {})}
    request = urllib.request.Request(url, data=data, headers=all_headers)
    try:
        with urllib.request.urlopen(request, timeout=10) as r:
            return r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read()


def test_summary(dashboard):
    base, token, _ = dashboard
    status, _h, body = fetch(base + "/api/summary?hours=24", token)
    data = json.loads(body)
    assert status == 200 and data["total"] == 3 and data["stopped"] == 2
    assert data["actions"] == {"allow": 1, "block": 1, "redact": 1}
    assert data["events"][0]["action"] == "redact", "newest first, clean checks omitted"
    assert len(data["events"]) == 2 and sum(b["block"] for b in data["series"]) == 1
    assert FAKE_OPENAI_KEY.encode() not in body


def test_static_files_are_served_with_strict_headers(dashboard):
    base = dashboard[0]
    for path in ("/", "/app.js", "/style.css"):
        status, headers, body = fetch(base + path)
        assert status == 200 and body
        assert "default-src 'none'" in headers["Content-Security-Policy"]
    assert b"innerHTML" not in fetch(base + "/app.js")[2]


@pytest.mark.parametrize("path", ["/api/summary", "/../audit.jsonl", "/static/app.js"])
def test_data_needs_the_token(dashboard, path):
    assert fetch(dashboard[0] + path)[0] == 401
    assert fetch(dashboard[0] + path, "wrong")[0] == 401


def test_rebinding_and_cross_origin_refused(dashboard):
    base, token, _ = dashboard
    assert fetch(base + "/api/summary", token, headers={"Host": "evil.test"})[0] == 403
    assert fetch(base + "/api/check", token, b"{}", {"Origin": "https://evil.test"})[0] == 401


def test_try_box_checks_without_logging(dashboard):
    base, token, log = dashboard
    before = log.path.read_text()
    payload = {"stage": "tool_call", "tool": "shell", "args": {"command": "rm -rf /"}}
    status, _h, body = fetch(base + "/api/check", token, json.dumps(payload).encode())
    assert status == 200 and json.loads(body)["action"] == "block"
    assert log.path.read_text() == before
    for bad in (b"nope", b"[1]", b'{"stage": "x"}'):
        assert fetch(base + "/api/check", token, bad)[0] == 400


def test_loopback_only():
    with pytest.raises(ValueError):
        create_dashboard(host="0.0.0.0", port=0)


def test_summarise_window_and_monitor_mode():
    now = time.time()
    records = [{"ts": now - 10, "action": "warn", "would_be": "block", "source": "s", "findings": []},
               {"ts": now - 90000, "action": "block"}, {"action": "block"}]
    data = summarise(records, hours=24, now=now)
    assert data["total"] == 1 and data["actions"] == {"block": 1}
    assert len(summarise([], hours=720)["series"]) == 30


def test_demo_record(tmp_path):
    log = tmp_path / "d.jsonl"
    assert main(["demo", "--record", "--file", str(log)]) == 0
    assert len(AuditLog(log).tail(100)) == 10
