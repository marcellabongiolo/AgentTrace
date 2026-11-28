"""Conservative comparison of sequential, instrumented agent executions."""
from __future__ import annotations

from dataclasses import dataclass

from agenttrace.models import Trace


@dataclass(frozen=True)
class Divergence:
    index: int
    reason: str
    observed_step: str | None
    baseline_step: str | None


def _steps(trace: Trace):
    # Only compare top-level operations; nested errors can propagate to parents.
    return sorted(
        (span for span in trace.spans if span.parent_id is None),
        key=lambda span: span.start_time,
    )


def first_divergence(observed: Trace, baseline: Trace) -> Divergence | None:
    """Compare completed sequential runs with an explicit matching task ID.

    Returns the first observable difference, not a proven root cause.
    Raises ValueError for incompatible or overlapping runs.
    """
    task = observed.metadata.get("task_id")
    if (
        not isinstance(task, str) or not task
        or task != baseline.metadata.get("task_id")
        or observed.name != baseline.name
        or baseline.status != "ok"
        or observed.status not in ("ok", "error")
    ):
        raise ValueError("A completed successful baseline for the same task is required")

    actual, expected = _steps(observed), _steps(baseline)
    for steps in (actual, expected):
        for i, step in enumerate(steps):
            if step.end_time is None or step.status not in ("ok", "error"):
                raise ValueError("Incomplete step")
            if i and step.start_time < steps[i - 1].end_time:
                raise ValueError("Overlapping steps are not supported")
    for i in range(max(len(actual), len(expected))):
        a = actual[i] if i < len(actual) else None
        b = expected[i] if i < len(expected) else None
        if a is None or b is None:
            return Divergence(i, "missing_step" if a is None else "extra_step",
                              a.name if a else None, b.name if b else None)
        if a.name != b.name:
            return Divergence(i, "step_mismatch", a.name, b.name)
        if a.status != b.status:
            return Divergence(i, "status_mismatch", a.name, b.name)
    return None
