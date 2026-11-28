"""Append-only JSON-lines audit log. Never contains raw content or secrets."""
from __future__ import annotations

import json
import os
import threading
import time
from collections import deque
from pathlib import Path

from .models import Decision
from .policy import config_dir


def default_audit_path() -> Path:
    return Path(os.environ.get("MEMBRA_AUDIT") or config_dir() / "audit.jsonl").expanduser()


class AuditLog:
    """Pass an instance as ``Guard(audit=AuditLog())``."""

    def __init__(self, path: "str | os.PathLike | None" = None, *, source: str = "sdk",
                 log_clean: bool = True):
        self.path = Path(path).expanduser() if path else default_audit_path()
        self.source = source
        self.log_clean = log_clean
        self._lock = threading.Lock()

    def __call__(self, decision: Decision) -> None:
        if not self.log_clean and not decision.findings:
            return
        record = {"ts": round(time.time(), 3), "source": self.source, **decision.to_dict()}
        line = json.dumps(record, ensure_ascii=False) + "\n"
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            fd = os.open(self.path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
            with os.fdopen(fd, "a", encoding="utf-8") as handle:
                handle.write(line)

    def tail(self, n: int = 20) -> "list[dict]":
        if not self.path.is_file():
            return []
        with open(self.path, encoding="utf-8") as handle:
            lines = deque(handle, maxlen=n)
        records = []
        for line in lines:
            try:
                records.append(json.loads(line))
            except json.JSONDecodeError:
                continue
        return records
