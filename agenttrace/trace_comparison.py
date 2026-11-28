"""Compare failed executions against explicit successful task baselines."""
from dataclasses import dataclass

from agenttrace.diagnostics import Divergence, first_divergence
from agenttrace.models import Trace


@dataclass(frozen=True)
class TraceComparison:
    observed_id: str
    baseline_id: str
    divergence: Divergence | None
    duration_delta_seconds: float | None


def compare_trace(observed: Trace, candidates: list[Trace]) -> TraceComparison | None:
    """Use the latest compatible successful run completed before the failed run.

    Return None when no comparable baseline exists. Never compare a different
    task or use future executions. Unsupported sequences are skipped.
    """
    if observed.status != "error" or observed.end_time is None:
        raise ValueError("A completed failed trace is required")
    eligible = [
        trace for trace in candidates
        if trace.trace_id != observed.trace_id
        and trace.status == "ok"
        and trace.end_time is not None
        and trace.end_time <= observed.start_time
    ]
    for baseline in sorted(eligible, key=lambda t: (t.end_time, t.trace_id), reverse=True):
        try:
            divergence = first_divergence(observed, baseline)
        except ValueError:
            continue
        delta = None
        if observed.duration is not None and baseline.duration is not None:
            delta = round(observed.duration - baseline.duration, 6)
        return TraceComparison(observed.trace_id, baseline.trace_id, divergence, delta)
    return None
