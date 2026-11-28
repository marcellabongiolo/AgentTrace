from agenttrace.failure_clustering import cluster_failures
from agenttrace.models import Span, Trace


def run(start, status="ok", task="research", step="search"):
    return Trace(
        name="agent", status=status, start_time=start, end_time=start + 2,
        metadata={"task_id": task},
        spans=[Span(name=step, status=status, start_time=start, end_time=start + 1)],
    )


def test_group_repeated_failures_and_deduplicate():
    baseline = run(1)
    a, b = run(10, "error"), run(20, "error")
    groups = cluster_failures([baseline, a, b, a])
    assert len(groups) == 1
    assert groups[0].count == 2
    assert groups[0].reason == "status_mismatch"
    assert groups[0].step_index == 0


def test_distinct_steps_and_tasks():
    groups = cluster_failures([
        run(1), run(10, "error"), run(20, "error", step="summary"),
        run(30, "error", task="other"),
    ])
    assert {g.reason for g in groups} == {"status_mismatch", "step_mismatch", "no_baseline"}


def test_no_observable_divergence():
    failed = run(10, "error")
    failed.spans[0].status = "ok"
    assert cluster_failures([run(1), failed])[0].reason == "no_observable_divergence"


def test_ignore_success_and_incomplete():
    failed = run(10, "error")
    failed.end_time = None
    assert cluster_failures([run(1), failed]) == []


def test_missing_task():
    failed = run(10, "error")
    failed.metadata = {}
    group = cluster_failures([failed])[0]
    assert group.task_id is None
    assert group.reason == "no_baseline"


def test_order_independent_for_unique_traces():
    traces = [run(1), run(10, "error"), run(20, "error", step="other")]
    assert cluster_failures(traces) == cluster_failures(list(reversed(traces)))
