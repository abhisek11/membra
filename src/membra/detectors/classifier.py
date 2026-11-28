"""Plug any model-based classifier into Membra.

    from transformers import pipeline
    clf = pipeline("text-classification", model="<your injection classifier>")

    def score(text: str) -> float:
        r = clf(text, truncation=True)[0]
        return r["score"] if r["label"] == "INJECTION" else 0.0

    guard = Guard(extra_detectors=[ClassifierDetector(score)])

``score`` may also call an LLM judge or a hosted moderation API. It must return
a probability between 0 and 1. Exceptions follow the policy's ``on_error``.
"""
from __future__ import annotations

from collections.abc import Callable, Iterable

from ..models import Finding, Stage
from .base import Detector, ScanContext


class ClassifierDetector(Detector):
    def __init__(self, score: "Callable[[str], float]", *, name: str = "classifier",
                 category: str = "prompt_injection",
                 stages=(Stage.INPUT, Stage.TOOL_RESULT, Stage.TOOL_DEFINITION)):
        self.score = score
        self.name = name
        self.category = category
        self.stages = frozenset(stages)

    def scan(self, ctx: ScanContext) -> Iterable[Finding]:
        if not ctx.text.strip():
            return
        value = float(self.score(ctx.text))
        if not 0.0 <= value <= 1.0:
            raise ValueError(f"classifier {self.name!r} returned {value}, expected 0..1")
        if value > 0:
            yield self.finding(self.category, f"{self.name}.score",
                               f"Classifier flagged content ({value:.2f})", value)
