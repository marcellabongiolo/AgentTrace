"""Detect application-reported context and retrieval problems."""
from dataclasses import dataclass

from agenttrace.models import Trace


@dataclass(frozen=True)
class ContextFinding:
    span_id: str
    event_index: int
    reason: str


def diagnose_context(trace: Trace) -> list[ContextFinding]:
    """Return explicit evidence, not inferred causes or document contents."""
    findings = []
    for span in trace.spans:
        for index, event in enumerate(span.events):
            attrs = event.attributes
            if event.event_type == "context":
                if attrs.get("truncated") is True:
                    findings.append(ContextFinding(span.span_id, index, "context_truncated"))
                if attrs.get("required_context_present") is False:
                    findings.append(ContextFinding(span.span_id, index, "required_context_missing"))
            elif event.event_type == "retrieval":
                if attrs.get("matches_expected_document") is False:
                    findings.append(ContextFinding(span.span_id, index, "retrieval_mismatch"))
    return findings
