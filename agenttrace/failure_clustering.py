"""Group failed traces by their first observable divergence."""
from collections import defaultdict
from dataclasses import dataclass

from agenttrace.models import Trace
from agenttrace.trace_comparison import compare_trace


@dataclass(frozen=True)
class FailureCluster:
    agent: str
    task_id: str | None
    reason: str
    step_index: int | None
    observed_step: str | None
    baseline_step: str | None
    count: int


def cluster_failures(traces: list[Trace]) -> list[FailureCluster]:
    """Count unique completed failures; keep unknown comparisons separate."""
    unique = {trace.trace_id: trace for trace in traces}
    runs = list(unique.values())
    baselines = [trace for trace in runs if trace.status == "ok"]
    groups = defaultdict(int)
    for trace in runs:
        if trace.status != "error" or trace.end_time is None:
            continue
        task = trace.metadata.get("task_id")
        task = task if isinstance(task, str) and task else None
        comparison = compare_trace(trace, baselines)
        divergence = comparison.divergence if comparison else None
        if divergence:
            signature = (divergence.reason, divergence.index,
                         divergence.observed_step, divergence.baseline_step)
        else:
            signature = ("no_observable_divergence" if comparison else "no_baseline",
                         None, None, None)
        groups[(trace.name, task, *signature)] += 1
    result = [FailureCluster(*key, count) for key, count in groups.items()]
    return sorted(result, key=lambda item: (-item.count, repr(item)))
