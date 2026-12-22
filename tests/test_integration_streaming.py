import asyncio

from agenttrace import AgentTrace
from agenttrace.integrations import wrap_llm_call


class SyncStream:
    def __init__(self, chunks):
        self.chunks = iter(chunks)
        self.closed = False

    def __iter__(self):
        return self

    def __next__(self):
        return next(self.chunks)

    def close(self):
        self.closed = True


class AsyncStream:
    def __init__(self, chunks):
        self.chunks = iter(chunks)
        self.closed = False

    def __aiter__(self):
        return self

    async def __anext__(self):
        try:
            return next(self.chunks)
        except StopIteration:
            raise StopAsyncIteration from None

    async def aclose(self):
        self.closed = True


def test_openai_sync_stream_records_final_usage_and_isolates_consumer_context():
    tracer = AgentTrace(auto_export=False)
    stream = SyncStream(
        [
            {
                "model": "gpt-test",
                "choices": [{"delta": {"content": "private streamed text"}}],
                "usage": None,
            },
            {
                "model": "gpt-test",
                "choices": [],
                "usage": {"prompt_tokens": 12, "completion_tokens": 5},
            },
        ]
    )
    wrapped = wrap_llm_call(
        tracer,
        lambda **kwargs: stream,
        provider="openai",
        pricing={"input": 2.0, "output": 8.0},
    )

    @tracer.trace_agent("sync-stream-agent")
    def run():
        iterator = wrapped(stream=True, stream_options={"include_usage": True})
        first = next(iterator)
        with tracer.span("consumer-work") as consumer_span:
            assert consumer_span.parent_id is None
        remaining = list(iterator)
        return [first, *remaining]

    chunks = run()
    assert len(chunks) == 2
    assert stream.closed is False

    trace = tracer.last_trace
    assert trace is not None
    spans = {span.name: span for span in trace.spans}
    llm_span = spans["openai.llm"]
    assert llm_span.status == "ok"
    assert llm_span.metrics["llm.input_tokens"] == 12
    assert llm_span.metrics["llm.output_tokens"] == 5
    assert llm_span.metrics["llm.total_tokens"] == 17
    assert llm_span.metrics["llm.estimated_cost_usd"] == 0.000064
    assert spans["consumer-work"].parent_id is None
    assert "private streamed text" not in str(trace.to_dict())


def test_sync_stream_close_marks_span_error_and_closes_provider_stream():
    tracer = AgentTrace(auto_export=False)
    stream = SyncStream([{"choices": [{"delta": {"content": "one"}}], "usage": None}])
    wrapped = wrap_llm_call(tracer, lambda **kwargs: stream, provider="openai")

    @tracer.trace_agent("sync-stream-close")
    def run():
        iterator = wrapped(stream=True)
        assert next(iterator)["choices"]
        iterator.close()

    run()

    assert stream.closed is True
    trace = tracer.last_trace
    assert trace is not None
    llm_span = next(span for span in trace.spans if span.name == "openai.llm")
    assert llm_span.status == "error"
    assert llm_span.error == "LLM stream closed before exhaustion"


def test_anthropic_async_stream_combines_usage_events_and_isolates_context():
    tracer = AgentTrace(auto_export=False)
    stream = AsyncStream(
        [
            {
                "type": "message_start",
                "message": {
                    "model": "claude-test",
                    "usage": {"input_tokens": 20, "output_tokens": 0},
                },
            },
            {
                "type": "content_block_delta",
                "delta": {"text": "private streamed text"},
            },
            {"type": "message_delta", "usage": {"output_tokens": 7}},
        ]
    )

    async def provider_call(**kwargs):
        assert kwargs["stream"] is True
        return stream

    wrapped = wrap_llm_call(
        tracer,
        provider_call,
        provider="anthropic",
        pricing={"input": 3.0, "output": 15.0},
    )

    @tracer.trace_agent("async-stream-agent")
    async def run():
        iterator = await wrapped(stream=True)
        first = await iterator.__anext__()
        with tracer.span("consumer-work") as consumer_span:
            assert consumer_span.parent_id is None
        remaining = [chunk async for chunk in iterator]
        return [first, *remaining]

    chunks = asyncio.run(run())
    assert len(chunks) == 3
    assert stream.closed is False

    trace = tracer.last_trace
    assert trace is not None
    spans = {span.name: span for span in trace.spans}
    llm_span = spans["anthropic.llm"]
    assert llm_span.status == "ok"
    assert llm_span.metrics["llm.input_tokens"] == 20
    assert llm_span.metrics["llm.output_tokens"] == 7
    assert llm_span.metrics["llm.total_tokens"] == 27
    assert llm_span.metrics["llm.estimated_cost_usd"] == 0.000165
    assert spans["consumer-work"].parent_id is None
    assert "private streamed text" not in str(trace.to_dict())


def test_async_stream_close_marks_span_error_and_closes_provider_stream():
    tracer = AgentTrace(auto_export=False)
    stream = AsyncStream([{"type": "content_block_delta", "delta": {"text": "one"}}])

    async def provider_call(**kwargs):
        return stream

    wrapped = wrap_llm_call(tracer, provider_call, provider="anthropic")

    @tracer.trace_agent("async-stream-close")
    async def run():
        iterator = await wrapped(stream=True)
        await iterator.__anext__()
        await iterator.aclose()

    asyncio.run(run())

    assert stream.closed is True
    trace = tracer.last_trace
    assert trace is not None
    llm_span = next(span for span in trace.spans if span.name == "anthropic.llm")
    assert llm_span.status == "error"
    assert llm_span.error == "LLM stream closed before exhaustion"



def test_sync_stream_can_be_closed_before_first_chunk():
    tracer = AgentTrace(auto_export=False)
    stream = SyncStream([{"choices": [{"delta": {"content": "unused"}}], "usage": None}])
    wrapped = wrap_llm_call(tracer, lambda **kwargs: stream, provider="openai")

    @tracer.trace_agent("sync-stream-close-before-first")
    def run():
        iterator = wrapped(stream=True)
        iterator.close()

    run()

    assert stream.closed is True
    trace = tracer.last_trace
    assert trace is not None
    llm_span = next(span for span in trace.spans if span.name == "openai.llm")
    assert llm_span.status == "error"
    assert llm_span.error == "LLM stream closed before exhaustion"


def test_async_stream_can_be_closed_before_first_chunk():
    tracer = AgentTrace(auto_export=False)
    stream = AsyncStream([{"type": "content_block_delta", "delta": {"text": "unused"}}])

    async def provider_call(**kwargs):
        return stream

    wrapped = wrap_llm_call(tracer, provider_call, provider="anthropic")

    @tracer.trace_agent("async-stream-close-before-first")
    async def run():
        iterator = await wrapped(stream=True)
        await iterator.aclose()

    asyncio.run(run())

    assert stream.closed is True
    trace = tracer.last_trace
    assert trace is not None
    llm_span = next(span for span in trace.spans if span.name == "anthropic.llm")
    assert llm_span.status == "error"
    assert llm_span.error == "LLM stream closed before exhaustion"
