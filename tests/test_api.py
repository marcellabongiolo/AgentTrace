from fastapi.testclient import TestClient
import pytest

from agenttrace.api import create_app


def trace_payload(trace_id: str = "trace-1") -> dict:
    return {
        "trace_id": trace_id,
        "name": "portfolio-agent",
        "start_time": 100.0,
        "end_time": 101.25,
        "duration": 1.25,
        "status": "ok",
        "error": None,
        "metadata": {"environment": "test"},
        "spans": [
            {
                "span_id": "span-1",
                "trace_id": trace_id,
                "parent_id": None,
                "name": "market-data",
                "start_time": 100.1,
                "end_time": 100.5,
                "duration": 0.4,
                "status": "ok",
                "error": None,
                "events": [
                    {
                        "event_type": "tool_call",
                        "message": "Fetched market data",
                        "timestamp": 100.2,
                        "attributes": {"source": "demo"},
                    }
                ],
                "metrics": {"tokens_used": 25},
            }
        ],
    }


def test_ingest_list_detail_and_stats(tmp_path):
    client = TestClient(create_app(tmp_path / "api.db", allow_anonymous=True))
    payload = trace_payload()

    response = client.post("/api/v1/traces", json=payload)
    assert response.status_code == 201
    assert response.json()["trace_id"] == "trace-1"

    listing = client.get("/api/v1/traces")
    assert listing.status_code == 200
    assert listing.json()[0]["name"] == "portfolio-agent"

    detail = client.get("/api/v1/traces/trace-1")
    assert detail.status_code == 200
    assert detail.json()["spans"][0]["events"][0]["event_type"] == "tool_call"

    stats = client.get("/api/v1/stats")
    assert stats.status_code == 200
    assert stats.json()["trace_count"] == 1
    assert stats.json()["span_count"] == 1


def test_missing_trace_returns_404(tmp_path):
    client = TestClient(create_app(tmp_path / "api.db", allow_anonymous=True))
    assert client.get("/api/v1/traces/does-not-exist").status_code == 404


def test_api_key_protects_telemetry_routes(tmp_path):
    client = TestClient(create_app(tmp_path / "secure.db", api_key="secret-key"))
    assert client.get("/api/v1/traces").status_code == 401
    headers = {"Authorization": "Bearer secret-key"}
    assert client.post("/api/v1/traces", json=trace_payload(), headers=headers).status_code == 201
    assert client.get("/api/v1/stats", headers=headers).status_code == 200
    assert client.get("/health").status_code == 200


def test_unconfigured_api_fails_closed(tmp_path):
    client = TestClient(create_app(tmp_path / "closed.db", api_key=None, project_keys={}))
    assert client.get("/api/v1/traces").status_code == 503
    assert client.get("/health").status_code == 200


def test_project_keys_isolate_reads_and_writes(tmp_path):
    client = TestClient(
        create_app(
            tmp_path / "projects.db",
            project_keys={"customer-a": "key-a", "customer-b": "key-b"},
        )
    )
    a = {"Authorization": "Bearer key-a"}
    b = {"Authorization": "Bearer key-b"}

    assert client.post("/api/v1/traces", json=trace_payload(), headers=a).status_code == 201
    assert client.get("/api/v1/traces", headers=b).json() == []
    assert client.get("/api/v1/traces/trace-1", headers=b).status_code == 404
    assert client.get("/api/v1/traces", headers=a).json()[0]["trace_id"] == "trace-1"
    assert client.get("/api/v1/stats", headers=b).json()["trace_count"] == 0


def test_trace_id_cannot_be_reassigned_to_another_project(tmp_path):
    client = TestClient(
        create_app(
            tmp_path / "collision.db",
            project_keys={"customer-a": "key-a", "customer-b": "key-b"},
        )
    )
    payload = trace_payload("shared-id")
    assert client.post(
        "/api/v1/traces", json=payload, headers={"Authorization": "Bearer key-a"}
    ).status_code == 201
    conflict = client.post(
        "/api/v1/traces", json=payload, headers={"Authorization": "Bearer key-b"}
    )
    assert conflict.status_code == 409


def test_invalid_project_key_configuration_fails_fast(tmp_path):
    with pytest.raises(ValueError):
        create_app(tmp_path / "invalid.db", project_keys={"": "key"})


