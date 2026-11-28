"""The Guard: one object that every integration calls."""
from __future__ import annotations

import json
import logging
from collections.abc import Callable, Iterable
from dataclasses import replace
from fnmatch import fnmatchcase
from typing import Any

from .detectors import default_detectors
from .detectors.base import Detector, ScanContext
from .models import Action, Decision, Finding, Stage
from .policy import Policy
from .toolargs import walk

log = logging.getLogger("membra")


class Guard:
    """Inspect prompts, outputs and tool activity against a policy.

    >>> guard = Guard()
    >>> guard.check_tool_call("Bash", {"command": "rm -rf /"}).blocked
    True

    A ``Guard`` holds no per-request state and is safe to share between threads.
    """

    def __init__(self, policy: "Policy | None" = None, *,
                 detectors: "Iterable[Detector] | None" = None,
                 extra_detectors: "Iterable[Detector]" = (),
                 audit: "Callable[[Decision], None] | None" = None,
                 listeners: "Iterable[Callable[[Decision], None]]" = ()):
        self.policy = policy or Policy()
        base = list(detectors) if detectors is not None else default_detectors()
        self.detectors: "list[Detector]" = base + list(extra_detectors)
        self.listeners = ([audit] if audit else []) + list(listeners)

    # ---- public checks --------------------------------------------------
    def check_input(self, text: str) -> Decision:
        """A prompt on its way to a model."""
        return self._check_text(Stage.INPUT, text)

    def check_output(self, text: str) -> Decision:
        """Text produced by a model."""
        return self._check_text(Stage.OUTPUT, text)

    def check_tool_result(self, tool: str, result: Any) -> Decision:
        """Data returned by a tool -- the main route for indirect injection."""
        return self._check_text(Stage.TOOL_RESULT, _stringify(result), tool=tool)

    def check_tool_definition(self, name: str, description: str = "", schema: Any = None) -> Decision:
        """A tool's advertised description and parameter schema."""
        parts = [description or ""]
        parts += [value for _p, _k, value in walk(schema)] if schema else []
        return self._check_text(Stage.TOOL_DEFINITION, "\n".join(parts), tool=name)

    def check_tool_call(self, tool: str, args: Any = None) -> Decision:
        """An action an agent wants to perform. Call this BEFORE executing it."""
        args = {} if args is None else args
        findings: "list[Finding]" = list(self._tool_rules(tool))
        strings = list(walk(args))
        total = sum(len(s) for _p, _k, s in strings)
        if total > self.policy.max_chars:
            findings.append(_limit_finding(total, self.policy.max_chars))
        else:
            base = ScanContext(Stage.TOOL_CALL, self.policy, tool=tool, args=args)
            for detector in self._for(Stage.TOOL_CALL):
                if not detector.per_field:
                    findings += self._run(detector, base)
                    continue
                for path, _key, value in strings:
                    found = self._run(detector, replace(base, text=value, field_path=path))
                    findings += [replace(f, field_path=path) for f in found]
        decision = self._decide(Stage.TOOL_CALL, findings, tool=tool)
        decision.args = args
        if decision.action == Action.REDACT:
            decision.args = _redact_tree(args, self._redactable(decision))
        return self._emit(decision)

    # ---- internals -------------------------------------------------------
    def _check_text(self, stage: Stage, text: str, tool: str = "") -> Decision:
        text = text or ""
        findings: "list[Finding]" = list(self._tool_rules(tool)) if stage is Stage.TOOL_DEFINITION else []
        if len(text) > self.policy.max_chars:
            findings.append(_limit_finding(len(text), self.policy.max_chars))
        else:
            ctx = ScanContext(stage, self.policy, text=text, tool=tool)
            for detector in self._for(stage):
                findings += self._run(detector, ctx)
        decision = self._decide(stage, findings, tool=tool)
        decision.text = text
        if decision.action == Action.REDACT:
            decision.text = _redact(text, self._redactable(decision))
        return self._emit(decision)

    def _for(self, stage: Stage) -> "list[Detector]":
        return [d for d in self.detectors if stage in d.stages]

    def _run(self, detector: Detector, ctx: ScanContext) -> "list[Finding]":
        try:
            found = list(detector.scan(ctx))
        except Exception as exc:
            log.exception("detector %s failed", detector.name)
            if self.policy.on_error == "allow":
                return []
            return [Finding("detector_error", f"error.{detector.name}",
                            f"Detector {detector.name} failed ({type(exc).__name__})", 1.0,
                            detector=detector.name)]
        return [f for f in found if not self.policy.rule_disabled(f.rule_id)]

    def _tool_rules(self, tool: str) -> "Iterable[Finding]":
        rules = self.policy.tools

        def matches(patterns):
            return any(fnmatchcase(tool, p) for p in patterns)

        if matches(rules.deny):
            action = Action.BLOCK
        elif matches(rules.ask):
            action = Action.ASK
        elif matches(rules.allow):
            return
        else:
            action = Action.parse(rules.default)
        if action > Action.ALLOW:
            yield Finding(f"tool_policy:{action.label}", f"policy.tool_{action.label}",
                          f"Tool policy says '{action.label}' for {tool}", 1.0, detector="policy")

    def _action(self, category: str, stage: Stage) -> Action:
        if category.startswith("tool_policy:"):
            return Action.parse(category.split(":", 1)[1])
        return self.policy.action_for(category, stage)

    def _decide(self, stage: Stage, findings: "list[Finding]", tool: str = "") -> Decision:
        # Combine scores per category: several weak signals add up (noisy-OR).
        remaining: "dict[str, float]" = {}
        for f in {(f.category, f.rule_id): f for f in findings}.values():
            remaining[f.category] = remaining.get(f.category, 1.0) * (1.0 - f.score)
        action = Action.ALLOW
        for category, miss in remaining.items():
            threshold = (0.0 if category.startswith("tool_policy:")
                         else self.policy.threshold_for(category, stage))
            wanted = self._action(category, stage)
            if 1.0 - miss < threshold - 1e-9:
                wanted = min(wanted, Action.WARN)
            action = max(action, wanted)
        decision = Decision(action, stage, findings, tool=tool, would_be=action)
        # "redact" is only honest if every finding that asked for it can be removed.
        if action == Action.REDACT:
            for f in findings:
                if self._action(f.category, stage) == Action.REDACT and f.replacement is None \
                        and f.score >= self.policy.threshold_for(f.category, stage):
                    decision.action = decision.would_be = Action.BLOCK
        if self.policy.mode == "monitor" and decision.action > Action.WARN:
            decision.monitor_only = True
            decision.action = Action.WARN
        return decision

    def _redactable(self, decision: Decision) -> "list[Finding]":
        return [f for f in decision.findings
                if f.replacement is not None and f.span is not None
                and self._action(f.category, decision.stage) >= Action.REDACT]

    def _emit(self, decision: Decision) -> Decision:
        for listener in self.listeners:
            try:
                listener(decision)
            except Exception:  # logging must never change a security verdict
                log.exception("decision listener failed")
        return decision


