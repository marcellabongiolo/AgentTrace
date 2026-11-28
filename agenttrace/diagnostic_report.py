"""Adapt persisted telemetry to bounded diagnostic reports."""
from dataclasses import asdict

from agenttrace.context_diagnostics import diagnose_context
from agenttrace.failure_clustering import cluster_failures
from agenttrace.models import Span, Trace, TraceEvent
from agenttrace.reliability import summarize_reliability
from agenttrace.tool_diagnostics import diagnose_tool_calls
from agenttrace.trace_comparison import compare_trace


def restore_trace(payload: dict) -> Trace:
    fields = {k: v for k, v in payload.items() if k not in ("duration", "spans")}
    spans = []
    for raw in payload["spans"]:
        values = {k: v for k, v in raw.items() if k not in ("duration", "events")}
        spans.append(Span(**values, events=[TraceEvent(**e) for e in raw["events"]]))
    return Trace(**fields, spans=spans)


def diagnostic_report(payloads: list[dict]) -> dict:
    traces = [restore_trace(payload) for payload in payloads]
    reports = []
    for trace in traces:
        comparison = None
        if trace.status == "error" and trace.end_time is not None:
            comparison = compare_trace(trace, traces)
        reports.append({
            "trace_id": trace.trace_id,
            "tool_findings": [asdict(item) for item in diagnose_tool_calls(trace)],
            "context_findings": [asdict(item) for item in diagnose_context(trace)],
            "reliability": asdict(summarize_reliability(trace)),
            "comparison": asdict(comparison) if comparison else None,
        })
    return {
        "sample_size": len(traces),
        "traces": reports,
        "clusters": [asdict(item) for item in cluster_failures(traces)],
    }
