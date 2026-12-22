from __future__ import annotations

import inspect
import math
from functools import wraps
from typing import Any, Callable, Mapping, TypeVar, cast

from .sdk import AgentTrace

F = TypeVar("F", bound=Callable[..., Any])


def _read(value: Any, key: str) -> Any:
    if isinstance(value, Mapping):
        return value.get(key)
    return getattr(value, key, None)


def _token_count(usage: Any, *keys: str) -> int | None:
    for key in keys:
        value = _read(usage, key)
        if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
            return value
    return None


def _record_usage(
    span: Any,
    response: Any,
    provider: str,
    requested_model: str | None,
    pricing: Mapping[str, float] | None,
) -> None:
    usage = _read(response, "usage")
    if usage is None:
        return

    if provider == "anthropic":
        input_tokens = _token_count(usage, "input_tokens")
        output_tokens = _token_count(usage, "output_tokens")
    else:
        input_tokens = _token_count(usage, "prompt_tokens", "input_tokens")
        output_tokens = _token_count(usage, "completion_tokens", "output_tokens")

    model = _read(response, "model") or requested_model
    if input_tokens is not None:
        span.set_metric("llm.input_tokens", input_tokens)
    if output_tokens is not None:
        span.set_metric("llm.output_tokens", output_tokens)
    if input_tokens is not None and output_tokens is not None:
        span.set_metric("llm.total_tokens", input_tokens + output_tokens)

    span.log_event(
        "llm_usage",
        "LLM provider usage metadata captured",
        provider=provider,
        model=model,
    )

    if pricing is not None and input_tokens is not None and output_tokens is not None:
        input_rate = pricing.get("input")
        output_rate = pricing.get("output")
        if input_rate is None or output_rate is None or input_rate < 0 or output_rate < 0:
            raise ValueError("pricing must contain non-negative input and output rates")
        cost = (input_tokens * input_rate + output_tokens * output_rate) / 1_000_000
        span.set_metric("llm.estimated_cost_usd", round(cost, 10))


def wrap_llm_call(
    tracer: AgentTrace,
    call: F,
    *,
    provider: str,
    model: str | None = None,
    pricing: Mapping[str, float] | None = None,
) -> F:
    """Wrap one SDK call and record provider-reported token usage.

    Pricing is optional and expressed in USD per million input/output tokens.
    The wrapper is explicit and local to the callable supplied by the caller:
    it does not monkey-patch provider SDK classes or capture prompts/responses.
    Streaming calls are not supported by this first adapter.
    """
    provider_name = provider.strip().lower()
    if provider_name not in {"openai", "anthropic"}:
        raise ValueError("provider must be 'openai' or 'anthropic'")
    normalized_pricing: dict[str, float] | None = None
    if pricing is not None:
        normalized_pricing = {}
        for key in ("input", "output"):
            value = pricing.get(key)
            if not isinstance(value, (int, float)) or isinstance(value, bool):
                raise ValueError(
                    "pricing must contain finite, non-negative input and output rates"
                )
            try:
                rate = float(value)
            except (OverflowError, TypeError, ValueError) as exc:
                raise ValueError(
                    "pricing must contain finite, non-negative input and output rates"
                ) from exc
            if not math.isfinite(rate) or rate < 0:
                raise ValueError(
                    "pricing must contain finite, non-negative input and output rates"
                )
            normalized_pricing[key] = rate

    span_name = f"{provider_name}.{model or 'llm'}"

    if inspect.iscoroutinefunction(call):
        @wraps(call)
        async def async_wrapped(*args: Any, **kwargs: Any) -> Any:
            with tracer.span(span_name) as span:
                response = await call(*args, **kwargs)
                _record_usage(span, response, provider_name, model, normalized_pricing)
                return response
        return cast(F, async_wrapped)

    @wraps(call)
    def wrapped(*args: Any, **kwargs: Any) -> Any:
        with tracer.span(span_name) as span:
            response = call(*args, **kwargs)
            _record_usage(span, response, provider_name, model, normalized_pricing)
            return response

    return cast(F, wrapped)
