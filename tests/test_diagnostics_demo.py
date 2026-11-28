import pytest

from agenttrace import AgentTrace
from agenttrace.diagnostic_report import diagnostic_report
from agenttrace.examples.monitoring_demo import run_demo


def test_demo_diagnostics():
    tracer = AgentTrace(auto_export=False)
    run_demo(tracer, "agent observability")
    baseline = tracer.last_trace
    with pytest.raises(ValueError):
        run_demo(tracer, "agent observability", fail=True)
    failed = tracer.last_trace
    report = diagnostic_report([baseline.to_dict(), failed.to_dict()])
    item = report["traces"][1]
    assert item["comparison"]["baseline_id"] == baseline.trace_id
    assert item["comparison"]["divergence"]["observed_step"] == "prepare_summary"
    assert item["reliability"]["retry_events"] == 1
    assert item["reliability"]["timeout_events"] == 1
    assert len(item["context_findings"]) == 2
    assert item["tool_findings"][0]["reason"] == "tool_timeout"
    assert report["clusters"][0]["count"] == 1


@pytest.mark.asyncio
async def test_async_task_identity():
    tracer = AgentTrace(auto_export=False)

    @tracer.trace_agent("async", task_id="example")
    async def execute():
        return 1

    assert await execute() == 1
    assert tracer.last_trace.metadata["task_id"] == "example"
