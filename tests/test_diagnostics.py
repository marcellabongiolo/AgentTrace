import pytest

from agenttrace.diagnostics import first_divergence
from agenttrace.models import Span, Trace


def run(names, *, task="search", status="ok"):
    return Trace(
        name="agent", status=status, metadata={"task_id": task},
        spans=[
            Span(name=name, start_time=i * 2, end_time=i * 2 + 1, status=state)
            for i, (name, state) in enumerate(names)
        ],
    )


def test_first_status_difference():
    baseline = run([("search", "ok"), ("summary", "ok")])
    failed = run([("search", "ok"), ("summary", "error")], status="error")
    result = first_divergence(failed, baseline)
    assert (result.index, result.reason, result.observed_step) == (1, "status_mismatch", "summary")


@pytest.mark.parametrize("steps,reason", [
    ([("other", "ok")], "step_mismatch"),
    ([], "missing_step"),
    ([("search", "ok"), ("extra", "ok")], "extra_step"),
])
def test_structure_difference(steps, reason):
    assert first_divergence(run(steps), run([("search", "ok")])).reason == reason


def test_matching_runs():
    assert first_divergence(run([("search", "ok")]), run([("search", "ok")])) is None


def test_incompatible_baseline():
    with pytest.raises(ValueError):
        first_divergence(run([], task="other"), run([]))


def test_overlapping_steps():
    observed = run([("search", "ok"), ("summary", "ok")])
    observed.spans[0].end_time = 3
    with pytest.raises(ValueError, match="Overlapping"):
        first_divergence(observed, run([]))


def test_incomplete_step():
    observed = run([("search", "ok")])
    observed.spans[0].end_time = None
    with pytest.raises(ValueError, match="Incomplete"):
        first_divergence(observed, run([]))
