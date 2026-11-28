"""Diagnose explicitly instrumented tool outcomes without exposing payloads."""
from dataclasses import dataclass

from agenttrace.models import Trace


@dataclass(frozen=True)
class ToolFinding:
    span_id: str
    event_index: int
    reason: str


def diagnose_tool_calls(trace: Trace) -> list[ToolFinding]:
    """Report explicit outcome signals; absent telemetry is not a failure."""
    findings = []
    for span in trace.spans:
        for index, event in enumerate(span.events):
            if event.event_type != "tool_call":
                continue
            attrs = event.attributes
            outcome = attrs.get("outcome")
            count = attrs.get("result_count")
            if outcome == "error":
                reason = "tool_error"
            elif outcome == "timeout":
                reason = "tool_timeout"
            elif attrs.get("output_valid") is False:
                reason = "unexpected_output"
            elif (
                attrs.get("expects_nonempty") is True
                and type(count) is int
                and count == 0
            ):
                reason = "empty_output"
            else:
                continue
            findings.append(ToolFinding(span.span_id, index, reason))
    return findings