def test_cors_only_allows_configured_dashboard_origin(tmp_path, monkeypatch):
    monkeypatch.setenv("AGENTTRACE_CORS_ORIGINS", "https://dashboard.example.com")
    client = TestClient(
        create_app(tmp_path / "cors.db", api_key="test-secret")
    )
    allowed = client.options(
        "/api/v1/traces",
        headers={
            "Origin": "https://dashboard.example.com",
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "authorization",
        },
    )
    assert allowed.status_code == 200
    assert allowed.headers["access-control-allow-origin"] == "https://dashboard.example.com"

    blocked = client.options(
        "/api/v1/traces",
        headers={
            "Origin": "https://untrusted.example.com",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert "access-control-allow-origin" not in blocked.headers



def test_ingestion_redacts_secrets_before_persisting_trace(tmp_path):
    client = TestClient(create_app(tmp_path / "redaction.db", allow_anonymous=True))
    payload = trace_payload("redacted-trace")
    payload["metadata"].update(
        {
            "api_key": "metadata-secret",
            "environment": "test",
        }
    )
    payload["spans"][0]["error"] = "Provider failed: Bearer bearer-secret-value"
    payload["spans"][0]["events"][0]["message"] = (
        "Request used sk-proj-1234567890abcdefghijkl"
    )
    payload["spans"][0]["events"][0]["attributes"].update(
        {"password": "event-password", "region": "us-east"}
    )
    payload["spans"][0]["metrics"]["llm.input_tokens"] = 42

    response = client.post("/api/v1/traces", json=payload)
    assert response.status_code == 201

    stored = client.get("/api/v1/traces/redacted-trace").json()
    assert stored["metadata"]["api_key"] == "[REDACTED]"
    assert stored["metadata"]["environment"] == "test"
    assert stored["spans"][0]["error"] == "Provider failed: [REDACTED]"
    assert stored["spans"][0]["events"][0]["message"] == (
        "Request used [REDACTED]"
    )
    assert stored["spans"][0]["events"][0]["attributes"]["password"] == "[REDACTED]"
    assert stored["spans"][0]["events"][0]["attributes"]["region"] == "us-east"
    assert stored["spans"][0]["metrics"]["llm.input_tokens"] == 42


def test_api_accepts_custom_redaction_patterns(tmp_path):
    client = TestClient(
        create_app(
            tmp_path / "custom-redaction.db",
            allow_anonymous=True,
            redaction_patterns=[r"customer-[A-Z]{6}"],
        )
    )
    payload = trace_payload("custom-redaction")
    payload["metadata"]["customer_reference"] = "customer-ABCDEF"

    assert client.post("/api/v1/traces", json=payload).status_code == 201
    stored = client.get("/api/v1/traces/custom-redaction").json()
    assert stored["metadata"]["customer_reference"] == "[REDACTED]"


def test_user_auth_api_login_lists_memberships_and_revokes_session(tmp_path):
    from agenttrace.tenant_auth import hash_password

    app = create_app(tmp_path / "user-auth-api.db", allow_anonymous=True)
    repository = app.state.tenant_repository
    organization = repository.create_organization("Acme", "acme")
    user = repository.create_user(
        "owner@example.test",
        password_hash=hash_password("correct horse battery staple"),
    )
    connection = app.state.store._connect()
    try:
        with connection:
            connection.execute(
                "UPDATE users SET status = 'active' WHERE id = ?", (user["id"],)
            )
    finally:
        connection.close()
    repository.add_member(organization["id"], user["id"], role="owner", status="active")

    client = TestClient(app)
    invalid = client.post(
        "/api/v1/auth/login",
        json={"email": "owner@example.test", "password": "wrong password"},
    )
    assert invalid.status_code == 401

    login = client.post(
        "/api/v1/auth/login",
        json={
            "email": "OWNER@example.test",
            "password": "correct horse battery staple",
        },
    )
    assert login.status_code == 200
    assert login.headers["cache-control"] == "no-store"
    body = login.json()
    assert body["user"]["id"] == user["id"]
    assert "password_hash" not in body["user"]
    token = body["session_token"]
    headers = {"X-AgentTrace-Session": token}

    current = client.get("/api/v1/auth/me", headers=headers)
    assert current.status_code == 200
    assert current.headers["cache-control"] == "no-store"
    assert current.json()["organizations"] == [
        {
            "id": organization["id"],
            "name": "Acme",
            "slug": "acme",
            "role": "owner",
        }
    ]

    logout = client.post("/api/v1/auth/logout", headers=headers)
    assert logout.json() == {"ok": True}
    assert logout.headers["cache-control"] == "no-store"
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 401


def test_user_auth_api_rejects_pending_accounts(tmp_path):
    from agenttrace.tenant_auth import hash_password

    app = create_app(tmp_path / "pending-user.db", allow_anonymous=True)
    app.state.tenant_repository.create_user(
        "pending@example.test",
        password_hash=hash_password("correct horse battery staple"),
    )
    client = TestClient(app)
    response = client.post(
        "/api/v1/auth/login",
        json={
            "email": "pending@example.test",
            "password": "correct horse battery staple",
        },
    )
    assert response.status_code == 401
