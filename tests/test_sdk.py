import asyncio

import pytest
import requests

from agenttrace import AgentTrace


class FakeResponse:
    def raise_for_status(self) -> None:
        return None


class FakeSession:
    def __init__(self) -> None:
        self.calls = []

    def post(self, url, json, headers, timeout):
        self.calls.append(
            {
                "url": url,
                "json": json,
                "headers": headers,
                "timeout": timeout,
            }
        )
        return FakeResponse()


def test_sync_trace_collects_nested_spans_and_exports():
    session = FakeSession()
    tracer = AgentTrace(
        endpoint="http://example.test/api/v1/traces",
        session=session,
        api_key="test-key",
    )

    @tracer.trace_agent("demo-agent")
    def run() -> str:
        with tracer.span("parent") as parent:
            parent.log_event("tool_call", "search", query="agent observability")
            with tracer.span("child") as child:
                child.set_metric("tokens_used", 12)
        return "ok"

    assert run() == "ok"
    assert tracer.last_trace is not None
    assert tracer.last_trace.status == "ok"
    assert [span.name for span in tracer.last_trace.spans] == ["child", "parent"]
    assert tracer.last_trace.spans[0].parent_id == tracer.last_trace.spans[1].span_id

    assert len(session.calls) == 1
    payload = session.calls[0]["json"]
    assert payload["name"] == "demo-agent"
    assert len(payload["spans"]) == 2
    assert session.calls[0]["headers"]["Authorization"] == "Bearer test-key"


def test_trace_records_exception_and_reraises():
    tracer = AgentTrace(auto_export=False)

    @tracer.trace_agent("broken-agent")
    def run() -> None:
        with tracer.span("failing-step"):
            raise RuntimeError("boom")

    with pytest.raises(RuntimeError, match="boom"):
        run()

    assert tracer.last_trace is not None
    assert tracer.last_trace.status == "error"
    assert tracer.last_trace.error == "boom"
    assert tracer.last_trace.spans[0].status == "error"


def test_async_agent_is_supported():
    tracer = AgentTrace(auto_export=False)

    @tracer.trace_agent("async-agent")
    async def run() -> int:
        with tracer.span("async-step") as span:
            span.set_metric("items", 3)
        return 3

    assert asyncio.run(run()) == 3
    assert tracer.last_trace is not None
    assert tracer.last_trace.status == "ok"
    assert tracer.last_trace.spans[0].metrics["items"] == 3


def test_export_failure_does_not_crash(monkeypatch):
    class BrokenSession:
        def post(self, *args, **kwargs):
            raise requests.ConnectionError("offline")

    tracer = AgentTrace(session=BrokenSession())

    assert tracer.send_trace({"trace_id": "trace-1"}) is False



def test_nested_sync_agent_restores_outer_span_context():
    tracer = AgentTrace(auto_export=False)
    observed = {}

    @tracer.trace_agent("inner-agent")
    def inner_agent():
        with tracer.span("inner-step") as span:
            observed["inner_trace_id"] = span.trace_id

    @tracer.trace_agent("outer-agent")
    def outer_agent():
        with tracer.span("workflow") as workflow:
            inner_agent()
            observed["inner_trace"] = tracer.last_trace
            with tracer.span("after-inner") as after:
                observed["after_parent_id"] = after.parent_id
            observed["workflow_span_id"] = workflow.span_id

    outer_agent()

    outer_trace = tracer.last_trace
    inner_trace = observed["inner_trace"]
    assert outer_trace is not None
    assert inner_trace is not None
    assert outer_trace.name == "outer-agent"
    assert inner_trace.name == "inner-agent"
    assert observed["inner_trace_id"] == inner_trace.trace_id
    assert inner_trace.trace_id != outer_trace.trace_id
    assert observed["after_parent_id"] == observed["workflow_span_id"]
    outer_spans = {span.name: span for span in outer_trace.spans}
    assert set(outer_spans) == {"workflow", "after-inner"}
    assert outer_spans["after-inner"].parent_id == outer_spans["workflow"].span_id


def test_nested_async_agent_restores_outer_span_context():
    tracer = AgentTrace(auto_export=False)
    observed = {}

    @tracer.trace_agent("inner-async-agent")
    async def inner_agent():
        with tracer.span("inner-async-step") as span:
            observed["inner_trace_id"] = span.trace_id
            await asyncio.sleep(0)

    @tracer.trace_agent("outer-async-agent")
    async def outer_agent():
        with tracer.span("async-workflow") as workflow:
            await inner_agent()
            observed["inner_trace"] = tracer.last_trace
            with tracer.span("after-inner-async") as after:
                observed["after_parent_id"] = after.parent_id
            observed["workflow_span_id"] = workflow.span_id

    asyncio.run(outer_agent())

    outer_trace = tracer.last_trace
    inner_trace = observed["inner_trace"]
    assert outer_trace is not None
    assert inner_trace is not None
    assert outer_trace.name == "outer-async-agent"
    assert inner_trace.name == "inner-async-agent"
    assert observed["inner_trace_id"] == inner_trace.trace_id
    assert inner_trace.trace_id != outer_trace.trace_id
    assert observed["after_parent_id"] == observed["workflow_span_id"]
    outer_spans = {span.name: span for span in outer_trace.spans}
    assert set(outer_spans) == {"async-workflow", "after-inner-async"}
    assert outer_spans["after-inner-async"].parent_id == outer_spans["async-workflow"].span_id



