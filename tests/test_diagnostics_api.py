from fastapi.testclient import TestClient

from agenttrace.api import create_app
from agenttrace.models import Span, Trace


def test_diagnostics_auth_and_empty(tmp_path):
    client = TestClient(create_app(tmp_path / "db.sqlite", api_key="secret"))
    assert client.get("/api/v1/diagnostics").status_code == 401
    headers = {"Authorization": "Bearer secret"}
    response = client.get("/api/v1/diagnostics", headers=headers)
    assert response.json() == {"sample_size": 0, "traces": [], "clusters": []}
    assert client.get("/api/v1/diagnostics?limit=201", headers=headers).status_code == 422


def test_diagnostics_report(tmp_path):
    client = TestClient(create_app(tmp_path / "db.sqlite", api_key="secret"))
    headers = {"Authorization": "Bearer secret"}
    for start, state in [(1, "ok"), (10, "error")]:
        span = Span(name="search", start_time=start, end_time=start + 1, status=state)
        if state == "error":
            span.log_event("tool_call", "private content", outcome="timeout")
            span.log_event("context", "private content", truncated=True)
            span.log_event("retry", "private content")
        trace = Trace(name="agent", start_time=start, end_time=start + 2,
                      status=state, spans=[span], metadata={"task_id": "demo"})
        assert client.post("/api/v1/traces", json=trace.to_dict(), headers=headers).status_code == 201
    response = client.get("/api/v1/diagnostics", headers=headers)
    assert response.status_code == 200
    report = response.json()
    assert report["sample_size"] == 2
    failed = next(item for item in report["traces"] if item["comparison"])
    assert failed["comparison"]["divergence"]["reason"] == "status_mismatch"
    assert failed["tool_findings"][0]["reason"] == "tool_timeout"
    assert failed["context_findings"][0]["reason"] == "context_truncated"
    assert failed["reliability"]["retry_events"] == 1
    assert report["clusters"][0]["count"] == 1
    assert "private content" not in response.text
    assert client.get("/api/v1/diagnostics?limit=1", headers=headers).json()["sample_size"] == 1