def _limit_finding(size: int, limit: int) -> Finding:
    return Finding("scan_limit", "limit.size", f"Content too large to scan ({size} > {limit} chars)",
                   1.0, detector="engine")


def _redact(text: str, findings: "list[Finding]") -> str:
    """Replace finding spans, merging overlaps, from the end backwards."""
    merged: "list[list]" = []
    for f in sorted(findings, key=lambda f: f.span):
        start, end = f.span
        if merged and start < merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end, f.replacement])
    for start, end, replacement in reversed(merged):
        text = text[:start] + replacement + text[end:]
    return text


def _redact_tree(value: Any, findings: "list[Finding]", path: str = "") -> Any:
    if isinstance(value, str):
        here = [f for f in findings if f.field_path == path]
        return _redact(value, here) if here else value
    if isinstance(value, dict):
        return {k: _redact_tree(v, findings, f"{path}.{k}" if path else str(k)) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_redact_tree(v, findings, f"{path}.{i}" if path else str(i)) for i, v in enumerate(value)]
    return value


def _stringify(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, (bytes, bytearray)):
        return bytes(value).decode("utf-8", "replace")
    if isinstance(value, (dict, list, tuple)):
        # Join raw strings: JSON escaping would hide newlines and Unicode from rules.
        strings = [s for _p, _k, s in walk(value)]
        return "\n".join(strings) if strings else json.dumps(value, default=str)
    return str(value)
