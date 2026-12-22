import asyncio

import pytest

from agenttrace import AgentTrace
from agenttrace.integrations import wrap_llm_call


def test_openai_usage_is_attached_to_active_trace_without_content_capture():
    tracer = AgentTrace(auto_export=False)
    response = {
        "model": "gpt-test",
        "usage": {"prompt_tokens": 120, "completion_tokens": 30},
    }
    wrapped = wrap_llm_call(
        tracer,
        lambda **kwargs: response,
        provider="openai",
        pricing={"input": 2.0, "output": 8.0},
    )

    @tracer.trace_agent("agent")
    def run():
        return wrapped(messages=[{"role": "user", "content": "secret prompt"}])

    assert run() is response
    span = tracer.last_trace.spans[0]
    assert span.metrics["llm.input_tokens"] == 120
    assert span.metrics["llm.output_tokens"] == 30
    assert span.metrics["llm.total_tokens"] == 150
    assert span.metrics["llm.estimated_cost_usd"] == pytest.approx(0.00048)
    assert span.events[0].event_type == "llm_usage"
    assert "secret prompt" not in str(tracer.last_trace.to_dict())


def test_anthropic_async_usage_is_recorded():
    tracer = AgentTrace(auto_export=False)

    async def provider_call():
        return {
            "model": "claude-test",
            "usage": {"input_tokens": 50, "output_tokens": 10},
        }

    wrapped = wrap_llm_call(tracer, provider_call, provider="anthropic")

    @tracer.trace_agent("async-agent")
    async def run():
        return await wrapped()

    asyncio.run(run())
    span = tracer.last_trace.spans[0]
    assert span.metrics["llm.input_tokens"] == 50
    assert span.metrics["llm.output_tokens"] == 10
    assert "llm.estimated_cost_usd" not in span.metrics


def test_provider_error_is_reraised_and_span_marked_failed():
    tracer = AgentTrace(auto_export=False)

    def fail():
        raise RuntimeError("provider unavailable")

    wrapped = wrap_llm_call(tracer, fail, provider="openai")

    @tracer.trace_agent("agent")
    def run():
        return wrapped()

    with pytest.raises(RuntimeError, match="provider unavailable"):
        run()
    assert tracer.last_trace.spans[0].status == "error"


def test_invalid_provider_or_pricing_is_rejected():
    tracer = AgentTrace(auto_export=False)
    with pytest.raises(ValueError):
        wrap_llm_call(tracer, lambda: None, provider="other")
    with pytest.raises(ValueError):
        wrap_llm_call(
            tracer, lambda: None, provider="openai", pricing={"input": 1}
        )
    with pytest.raises(ValueError):
        wrap_llm_call(
            tracer,
            lambda: None,
            provider="openai",
            pricing={"input": -1, "output": 1},
        )


@pytest.mark.parametrize("rate", [float("nan"), float("inf"), float("-inf")])
def test_non_finite_pricing_is_rejected(rate):
    tracer = AgentTrace(auto_export=False)
    with pytest.raises(ValueError, match="finite, non-negative"):
        wrap_llm_call(
            tracer,
            lambda: None,
            provider="openai",
            pricing={"input": rate, "output": 1},
        )


def test_pricing_is_copied_when_wrapper_is_created():
    tracer = AgentTrace(auto_export=False)
    pricing = {"input": 2.0, "output": 8.0}
    wrapped = wrap_llm_call(
        tracer,
        lambda: {"model": "gpt-test", "usage": {"prompt_tokens": 1, "completion_tokens": 1}},
        provider="openai",
        pricing=pricing,
    )
    pricing["input"] = float("nan")

    @tracer.trace_agent("agent")
    def run():
        wrapped()

    run()
    assert tracer.last_trace.spans[0].metrics["llm.estimated_cost_usd"] == pytest.approx(
        0.00001
    )
