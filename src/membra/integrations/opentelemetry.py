"""Send Membra verdicts to OpenTelemetry.

    from membra.integrations.opentelemetry import OpenTelemetryListener

    guard = Guard(listeners=[OpenTelemetryListener()])

Every verdict increments the ``membra.verdicts`` counter with the action,
stage and tool as attributes, and every finding increments ``membra.findings``
with its rule id and category. With ``spans=True`` a ``membra.verdict`` span
is started per decision and each finding is recorded as an event on it. Only
rule ids, categories and messages are exported -- never the inspected content.
"""
from __future__ import annotations

from contextlib import nullcontext

try:
    from opentelemetry import trace
    from opentelemetry.metrics import get_meter
except ImportError as exc:  # pragma: no cover
    raise ImportError(
        "this integration needs OpenTelemetry: pip install 'membra-guard[opentelemetry]'"
    ) from exc

from ..models import Decision


class OpenTelemetryListener:
    """Export verdicts as metrics (and optionally spans) to any OTLP backend.

    Uses the global meter and tracer providers by default, so a normal
    ``opentelemetry-instrument`` setup exports Membra verdicts alongside the
    application's own telemetry. Pass ``meter=``/``tracer=`` to export
    somewhere else.
    """

    def __init__(self, *, meter=None, tracer=None, spans: bool = False):
        self.spans = spans
        self.meter = meter if meter is not None else get_meter("membra")
        self.tracer = tracer if tracer is not None else trace.get_tracer("membra")
        self.verdicts = self.meter.create_counter(
            "membra.verdicts", unit="1", description="Membra verdicts by action and stage"
        )
        self.findings = self.meter.create_counter(
            "membra.findings", unit="1", description="Membra findings by rule"
        )

    def __call__(self, decision: Decision) -> None:
        action = (decision.would_be if decision.monitor_only else decision.action).label
        attrs = {
            "action": action,
            "stage": decision.stage.value,
            "monitor_only": decision.monitor_only,
        }
        if decision.tool:
            attrs["tool"] = decision.tool
        self.verdicts.add(1, attrs)
        # `reason` stays out of the counter -- its many values would blow up
        # metric cardinality -- but it is log-safe, so spans may carry it.
        span_attrs = {**attrs, "reason": decision.reason}
        span = (
            self.tracer.start_as_current_span("membra.verdict", attributes=span_attrs)
            if self.spans
            else nullcontext()
        )
        with span as s:
            for finding in decision.findings:
                self.findings.add(
                    1, {"rule_id": finding.rule_id, "category": finding.category}
                )
                if s is not None:
                    s.add_event(
                        "membra.finding",
                        {
                            "rule_id": finding.rule_id,
                            "category": finding.category,
                            "score": round(finding.score, 3),
                        },
                    )
