# Tracing synchronous and asynchronous generators

The **@trace_agent** decorator supports ordinary functions, coroutines, synchronous generators and asynchronous generators.

Generator bodies are lazy: creating a generator object does not start its trace. The trace starts when iteration first begins and is finalized when the generator reaches exhaustion, raises an exception, or is explicitly closed.

## Synchronous generator

~~~python
from agenttrace import AgentTrace

tracer = AgentTrace(auto_export=False)

@tracer.trace_agent("document-search")
def search_documents(query: str):
    documents = ["Agent tracing guide", "Python observability notes"]

    for index, title in enumerate(documents, start=1):
        with tracer.span("yield-document") as span:
            span.log_event(
                "tool_call",
                "Returned one matching document",
                query=query,
                result_index=index,
            )
            span.set_metric("result_index", index)
        yield title

for document in search_documents("tracing"):
    print(document)

trace = tracer.last_trace
assert trace is not None
print(trace.to_dict())
~~~

Each item is prepared inside a span, then yielded after that span closes. This measures preparation time without including time spent waiting for the consumer. The generator's trace context is kept separate from the consumer's context while the generator is suspended at yield.

## Asynchronous generator

~~~python
import asyncio

from agenttrace import AgentTrace

tracer = AgentTrace(auto_export=False)

@tracer.trace_agent("event-stream")
async def stream_events():
    for event_name in ("started", "retrieved", "completed"):
        await asyncio.sleep(0)
        with tracer.span("emit-event") as span:
            span.log_event("agent_event", event_name)
        yield event_name

async def main():
    async for event_name in stream_events():
        print(event_name)

    trace = tracer.last_trace
    assert trace is not None
    print(trace.to_dict())

asyncio.run(main())
~~~

Asynchronous iteration preserves asend() and athrow() behavior. The consumer can use aclose() to stop iteration and run the underlying generator's cleanup.

## Completion, errors and early closure

- Exhausting the generator finalizes the trace with status **ok**.
- An exception raised by the generator is recorded on the trace and re-raised to the caller.
- Explicitly closing a generator before exhaustion runs its cleanup and currently finalizes its trace with status **error**, using **Generator closed before exhaustion** (or **Async generator closed before exhaustion** for asynchronous generators).

For example, use close() or aclose() when a consumer intentionally stops early:

~~~python
iterator = search_documents("tracing")
try:
    first_result = next(iterator)
finally:
    iterator.close()
~~~

An early close is visible as an error so an incomplete execution is not mistaken for a successfully completed stream. Applications that intentionally consume only a prefix should account for this status when interpreting traces.

## Export behavior

The examples use auto_export=False so they run without an AgentTrace API. Remove that argument (or configure the SDK endpoint and API key) to export completed traces to the configured ingestion endpoint.

The SDK records only the events and metrics explicitly supplied by the application. It does not capture hidden model reasoning, prompts or generator output automatically.
