"""Core data types shared by every part of Membra."""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum, IntEnum
from typing import Any


class Action(IntEnum):
    """What to do with the inspected content. Higher is more severe."""

    ALLOW = 0
    WARN = 1     # let it through, but record it
    REDACT = 2   # let a cleaned copy through
    ASK = 3      # a human must approve
    BLOCK = 4

    @property
    def label(self) -> str:
        return self.name.lower()

    @classmethod
    def parse(cls, value: "str | Action") -> "Action":
        if isinstance(value, Action):
            return value
        try:
            return cls[str(value).strip().upper()]
        except KeyError:
            valid = ", ".join(a.label for a in cls)
            raise ValueError(f"unknown action {value!r}; expected one of: {valid}") from None


class Stage(str, Enum):
    """Where in the agent loop the content was seen."""

    INPUT = "input"                      # prompt going to the model
    OUTPUT = "output"                    # text coming back from the model
    TOOL_CALL = "tool_call"              # an action the agent wants to perform
    TOOL_RESULT = "tool_result"          # data a tool returned to the agent
    TOOL_DEFINITION = "tool_definition"  # a tool's name, description and schema


@dataclass(frozen=True)
class Finding:
    """One thing a detector noticed.

    ``span`` points into the scanned string. Findings that carry a ``replacement``
    can be redacted. The matched text itself is deliberately never stored, so a
    finding is always safe to log.
    """

    category: str
    rule_id: str
    message: str
    score: float
    detector: str = ""
    span: "tuple[int, int] | None" = None
    replacement: "str | None" = None
    field_path: str = ""
    references: "tuple[str, ...]" = ()

    def to_dict(self) -> dict:
        d: dict[str, Any] = {
            "category": self.category,
            "rule_id": self.rule_id,
            "message": self.message,
            "score": round(self.score, 3),
            "detector": self.detector,
        }
        if self.field_path:
            d["field"] = self.field_path
        if self.references:
            d["references"] = list(self.references)
        return d


@dataclass
class Decision:
    """The verdict for one inspected item."""

    action: Action
    stage: Stage
    findings: "list[Finding]" = field(default_factory=list)
    text: str = ""                      # safe text to forward (redacted if needed)
    args: Any = None                    # safe tool arguments (redacted if needed)
    tool: str = ""
    monitor_only: bool = False          # True when policy mode is "monitor"
    would_be: Action = Action.ALLOW     # what enforce mode would have done

    @property
    def allowed(self) -> bool:
        """True when the content may proceed without a human."""
        return self.action <= Action.REDACT

    @property
    def blocked(self) -> bool:
        return self.action == Action.BLOCK

    @property
    def needs_approval(self) -> bool:
        return self.action == Action.ASK

    @property
    def redacted(self) -> bool:
        return self.action == Action.REDACT

    @property
    def reason(self) -> str:
        if not self.findings:
            return "clean"
        seen: dict[str, str] = {}
        for f in sorted(self.findings, key=lambda f: -f.score):
            seen.setdefault(f.rule_id, f.message)
        parts = [f"{msg} [{rid}]" for rid, msg in list(seen.items())[:4]]
        if len(seen) > 4:
            parts.append(f"+{len(seen) - 4} more")
        return "; ".join(parts)

    def to_dict(self) -> dict:
        """A log-safe summary: no raw content, no secret values."""
        d = {
            "action": self.action.label,
            "stage": self.stage.value,
            "reason": self.reason,
            "findings": [f.to_dict() for f in self.findings],
        }
        if self.tool:
            d["tool"] = self.tool
        if self.monitor_only:
            d["monitor_only"] = True
            d["would_be"] = self.would_be.label
        return d


class MembraError(Exception):
    """Base class for all Membra errors."""


class MembraBlocked(MembraError):
    """Raised by integrations when content may not proceed."""

    def __init__(self, decision: Decision):
        self.decision = decision
        verb = "requires approval" if decision.needs_approval else "blocked"
        super().__init__(f"Membra {verb} ({decision.stage.value}): {decision.reason}")
