import asyncio

import pytest

from agenttrace import AgentTrace
from agenttrace.integrations import wrap_llm_call


class FailingSyncStream:
    def __init__(self):
        self.reads = 0
        self.closed = False

    def __iter__(self):
        return self

    def __next__(self):
        self.reads += 1
        if self.reads == 1:
            return {
                "choices": [{"delta": {"content": "not recorded"}}],
                "usage": None,
            }
        raise RuntimeError("sync stream interrupted")

    def close(self):
        self.closed = True


class FailingAsyncStream:
    def __init__(self):
        self.reads = 0
        self.closed = False

    def __aiter__(self):
        return self

    async def __anext__(self):
        self.reads += 1
        if self.reads == 1:
            return {
                "type": "content_block_delta",
                "delta": {"text": "not recorded"},
            }
        raise RuntimeError("async stream interrupted")

    async def aclose(self):
        self.closed = True


def test_sync_stream_failure_closes_provider_stream_and_marks_span_error():
    tracer = AgentTrace(auto_export=False)
    stream = FailingSyncStream()
    wrapped = wrap_llm_call(
        tracer,
        lambda **kwargs: stream,
        provider="openai",
    )

    @tracer.trace_agent("sync-stream-failure")
    def run():
        iterator = wrapped(stream=True)
        first = next(iterator)
        assert first["choices"]
        next(iterator)

    with pytest.raises(RuntimeError, match="sync stream interrupted"):
        run()

    assert stream.closed is True
    trace = tracer.last_trace
    assert trace is not None
    assert trace.status == "error"
    llm_span = next(span for span in trace.spans if span.name == "openai.llm")
    assert llm_span.status == "error"
    assert llm_span.error == "sync stream interrupted"
    assert "not recorded" not in str(trace.to_dict())


def test_async_stream_failure_closes_provider_stream_and_marks_span_error():
    tracer = AgentTrace(auto_export=False)
    stream = FailingAsyncStream()

    async def provider_call(**kwargs):
        return stream

    wrapped = wrap_llm_call(
        tracer,
        provider_call,
        provider="anthropic",
    )

    @tracer.trace_agent("async-stream-failure")
    async def run():
        iterator = await wrapped(stream=True)
        first = await iterator.__anext__()
        assert first["type"] == "content_block_delta"
        await iterator.__anext__()

    with pytest.raises(RuntimeError, match="async stream interrupted"):
        asyncio.run(run())

    assert stream.closed is True
    trace = tracer.last_trace
    assert trace is not None
    assert trace.status == "error"
    llm_span = next(span for span in trace.spans if span.name == "anthropic.llm")
    assert llm_span.status == "error"
    assert llm_span.error == "async stream interrupted"
    assert "not recorded" not in str(trace.to_dict())
