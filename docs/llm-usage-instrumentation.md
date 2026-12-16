# OpenAI and Anthropic usage instrumentation (preview)

TracePilot can wrap an individual synchronous or asynchronous provider SDK call and record provider-reported token counts. It does not monkey-patch SDK classes and does not store prompts or model responses.

## Example

```python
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
```

For Anthropic, wrap `client.messages.create` with `provider="anthropic"`. The wrapper supports normal synchronous and asynchronous callables. Install the provider SDK separately; AgentTrace does not add either provider as a mandatory dependency.

## Recorded fields

- OpenAI: `usage.prompt_tokens` and `usage.completion_tokens` (or compatible input/output names).
- Anthropic: `usage.input_tokens` and `usage.output_tokens`.
- Both: `llm.total_tokens` when both counts are present.
- Optional: `llm.estimated_cost_usd`, calculated from caller-supplied USD-per-million input/output rates.

Usage is recorded as span metrics. Provider name and model are stored in a small `llm_usage` event. Prompts, completions, API keys and raw provider responses are not copied into telemetry by this adapter.

## Limitations

- Streaming responses are not supported by this adapter yet; do not use it with `stream=True`.
- Cost is an estimate based only on the prices you configure. It does not automatically track provider price changes, cached tokens, reasoning tokens, tool pricing or account-specific discounts.
- Provider usage metadata can be absent; in that case no token metrics are recorded.
- This is an explicit callable wrapper, not automatic global instrumentation. Keep provider credentials in environment variables or a secret manager.