def test_closed_span_context_cannot_be_reentered():
    tracer = AgentTrace(auto_export=False)

    @tracer.trace_agent("agent")
    def run():
        with tracer.span("parent") as parent:
            child = tracer.span("child")
            with child:
                pass

            with pytest.raises(RuntimeError, match="cannot be entered more than once"):
                with child:
                    pass

            with tracer.span("sibling") as sibling:
                assert sibling.parent_id == parent.span_id

    run()

    assert tracer.last_trace is not None
    spans = {span.name: span for span in tracer.last_trace.spans}
    assert set(spans) == {"parent", "child", "sibling"}
    assert spans["sibling"].parent_id == spans["parent"].span_id


def test_active_span_context_cannot_be_entered_twice():
    tracer = AgentTrace(auto_export=False)

    @tracer.trace_agent("agent")
    def run():
        with tracer.span("parent") as parent:
            with pytest.raises(RuntimeError, match="cannot be entered more than once"):
                with parent:
                    pass
            assert parent.end_time is None

    run()
    assert tracer.last_trace is not None
    assert [span.name for span in tracer.last_trace.spans] == ["parent"]



def test_span_duration_uses_monotonic_clock_when_wall_clock_moves_backward(monkeypatch):
    import agenttrace.models as models

    wall_clock = {"value": 1_000.0}
    monotonic_clock = {"value": 10.0}
    monkeypatch.setattr(models.time, "time", lambda: wall_clock["value"])
    monkeypatch.setattr(models.time, "monotonic", lambda: monotonic_clock["value"])

    span = models.Span(name="work", start_time=1_000.0)
    wall_clock["value"] = 900.0
    monotonic_clock["value"] = 12.5
    span.end()

    assert span.start_time == 1_000.0
    assert span.end_time == 900.0
    assert span.duration == 2.5


def test_trace_duration_uses_monotonic_clock_when_wall_clock_moves_backward(monkeypatch):
    import agenttrace.models as models

    wall_clock = {"value": 1_000.0}
    monotonic_clock = {"value": 20.0}
    monkeypatch.setattr(models.time, "time", lambda: wall_clock["value"])
    monkeypatch.setattr(models.time, "monotonic", lambda: monotonic_clock["value"])

    trace = models.Trace(name="agent", start_time=1_000.0)
    wall_clock["value"] = 800.0
    monotonic_clock["value"] = 23.25
    trace.end()

    assert trace.start_time == 1_000.0
    assert trace.end_time == 800.0
    assert trace.duration == 3.25


def test_duration_is_none_until_span_or_trace_ends():
    from agenttrace.models import Span, Trace

    assert Span(name="active").duration is None
    assert Trace(name="active").duration is None



def test_sync_generator_is_traced_during_iteration():
    tracer = AgentTrace(auto_export=False)

    @tracer.trace_agent("sync-stream", task_id="stream-task")
    def generate():
        with tracer.span("first-item"):
            yield 1
        with tracer.span("second-item"):
            yield 2

    iterator = generate()
    assert tracer.last_trace is None
    assert list(iterator) == [1, 2]

    trace = tracer.last_trace
    assert trace is not None
    assert trace.name == "sync-stream"
    assert trace.metadata["task_id"] == "stream-task"
    assert trace.status == "ok"
    assert {span.name for span in trace.spans} == {"first-item", "second-item"}
    assert all(span.trace_id == trace.trace_id for span in trace.spans)


def test_sync_generator_close_finalizes_trace_and_underlying_generator():
    tracer = AgentTrace(auto_export=False)
    closed = []

    @tracer.trace_agent("sync-stream")
    def generate():
        try:
            with tracer.span("stream-item"):
                yield 1
                yield 2
        finally:
            closed.append(True)

    iterator = generate()
    assert next(iterator) == 1
    iterator.close()

    trace = tracer.last_trace
    assert closed == [True]
    assert trace is not None
    assert trace.status == "error"
    assert trace.error == "Generator closed before exhaustion"
    assert trace.spans[0].status == "error"


