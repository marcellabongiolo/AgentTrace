from __future__ import annotations

import inspect
import math
from contextvars import copy_context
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


def _capture_stream_usage(state: dict[str, Any], chunk: Any, provider: str) -> None:
    model_source = chunk
    usage = _read(chunk, "usage")

    if provider == "anthropic":
        event_type = _read(chunk, "type")
        if event_type == "message_start":
            model_source = _read(chunk, "message")
            usage = _read(model_source, "usage")
        elif event_type == "message_delta":
            usage = _read(chunk, "usage")

    model = _read(model_source, "model")
    if model:
        state["model"] = model

    if provider == "anthropic":
        input_tokens = _token_count(usage, "input_tokens")
        output_tokens = _token_count(usage, "output_tokens")
    else:
        input_tokens = _token_count(usage, "prompt_tokens", "input_tokens")
        output_tokens = _token_count(usage, "completion_tokens", "output_tokens")

    if input_tokens is not None:
        state["input_tokens"] = input_tokens
    if output_tokens is not None:
        state["output_tokens"] = output_tokens


def _finish_stream_usage(
    span: Any,
    state: dict[str, Any],
    provider: str,
    requested_model: str | None,
    pricing: Mapping[str, float] | None,
) -> None:
    if "input_tokens" not in state and "output_tokens" not in state:
        return

    if provider == "anthropic":
        usage = {
            "input_tokens": state.get("input_tokens"),
            "output_tokens": state.get("output_tokens"),
        }
    else:
        usage = {
            "prompt_tokens": state.get("input_tokens"),
            "completion_tokens": state.get("output_tokens"),
        }

    _record_usage(
        span,
        {"model": state.get("model") or requested_model, "usage": usage},
        provider,
        requested_model,
        pricing,
    )


def _close_sync_stream(stream: Any) -> None:
    close = getattr(stream, "close", None)
    if callable(close):
        try:
            close()
        except BaseException:
            pass


async def _close_async_stream(stream: Any) -> None:
    close = getattr(stream, "aclose", None)
    if callable(close):
        try:
            await close()
        except BaseException:
            pass


def _start_sync_stream(
    tracer: AgentTrace,
    call: Callable[..., Any],
    args: tuple[Any, ...],
    kwargs: dict[str, Any],
    span_name: str,
    provider: str,
    model: str | None,
    pricing: Mapping[str, float] | None,
) -> Any:
    # Keep the stream span and its ContextVars in a private context between
    # next() calls, so consumer code never inherits the stream as its parent.
    context = copy_context()

    def start() -> tuple[Any, Any, Any]:
        span = tracer.span(span_name)
        span.__enter__()
        try:
            response = call(*args, **kwargs)
            iterator = iter(response)
        except BaseException as exc:
            span.__exit__(type(exc), exc, exc.__traceback__)
            raise
        return span, response, iterator

    span, response, iterator = context.run(start)
    usage_state: dict[str, Any] = {}

    def stream_wrapper():
        completed = False
        try:
            while True:
                try:
                    chunk = context.run(next, iterator)
                except StopIteration:
                    _finish_stream_usage(span, usage_state, provider, model, pricing)
                    context.run(span.__exit__, None, None, None)
                    completed = True
                    return

                _capture_stream_usage(usage_state, chunk, provider)
                yield chunk
        except GeneratorExit:
            _close_sync_stream(response)
            error = RuntimeError("LLM stream closed before exhaustion")
            context.run(span.__exit__, type(error), error, error.__traceback__)
            completed = True
            raise
        except BaseException as exc:
            _close_sync_stream(response)
            context.run(span.__exit__, type(exc), exc, exc.__traceback__)
            completed = True
            raise
        finally:
            if not completed:
                _close_sync_stream(response)
                error = RuntimeError("LLM stream closed before exhaustion")
                context.run(span.__exit__, type(error), error, error.__traceback__)

    return stream_wrapper()


async def _start_async_stream(
    tracer: AgentTrace,
    call: Callable[..., Any],
    args: tuple[Any, ...],
    kwargs: dict[str, Any],
    span_name: str,
    provider: str,
    model: str | None,
    pricing: Mapping[str, float] | None,
) -> Any:
    trace = tracer._current_trace.get()
    base_stack = tracer._span_stack.get()
    span = tracer.span(span_name)
    span.__enter__()

    try:
        response = await call(*args, **kwargs)
        iterator = response.__aiter__()
        active_stack = tracer._span_stack.get()
    except BaseException as exc:
        span.__exit__(type(exc), exc, exc.__traceback__)
        raise
    finally:
        # The span stays active in active_stack, not in the caller's context.
        tracer._span_stack.set(base_stack)

    usage_state: dict[str, Any] = {}

    async def stream_wrapper():
        current_stack = active_stack
        completed = False
        try:
            while True:
                trace_token = tracer._current_trace.set(trace)
                stack_token = tracer._span_stack.set(current_stack)
                try:
                    try:
                        chunk = await iterator.__anext__()
                        _capture_stream_usage(usage_state, chunk, provider)
                        current_stack = tracer._span_stack.get()
                    except StopAsyncIteration:
                        _finish_stream_usage(span, usage_state, provider, model, pricing)
                        span.__exit__(None, None, None)
                        completed = True
                        return
                    except BaseException as exc:
                        await _close_async_stream(response)
                        span.__exit__(type(exc), exc, exc.__traceback__)
                        completed = True
                        raise
                finally:
                    tracer._span_stack.reset(stack_token)
                    tracer._current_trace.reset(trace_token)

                yield chunk
        finally:
            if not completed:
                trace_token = tracer._current_trace.set(trace)
                stack_token = tracer._span_stack.set(current_stack)
                try:
                    await _close_async_stream(response)
                    error = RuntimeError("LLM stream closed before exhaustion")
                    span.__exit__(type(error), error, error.__traceback__)
                finally:
                    tracer._span_stack.reset(stack_token)
                    tracer._current_trace.reset(trace_token)

    return stream_wrapper()


def wrap_llm_call(
    tracer: AgentTrace,
    call: F,
    *,
    provider: str,
    model: str | None = None,
    pricing: Mapping[str, float] | None = None,
) -> F:
    """Wrap a provider call and record reported token usage.

    Pricing is optional and expressed in USD per million input/output tokens.
    The wrapper is explicit and local to the callable supplied by the caller:
    it does not monkey-patch provider SDK classes or capture prompts/responses.

    Pass stream=True to wrap the provider's synchronous or asynchronous stream.
    Streaming usage is recorded only when the provider emits usage metadata.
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
            if kwargs.get("stream") is True:
                return await _start_async_stream(
                    tracer,
                    call,
                    args,
                    kwargs,
                    span_name,
                    provider_name,
                    model,
                    normalized_pricing,
                )
            with tracer.span(span_name) as span:
                response = await call(*args, **kwargs)
                _record_usage(span, response, provider_name, model, normalized_pricing)
                return response
        return cast(F, async_wrapped)

    @wraps(call)
    def wrapped(*args: Any, **kwargs: Any) -> Any:
        if kwargs.get("stream") is True:
            return _start_sync_stream(
                tracer,
                call,
                args,
                kwargs,
                span_name,
                provider_name,
                model,
                normalized_pricing,
            )
        with tracer.span(span_name) as span:
            response = call(*args, **kwargs)
            _record_usage(span, response, provider_name, model, normalized_pricing)
            return response

    return cast(F, wrapped)
