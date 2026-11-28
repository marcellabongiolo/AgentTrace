import pytest

from agenttrace.context_diagnostics import diagnose_context
from agenttrace.models import Span, Trace


@pytest.mark.parametrize("kind,attrs,reasons", [
    ("context", {"truncated": True}, ["context_truncated"]),
    ("context", {"required_context_present": False}, ["required_context_missing"]),
    ("context", {"truncated": True, "required_context_present": False},
     ["context_truncated", "required_context_missing"]),
    ("retrieval", {"matches_expected_document": False}, ["retrieval_mismatch"]),
    ("retrieval", {"matches_expected_document": True}, []),
    ("context", {"truncated": False}, []),
    ("context", {"truncated": 1}, []),
    ("context", {}, []),
    ("decision", {"truncated": True}, []),
])
def test_context_evidence(kind, attrs, reasons):
    span = Span(name="retrieve")
    span.log_event("decision", "start")
    span.log_event(kind, "private document", **attrs)
    result = diagnose_context(Trace(name="agent", spans=[span]))
    assert [item.reason for item in result] == reasons
    for item in result:
        assert item.span_id == span.span_id
        assert item.event_index == 1
        assert "private document" not in repr(item)


def test_no_telemetry():
    assert diagnose_context(Trace(name="agent")) == []
