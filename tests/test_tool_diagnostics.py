import pytest

from agenttrace.models import Span, Trace
from agenttrace.tool_diagnostics import diagnose_tool_calls


@pytest.mark.parametrize("attrs,expected", [
    ({"outcome": "error"}, "tool_error"),
    ({"outcome": "timeout"}, "tool_timeout"),
    ({"output_valid": False}, "unexpected_output"),
    ({"expects_nonempty": True, "result_count": 0}, "empty_output"),
    ({"result_count": 0}, None),
    ({"expects_nonempty": True, "result_count": False}, None),
    ({"outcome": "ok", "result_count": 2}, None),
    ({}, None),
])
def test_tool_outcomes(attrs, expected):
    span = Span(name="search")
    span.log_event("tool_call", "private payload", **attrs)
    result = diagnose_tool_calls(Trace(name="agent", spans=[span]))
    assert [item.reason for item in result] == ([expected] if expected else [])
    if result:
        assert result[0].span_id == span.span_id
        assert result[0].event_index == 0
        assert "private payload" not in repr(result)


def test_non_tool_events_are_ignored():
    span = Span(name="search")
    span.log_event("decision", "not a tool", outcome="error")
    assert diagnose_tool_calls(Trace(name="agent", spans=[span])) == []
