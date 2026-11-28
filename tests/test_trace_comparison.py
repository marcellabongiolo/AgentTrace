import pytest

from agenttrace.models import Span, Trace
from agenttrace.trace_comparison import compare_trace


def run(start, *, task="research", status="ok", duration=2):
    return Trace(
        name="agent", start_time=start, end_time=start + duration,
        status=status, metadata={"task_id": task},
        spans=[Span(name="search", start_time=start, end_time=start + 1, status=status)],
    )


def test_latest_compatible_prior_baseline():
    failed = run(20, status="error", duration=4)
    old = run(1)
    latest = run(10)
    result = compare_trace(failed, [latest, old, run(30), run(15, task="other")])
    assert result.baseline_id == latest.trace_id
    assert result.observed_id == failed.trace_id
    assert result.divergence.reason == "status_mismatch"
    assert result.duration_delta_seconds == 2


def test_no_compatible_baseline():
    assert compare_trace(run(20, status="error"), [run(30), run(1, task="other")]) is None


def test_reject_success_as_observed():
    with pytest.raises(ValueError):
        compare_trace(run(20), [])


def test_reject_incomplete_observed():
    failed = run(20, status="error")
    failed.end_time = None
    with pytest.raises(ValueError):
        compare_trace(failed, [])


def test_skip_unsupported_baseline():
    bad = run(10)
    bad.spans[0].end_time = None
    good = run(1)
    assert compare_trace(run(20, status="error"), [bad, good]).baseline_id == good.trace_id


def test_no_step_difference_is_not_root_cause():
    failed = run(20, status="error")
    failed.spans[0].status = "ok"
    assert compare_trace(failed, [run(1)]).divergence is None