def test_async_generator_is_traced_during_iteration():
    tracer = AgentTrace(auto_export=False)

    @tracer.trace_agent("async-stream", task_id="async-stream-task")
    async def generate():
        with tracer.span("first-item"):
            yield 1
        await asyncio.sleep(0)
        with tracer.span("second-item"):
            yield 2

    async def collect():
        assert tracer.last_trace is None
        return [item async for item in generate()]

    assert asyncio.run(collect()) == [1, 2]
    trace = tracer.last_trace
    assert trace is not None
    assert trace.name == "async-stream"
    assert trace.metadata["task_id"] == "async-stream-task"
    assert trace.status == "ok"
    assert {span.name for span in trace.spans} == {"first-item", "second-item"}
    assert all(span.trace_id == trace.trace_id for span in trace.spans)


def test_async_generator_close_finalizes_trace_and_underlying_generator():
    tracer = AgentTrace(auto_export=False)
    closed = []

    @tracer.trace_agent("async-stream")
    async def generate():
        try:
            with tracer.span("stream-item"):
                yield 1
                await asyncio.sleep(0)
                yield 2
        finally:
            closed.append(True)

    async def consume_one_then_close():
        iterator = generate()
        assert await anext(iterator) == 1
        await iterator.aclose()

    asyncio.run(consume_one_then_close())

    trace = tracer.last_trace
    assert closed == [True]
    assert trace is not None
    assert trace.status == "error"
    assert trace.error == "Async generator closed before exhaustion"
    assert trace.spans[0].status == "error"



def test_sync_generator_does_not_leak_trace_context_to_consumer():
    tracer = AgentTrace(auto_export=False)

    @tracer.trace_agent("sync-stream")
    def generate():
        with tracer.span("stream-item"):
            yield 1

    iterator = generate()
    assert next(iterator) == 1

    outside = tracer.span("outside-generator")
    assert outside.trace_id is None
    assert outside.parent_id is None

    iterator.close()
    assert tracer.last_trace is not None


def test_async_generator_does_not_leak_trace_context_to_consumer():
    tracer = AgentTrace(auto_export=False)

    @tracer.trace_agent("async-stream")
    async def generate():
        with tracer.span("stream-item"):
            yield 1
            await asyncio.sleep(0)
            yield 2

    async def consume():
        iterator = generate()
        assert await anext(iterator) == 1

        outside = tracer.span("outside-generator")
        assert outside.trace_id is None
        assert outside.parent_id is None

        assert await anext(iterator) == 2
        with pytest.raises(StopAsyncIteration):
            await anext(iterator)

    asyncio.run(consume())
    assert tracer.last_trace is not None
    assert tracer.last_trace.status == "ok"


def test_async_generator_with_single_item_signals_completion():
    tracer = AgentTrace(auto_export=False)

    @tracer.trace_agent("single-item-stream")
    async def generate():
        with tracer.span("only-item"):
            yield "done"

    async def collect():
        return [item async for item in generate()]

    assert asyncio.run(collect()) == ["done"]
    assert tracer.last_trace is not None
    assert tracer.last_trace.status == "ok"



def test_sync_generator_preserves_send_values_and_isolates_context():
    tracer = AgentTrace(auto_export=False)

    @tracer.trace_agent("sync-handshake")
    def generate():
        with tracer.span("handshake"):
            received = yield "ready"
        yield received

    iterator = generate()
    assert next(iterator) == "ready"
    outside = tracer.span("consumer-operation")
    assert outside.trace_id is None
    assert iterator.send("payload") == "payload"
    with pytest.raises(StopIteration):
        next(iterator)

    assert tracer.last_trace is not None
    assert tracer.last_trace.status == "ok"
    assert tracer.last_trace.spans[0].name == "handshake"


def test_async_generator_preserves_asend_values_and_isolates_context():
    tracer = AgentTrace(auto_export=False)

    @tracer.trace_agent("async-handshake")
    async def generate():
        with tracer.span("handshake"):
            received = yield "ready"
        yield received

    async def consume():
        iterator = generate()
        assert await anext(iterator) == "ready"
        outside = tracer.span("consumer-operation")
        assert outside.trace_id is None
        assert await iterator.asend("payload") == "payload"
        with pytest.raises(StopAsyncIteration):
            await anext(iterator)

    asyncio.run(consume())
    assert tracer.last_trace is not None
    assert tracer.last_trace.status == "ok"
    assert tracer.last_trace.spans[0].name == "handshake"


def test_async_generator_forwards_athrow_to_source():
    tracer = AgentTrace(auto_export=False)

    @tracer.trace_agent("async-throw")
    async def generate():
        try:
            yield "first"
        except ValueError:
            yield "handled"

    async def consume():
        iterator = generate()
        assert await anext(iterator) == "first"
        assert await iterator.athrow(ValueError, "injected") == "handled"
        with pytest.raises(StopAsyncIteration):
            await anext(iterator)

    asyncio.run(consume())
    assert tracer.last_trace is not None
    assert tracer.last_trace.status == "ok"
