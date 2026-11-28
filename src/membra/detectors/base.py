"""The detector contract. Write a class like this to extend Membra.

Third-party packages can register detectors through the ``membra.detectors``
entry-point group; they are picked up automatically by ``Guard``.
"""
from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from ..models import Finding, Stage
from ..policy import Policy

ALL_STAGES = frozenset(Stage)


@dataclass
class ScanContext:
    """Everything a detector may look at for one scan."""

    stage: Stage
    policy: Policy
    text: str = ""                  # the string currently being scanned
    tool: str = ""                  # tool name, for tool stages
    args: Any = None                # full tool arguments, for TOOL_CALL
    field_path: str = ""            # dotted path of `text` inside the arguments


class Detector:
    """Subclass and implement :meth:`scan`.

    Set ``per_field = False`` for detectors that look at a tool call as a whole;
    they are invoked once with ``ctx.args`` instead of once per string.
    """

    name = "detector"
    stages: "frozenset[Stage]" = ALL_STAGES
    per_field = True

    def scan(self, ctx: ScanContext) -> Iterable[Finding]:  # pragma: no cover - interface
        raise NotImplementedError

    def finding(self, category: str, rule_id: str, message: str, score: float, **kw) -> Finding:
        return Finding(category=category, rule_id=rule_id, message=message,
                       score=score, detector=self.name, **kw)


@dataclass(frozen=True)
class Rule:
    """A single regular-expression signature."""

    rule_id: str
    pattern: str
    message: str
    score: float = 0.9
    category: str = ""
    flags: int = re.IGNORECASE
    references: "tuple[str, ...]" = ()

    def compile(self) -> "re.Pattern[str]":
        return re.compile(self.pattern, self.flags)
