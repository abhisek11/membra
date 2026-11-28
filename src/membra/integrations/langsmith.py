"""Send Membra verdicts to LangSmith traces.

    guard = Guard(listeners=[LangSmithReporter()])

Each verdict with findings is attached to the current run as a tag and metadata.
With ``feedback=True`` it is also recorded as run feedback. Only rule ids and
messages are sent -- never the inspected content.
"""
from __future__ import annotations

import logging

try:
    from langsmith import Client
    from langsmith.run_helpers import get_current_run_tree
except ImportError as exc:  # pragma: no cover
    raise ImportError("this integration needs LangSmith: pip install 'membra-guard[langsmith]'") from exc

from ..models import Decision

log = logging.getLogger("membra")


class LangSmithReporter:
    def __init__(self, client: "Client | None" = None, *, feedback: bool = False):
        self.client = client
        self.feedback = feedback

    def __call__(self, decision: Decision) -> None:
        if not decision.findings:
            return
        run = get_current_run_tree()
        if run is None:
            return
        verdict = (decision.would_be if decision.monitor_only else decision.action).label
        run.add_tags([f"membra:{verdict}"])
        # Append: one run may collect several verdicts.
        earlier = list((run.metadata or {}).get("membra_decisions", []))
        run.add_metadata({"membra_decisions": [*earlier, decision.to_dict()]})
        if self.feedback:
            try:
                self.client = self.client or Client()
                self.client.create_feedback(
                    key="membra", score=0 if decision.would_be > 1 else 1, value=verdict,
                    comment=decision.reason, run_id=run.id, trace_id=run.trace_id)
            except Exception:
                log.warning("could not send feedback to LangSmith", exc_info=True)
