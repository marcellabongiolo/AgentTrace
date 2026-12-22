# OpenAI and Anthropic usage instrumentation (preview)

AgentTrace can wrap an individual synchronous or asynchronous provider SDK call and record provider-reported token counts. It does not monkey-patch SDK classes and does not store prompts or model responses.

## Non-streaming example

~~~python
from agenttrace import AgentTrace
from agenttrace.integrations import wrap_llm_call
from openai import OpenAI

tracer = AgentTrace(api_key="TRACEPILOT_INGESTION_KEY")
client = OpenAI()  # reads OPENAI_API_KEY from the process environment

create_completion = wrap_llm_call(
    tracer,
    client.chat.completions.create,
    provider="openai",
    model="gpt-4.1-mini",
    # Optional USD per 1M tokens; keep rates aligned with your provider contract.
    pricing={"input": 0.40, "output": 1.60},
)

@tracer.trace_agent("support-agent")
def run():
    return create_completion(
        model="gpt-4.1-mini",
        messages=[{"role": "user", "content": "Hello"}],
    )
~~~

For Anthropic, wrap client.messages.create with provider="anthropic". The wrapper supports normal synchronous and asynchronous callables. Install the provider SDK separately; AgentTrace does not add either provider as a mandatory dependency.

## Streaming example

Pass stream=True to the wrapped provider call. Consume the returned stream inside the traced agent function so the stream span is finalized before the outer trace is exported.

~~~python
@tracer.trace_agent("streaming-support-agent")
def run_streaming():
    stream = create_completion(
        model="gpt-4.1-mini",
        messages=[{"role": "user", "content": "Hello"}],
        stream=True,
        stream_options={"include_usage": True},
    )
    collected_text = []
    for chunk in stream:
        # Application code may use the content; AgentTrace does not record it.
        text = chunk.choices[0].delta.content
        if text:
            collected_text.append(text)
    return "".join(collected_text)
~~~

For OpenAI Chat Completions, request stream_options={"include_usage": True} to receive the final usage chunk. Without it, the provider may not emit token counts for the stream. If a stream is interrupted before that final chunk, usage may be unavailable.

For Anthropic, client.messages.create(..., stream=True) emits message events. AgentTrace combines input token usage from the message_start event with output token usage from the message_delta event. The same wrapper supports synchronous and asynchronous streaming calls. For an asynchronous client, await the wrapped call to obtain the async iterator, then consume it with async for.

The adapter currently targets the low-level create(..., stream=True) iterator interface. The higher-level provider context-manager helpers (such as client.messages.stream(...)) are not covered by this adapter.

## Recorded fields

- OpenAI: usage.prompt_tokens and usage.completion_tokens from a usage-bearing stream chunk or non-streaming response.
- Anthropic: usage.input_tokens and usage.output_tokens from a non-streaming response or the relevant stream events.
- Both: llm.total_tokens when both counts are present.
- Optional: llm.estimated_cost_usd, calculated from caller-supplied USD-per-million input/output rates.

Usage is recorded as span metrics. Provider name and model are stored in a small llm_usage event. Prompts, completions, streamed text, API keys and raw provider responses are not copied into telemetry by this adapter.

## Completion and limitations

- A stream span remains open while the stream is consumed and is finalized after normal exhaustion.
- Closing a stream before exhaustion closes the underlying provider stream and marks the span as an error: LLM stream closed before exhaustion.
- If the provider does not emit usage metadata, token metrics and cost estimates are omitted. Missing usage is not interpreted as zero.
- An interrupted stream may not provide complete usage. AgentTrace records usage only after normal stream exhaustion.
- Cost is an estimate based only on the prices you configure. It does not automatically track provider price changes, cached tokens, reasoning tokens, tool pricing or account-specific discounts.
- This is an explicit callable wrapper, not automatic global instrumentation. Keep provider credentials in environment variables or a secret manager.
