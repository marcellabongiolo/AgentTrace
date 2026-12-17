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


def _create_tenant_reader(app, email: str, role: str = "member"):
    from agenttrace.tenant_auth import hash_password

    repository = app.state.tenant_repository
    organization = repository.create_organization(f"Org {email}", email.split("@")[0])
    project = repository.create_project(
        organization["id"], "Production", "production"
    )
    user = repository.create_user(
        email, password_hash=hash_password("correct horse battery staple")
    )
    connection = app.state.store._connect()
    try:
        with connection:
            connection.execute(
                "UPDATE users SET status = 'active' WHERE id = ?", (user["id"],)
            )
    finally:
        connection.close()
    repository.add_member(organization["id"], user["id"], role=role, status="active")
    return organization, project, user


def _tenant_session(client, email: str) -> dict[str, str]:
    response = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "correct horse battery staple"},
    )
    assert response.status_code == 200
    return {"X-AgentTrace-Session": response.json()["session_token"]}


def test_tenant_telemetry_api_requires_session_and_active_membership(tmp_path):
    app = create_app(tmp_path / "tenant-read-api.db", allow_anonymous=True)
    org, project, _ = _create_tenant_reader(app, "member@example.test", "viewer")
    app.state.tenant_telemetry.save_trace(
        org["id"],
        project["id"],
        {
            "trace_id": "tenant-trace",
            "name": "tenant-agent",
            "start_time": 1.0,
            "end_time": 2.0,
            "duration": 1.0,
            "status": "ok",
            "error": None,
            "spans": [],
        },
    )
    client = TestClient(app)
    base = f"/api/v1/organizations/{org['id']}/projects/{project['id']}"

    assert client.get(f"{base}/traces").status_code == 401
    headers = _tenant_session(client, "member@example.test")
    listing = client.get(f"{base}/traces", headers=headers)
    assert listing.status_code == 200
    assert listing.json()[0]["trace_id"] == "tenant-trace"
    detail = client.get(f"{base}/traces/tenant-trace", headers=headers)
    assert detail.status_code == 200
    assert detail.json()["name"] == "tenant-agent"
    stats = client.get(f"{base}/stats", headers=headers)
    assert stats.status_code == 200
    assert stats.json()["trace_count"] == 1


def test_tenant_telemetry_api_blocks_cross_organization_access(tmp_path):
    app = create_app(tmp_path / "tenant-cross-org-api.db", allow_anonymous=True)
    org_a, project_a, _ = _create_tenant_reader(app, "a@example.test")
    org_b, project_b, _ = _create_tenant_reader(app, "b@example.test")
    client = TestClient(app)
    headers = _tenant_session(client, "a@example.test")

    own = client.get(
        f"/api/v1/organizations/{org_a['id']}/projects/{project_a['id']}/traces",
        headers=headers,
    )
    foreign_org = client.get(
        f"/api/v1/organizations/{org_b['id']}/projects/{project_b['id']}/traces",
        headers=headers,
    )
    mismatched_project = client.get(
        f"/api/v1/organizations/{org_a['id']}/projects/{project_b['id']}/traces",
        headers=headers,
    )

    assert own.status_code == 200
    assert foreign_org.status_code == 403
    assert mismatched_project.status_code == 404


def test_tenant_telemetry_api_rejects_inactive_membership(tmp_path):
    app = create_app(tmp_path / "tenant-inactive-api.db", allow_anonymous=True)
    org, project, user = _create_tenant_reader(app, "inactive@example.test")
    client = TestClient(app)
    headers = _tenant_session(client, "inactive@example.test")
    connection = app.state.store._connect()
    try:
        with connection:
            connection.execute(
                "UPDATE organization_memberships SET status = 'suspended' "
                "WHERE organization_id = ? AND user_id = ?",
                (org["id"], user["id"]),
            )
    finally:
        connection.close()

    url = (
        f"/api/v1/organizations/{org['id']}/projects/{project['id']}/traces"
    )
    assert client.get(url, headers=headers).status_code == 403



def test_tenant_project_key_issues_once_ingests_redacted_trace_and_revokes(tmp_path):
    app = create_app(tmp_path / "tenant-ingestion.db", allow_anonymous=True)
    org, project, _ = _create_tenant_reader(app, "key-owner@example.test", "owner")
    client = TestClient(app)
    session = _tenant_session(client, "key-owner@example.test")
    base = f"/api/v1/organizations/{org['id']}/projects/{project['id']}"

    issued = client.post(f"{base}/keys", headers=session, json={})
    assert issued.status_code == 201
    assert issued.headers["cache-control"] == "no-store"
    body = issued.json()
    secret = body["secret"]
    assert secret.startswith("atp_")
    assert "secret_hash" not in body

    stored_key = app.state.tenant_repository.get_project_key(body["id"])
    assert stored_key["secret_hash"] != secret
    assert stored_key["key_prefix"] == body["key_prefix"]

    payload = trace_payload("tenant-ingested")
    payload["metadata"]["api_key"] = "must-not-persist"
    ingested = client.post(
        "/api/v1/tenant/traces",
        json=payload,
        headers={"Authorization": f"Bearer {secret}"},
    )
    assert ingested.status_code == 201
    assert ingested.json()["trace_id"] == "tenant-ingested"

    stored = app.state.tenant_telemetry.get_trace(
        org["id"], project["id"], "tenant-ingested"
    )
    assert stored["metadata"]["api_key"] == "[REDACTED]"
    assert app.state.store.get_trace("tenant-ingested") is None

    revoked = client.delete(f"{base}/keys/{body['id']}", headers=session)
    assert revoked.status_code == 200
    rejected = client.post(
        "/api/v1/tenant/traces",
        json=trace_payload("after-revocation"),
        headers={"Authorization": f"Bearer {secret}"},
    )
    assert rejected.status_code == 401


def test_tenant_project_key_management_requires_owner_or_admin(tmp_path):
    app = create_app(tmp_path / "tenant-key-role.db", allow_anonymous=True)
    org, project, _ = _create_tenant_reader(app, "read-only@example.test", "member")
    client = TestClient(app)
    headers = _tenant_session(client, "read-only@example.test")
    base = f"/api/v1/organizations/{org['id']}/projects/{project['id']}"
    response = client.post(f"{base}/keys", headers=headers, json={})
    assert response.status_code == 403


def test_tenant_ingestion_rejects_missing_and_invalid_project_keys(tmp_path):
    client = TestClient(create_app(tmp_path / "tenant-key-auth.db", allow_anonymous=True))
    payload = trace_payload("no-tenant-key")
    assert client.post("/api/v1/tenant/traces", json=payload).status_code == 401
    assert client.post(
        "/api/v1/tenant/traces",
        json=payload,
        headers={"Authorization": "Bearer atp_not-a-valid-key"},
    ).status_code == 401
