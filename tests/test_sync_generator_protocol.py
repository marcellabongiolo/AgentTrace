import pytest

from agenttrace import AgentTrace


def test_sync_generator_forwards_throw_to_source():
    tracer = AgentTrace(auto_export=False)

    @tracer.trace_agent("sync-throw")
    def generate():
        try:
            yield "first"
        except ValueError:
            yield "handled"

    iterator = generate()
    assert next(iterator) == "first"
    assert iterator.throw(ValueError("injected")) == "handled"

    with pytest.raises(StopIteration):
        next(iterator)

    trace = tracer.last_trace
    assert trace is not None
    assert trace.status == "ok"
    assert trace.error is None


def test_sync_generator_throw_reraises_unhandled_exception_and_records_error():
    tracer = AgentTrace(auto_export=False)

    @tracer.trace_agent("sync-throw-error")
    def generate():
        yield "first"
        yield "second"

    iterator = generate()
    assert next(iterator) == "first"

    with pytest.raises(ValueError, match="injected failure"):
        iterator.throw(ValueError("injected failure"))

    trace = tracer.last_trace
    assert trace is not None
    assert trace.name == "sync-throw-error"
    assert trace.status == "error"
    assert trace.error == "injected failure"


def test_empty_sync_generator_finalizes_trace_on_first_iteration():
    tracer = AgentTrace(auto_export=False)

    @tracer.trace_agent("empty-sync-generator")
    def generate():
        if False:
            yield "unreachable"

    iterator = generate()
    assert tracer.last_trace is None
    assert list(iterator) == []

    trace = tracer.last_trace
    assert trace is not None
    assert trace.name == "empty-sync-generator"
    assert trace.status == "ok"
    assert trace.spans == []
