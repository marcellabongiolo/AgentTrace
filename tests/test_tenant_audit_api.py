from fastapi.testclient import TestClient

from agenttrace.api import create_app
from agenttrace.tenant_auth import hash_password


def _owner(app, email: str):
    repository = app.state.tenant_repository
    organization = repository.create_organization("Audit Org", email.split("@")[0])
    project = repository.create_project(organization["id"], "Production", "production")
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
    repository.add_member(organization["id"], user["id"], role="owner", status="active")
    return organization, project


def _session(client: TestClient, email: str) -> dict[str, str]:
    response = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "correct horse battery staple"},
    )
    assert response.status_code == 200
    return {"X-AgentTrace-Session": response.json()["session_token"]}


def test_audit_events_record_key_lifecycle_and_are_owner_only(tmp_path):
    app = create_app(tmp_path / "audit.db", allow_anonymous=True)
    organization, project = _owner(app, "owner@example.test")
    client = TestClient(app)
    headers = _session(client, "owner@example.test")
    base = f"/api/v1/organizations/{organization['id']}/projects/{project['id']}"

    issued = client.post(f"{base}/keys", headers=headers, json={})
    assert issued.status_code == 201
    key_id = issued.json()["id"]
    revoked = client.delete(f"{base}/keys/{key_id}", headers=headers)
    assert revoked.status_code == 200

    events = client.get(
        f"/api/v1/organizations/{organization['id']}/audit-events", headers=headers
    )
    assert events.status_code == 200
    assert events.headers["cache-control"] == "no-store"
    assert [item["event_type"] for item in events.json()] == [
        "project_key.revoked",
        "project_key.created",
        "auth.login_succeeded",
    ]
    assert all(item["organization_id"] == organization["id"] for item in events.json())
    assert all("secret" not in str(item).lower() for item in events.json())


def test_audit_events_are_isolated_and_require_management_role(tmp_path):
    app = create_app(tmp_path / "audit-role.db", allow_anonymous=True)
    organization, _ = _owner(app, "owner@example.test")
    repository = app.state.tenant_repository
    member = repository.create_user(
        "member@example.test",
        password_hash=hash_password("correct horse battery staple"),
    )
    connection = app.state.store._connect()
    try:
        with connection:
            connection.execute(
                "UPDATE users SET status = 'active' WHERE id = ?", (member["id"],)
            )
    finally:
        connection.close()
    repository.add_member(organization["id"], member["id"], role="member", status="active")
    client = TestClient(app)
    headers = _session(client, "member@example.test")
    response = client.get(
        f"/api/v1/organizations/{organization['id']}/audit-events", headers=headers
    )
    assert response.status_code == 403


def test_audit_repository_paginates_by_id_and_validates_limit(tmp_path):
    app = create_app(tmp_path / "audit-page.db", allow_anonymous=True)
    organization, _ = _owner(app, "page@example.test")
    audit = app.state.tenant_audit
    for index in range(3):
        audit.record(
            organization["id"], "test.event", "test_resource",
            resource_id=str(index), metadata={"index": index},
        )
    page = audit.list_events(organization["id"], limit=2)
    assert [item["resource_id"] for item in page] == ["2", "1"]
    next_page = audit.list_events(
        organization["id"], limit=2, before_id=page[-1]["id"]
    )
    assert [item["resource_id"] for item in next_page] == ["0"]



def test_authentication_success_failure_and_logout_are_audited_without_secrets(tmp_path):
    app = create_app(tmp_path / "audit-auth.db", allow_anonymous=True)
    organization, _ = _owner(app, "auth-owner@example.test")
    client = TestClient(app)

    failed = client.post(
        "/api/v1/auth/login",
        json={"email": "auth-owner@example.test", "password": "wrong password"},
    )
    assert failed.status_code == 401

    login = client.post(
        "/api/v1/auth/login",
        json={
            "email": "auth-owner@example.test",
            "password": "correct horse battery staple",
        },
    )
    assert login.status_code == 200
    token = login.json()["session_token"]
    logout = client.post(
        "/api/v1/auth/logout", headers={"X-AgentTrace-Session": token}
    )
    assert logout.status_code == 200

    events = app.state.tenant_audit.list_events(organization["id"], limit=20)
    event_types = [item["event_type"] for item in events]
    assert event_types.count("auth.login_failed") == 1
    assert event_types.count("auth.login_succeeded") == 1
    assert event_types.count("auth.logout") == 1
    assert all(token not in str(item) for item in events)
    assert all("password" not in str(item).lower() for item in events)
    assert all("email" not in item["metadata"] for item in events)


def test_membership_role_and_status_changes_are_audited(tmp_path):
    app = create_app(tmp_path / "audit-membership.db", allow_anonymous=True)
    organization, _ = _owner(app, "membership-owner@example.test")
    repository = app.state.tenant_repository
    member = repository.create_user(
        "member@example.test",
        password_hash=hash_password("correct horse battery staple"),
    )
    connection = app.state.store._connect()
    try:
        with connection:
            connection.execute(
                "UPDATE users SET status = 'active' WHERE id = ?", (member["id"],)
            )
    finally:
        connection.close()
    repository.add_member(organization["id"], member["id"], role="member", status="active")
    client = TestClient(app)
    headers = _session(client, "membership-owner@example.test")

    response = client.patch(
        f"/api/v1/organizations/{organization['id']}/members/{member['id']}",
        headers=headers,
        json={"role": "viewer", "status": "suspended"},
    )
    assert response.status_code == 200
    assert response.json()["role"] == "viewer"
    assert response.json()["status"] == "suspended"

    events = app.state.tenant_audit.list_events(organization["id"], limit=10)
    event = next(item for item in events if item["event_type"] == "organization_member.updated")
    assert event["actor_user_id"]
    assert event["resource_id"] == member["id"]
    assert event["metadata"] == {
        "role": {"from": "member", "to": "viewer"},
        "status": {"from": "active", "to": "suspended"},
    }


def test_admin_cannot_change_owner_or_grant_admin_role(tmp_path):
    app = create_app(tmp_path / "audit-membership-admin.db", allow_anonymous=True)
    organization, _ = _owner(app, "owner@example.test")
    repository = app.state.tenant_repository
    admin = repository.create_user(
        "admin@example.test",
        password_hash=hash_password("correct horse battery staple"),
    )
    target = repository.create_user(
        "target@example.test",
        password_hash=hash_password("correct horse battery staple"),
    )
    connection = app.state.store._connect()
    try:
        with connection:
            connection.executemany(
                "UPDATE users SET status = 'active' WHERE id = ?",
                [(admin["id"],), (target["id"],)],
            )
    finally:
        connection.close()
    repository.add_member(organization["id"], admin["id"], role="admin", status="active")
    repository.add_member(organization["id"], target["id"], role="member", status="active")
    client = TestClient(app)
    headers = _session(client, "admin@example.test")

    response = client.patch(
        f"/api/v1/organizations/{organization['id']}/members/{target['id']}",
        headers=headers,
        json={"role": "admin", "status": "active"},
    )
    assert response.status_code == 403

    owner_id = next(
        item["user_id"] for item in repository.list_members(organization["id"])
        if item["email_normalized"] == "owner@example.test"
    )
    response = client.patch(
        f"/api/v1/organizations/{organization['id']}/members/{owner_id}",
        headers=headers,
        json={"role": "member", "status": "active"},
    )
    assert response.status_code == 403
