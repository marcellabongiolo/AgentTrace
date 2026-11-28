from agenttrace.models import Span, Trace
from agenttrace.reliability import ReliabilitySummary, summarize_reliability


def test_empty_trace():
    assert summarize_reliability(Trace(name="agent")) == ReliabilitySummary(0, 0, 0)


def test_multiple_retries_and_timeout():
    span = Span(name="search")
    span.log_event("retry", "first retry")
    span.log_event("retry", "second retry")
    span.log_event("timeout", "deadline exceeded")
    assert summarize_reliability(
        Trace(name="agent", spans=[span])
    ) == ReliabilitySummary(2, 1, 1)


def test_tool_timeout_and_multiple_spans():
    first = Span(name="search")
    second = Span(name="fetch")
    first.log_event("tool_call", "private", outcome="timeout")
    second.log_event("retry", "private")
    result = summarize_reliability(Trace(name="agent", spans=[first, second]))
    assert result == ReliabilitySummary(1, 1, 2)
    assert "private" not in repr(result)


def test_no_inference_from_latency_or_error_text():
    span = Span(name="search", status="error", error="timeout")
    span.set_metric("duration", 1000)
    span.log_event("tool_call", "timeout", outcome="error")
    span.log_event("decision", "retry")
    assert summarize_reliability(
        Trace(name="agent", spans=[span])
    ) == ReliabilitySummary(0, 0, 0)
