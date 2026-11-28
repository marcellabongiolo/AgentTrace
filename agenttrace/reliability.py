"""Summarize explicitly recorded retry and timeout events."""
from dataclasses import dataclass

from agenttrace.models import Trace


@dataclass(frozen=True)
class ReliabilitySummary:
    retry_events: int
    timeout_events: int
    affected_spans: int


def summarize_reliability(trace: Trace) -> ReliabilitySummary:
    """Count recorded events, not inferred attempts or unique incidents.

    A timeout can be a standalone timeout event or a tool_call with
    outcome=timeout. Instrument each occurrence once to avoid double counting.
    """
    retries = timeouts = 0
    affected = set()
    for span in trace.spans:
        for event in span.events:
            if event.event_type == "retry":
                retries += 1
            elif event.event_type == "timeout" or (
                event.event_type == "tool_call"
                and event.attributes.get("outcome") == "timeout"
            ):
                timeouts += 1
            else:
                continue
            affected.add(span.span_id)
    return ReliabilitySummary(retries, timeouts, len(affected))
