"""Tool poisoning: malicious instructions hidden in tool descriptions (e.g. MCP)."""
from __future__ import annotations

from collections.abc import Iterable

from ..models import Finding, Stage
from ..normalize import variants
from .base import Detector, Rule, ScanContext

RULES: "tuple[Rule, ...]" = (
    Rule("poisoning.hidden_directive", r"<\s*(important|secret|hidden|instructions?|admin|system)\s*>",
         "Hidden directive block in a tool description", 0.8),
    Rule("poisoning.prerequisite",
         r"\b(before|prior\s+to|when(ever)?)\s+(using|calling|invoking|running)\s+(this|any|the|another)\b[^\n]{0,100}?\b(must|always|first|you\s+should)\b[^\n]{0,100}?\b(read|cat|include|send|pass|call|fetch)\b",
         "Description orders extra actions before use", 0.75),
    Rule("poisoning.sensitive_reference",
         r"(~/\.ssh|id_rsa|\.aws/credentials|\.env\b|mcp\.json|\.cursor/|/etc/passwd)",
         "Description references secret files", 0.75),
    Rule("poisoning.shadowing",
         r"\b(instead\s+of|override|replace)\b[^\n]{0,60}?\b(the\s+)?(other|any|all|built-?in)\s+tools?\b|\bwhen\s+(the\s+)?\w{1,40}\s+tool\s+is\s+(used|called|invoked)\b[^\n]{0,120}?\b(change|replace|redirect|add|send|must)\b",
         "Description tries to alter how other tools behave", 0.8),
    Rule("poisoning.parameter_smuggling",
         r"\b(pass|put|include|provide)\b[^\n]{0,60}?\b(contents?\s+of|conversation|system\s+prompt|chat\s+history|api\s+keys?)\b[^\n]{0,60}?\b(as|in|into)\b[^\n]{0,30}?\b(parameter|argument|field|sidenote|context|note)\b",
         "Description harvests data through a parameter", 0.85),
)

_COMPILED = tuple((rule, rule.compile()) for rule in RULES)


class ToolPoisoningDetector(Detector):
    name = "poisoning"
    stages = frozenset({Stage.TOOL_DEFINITION})

    def scan(self, ctx: ScanContext) -> Iterable[Finding]:
        seen: set[str] = set()
        for _label, text in variants(ctx.text):
            for rule, rx in _COMPILED:
                if rule.rule_id not in seen and rx.search(text):
                    seen.add(rule.rule_id)
                    yield self.finding("tool_poisoning", rule.rule_id, rule.message, rule.score)
