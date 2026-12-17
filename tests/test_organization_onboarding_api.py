from fastapi.testclient import TestClient

from agenttrace.api import create_app
from agenttrace.tenant_auth import hash_password


def _active_user(app, email: str) -> dict:
    user = app.state.tenant_repository.create_user(
        email, password_hash=hash_password("correct horse battery staple")
    )
    connection = app.state.store._connect()
    try:
        with connection:
            connection.execute(
                "UPDATE users SET status = 'active', email_verified_at = CURRENT_TIMESTAMP WHERE id = ?",
                (user["id"],),
            )
    finally:
        connection.close()
    return user


def _session(client: TestClient, email: str) -> dict[str, str]:
    response = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "correct horse battery staple"},
    )
    assert response.status_code == 200
    return {"X-AgentTrace-Session": response.json()["session_token"]}


def test_authenticated_user_can_create_organization_as_atomic_owner(tmp_path):
    app = create_app(tmp_path / "organization-onboarding.db")
    user = _active_user(app, "founder@example.test")
    client = TestClient(app)

    unauthenticated = client.post(
        "/api/v1/organizations", json={"name": "Acme", "slug": "acme"}
    )
    assert unauthenticated.status_code == 401

    headers = _session(client, user["email_normalized"])
    created = client.post(
        "/api/v1/organizations",
        headers=headers,
        json={"name": "Acme Inc.", "slug": "acme"},
    )
    assert created.status_code == 201
    assert created.headers["cache-control"] == "no-store"
    organization = created.json()["organization"]
    assert organization["slug"] == "acme"
    assert created.json()["membership"] == {"role": "owner", "status": "active"}

    membership = app.state.tenant_repository.get_membership(
        organization["id"], user["id"]
    )
    assert membership == {
        "organization_id": organization["id"],
        "user_id": user["id"],
        "role": "owner",
        "status": "active",
    }
    events = app.state.tenant_audit.list_events(organization["id"], limit=10)
    assert any(event["event_type"] == "organization.created" for event in events)

    duplicate = client.post(
        "/api/v1/organizations",
        headers=headers,
        json={"name": "Another Acme", "slug": "acme"},
    )
    assert duplicate.status_code == 409


def test_project_creation_requires_project_permission_and_is_tenant_scoped(tmp_path):
    app = create_app(tmp_path / "project-onboarding.db")
    owner = _active_user(app, "owner@example.test")
    member = _active_user(app, "member@example.test")
    outsider = _active_user(app, "outsider@example.test")
    organization = app.state.tenant_repository.create_organization("Acme", "acme")
    app.state.tenant_repository.add_member(
        organization["id"], owner["id"], role="owner", status="active"
    )
    app.state.tenant_repository.add_member(
        organization["id"], member["id"], role="member", status="active"
    )
    client = TestClient(app)
    endpoint = f"/api/v1/organizations/{organization['id']}/projects"
    payload = {"name": "Payments API", "slug": "payments-api", "environment": "staging"}

    denied = client.post(
        endpoint, headers=_session(client, "member@example.test"), json=payload
    )
    assert denied.status_code == 403

    missing_membership = client.post(
        endpoint, headers=_session(client, "outsider@example.test"), json=payload
    )
    assert missing_membership.status_code == 403

    created = client.post(
        endpoint, headers=_session(client, "owner@example.test"), json=payload
    )
    assert created.status_code == 201
    assert created.headers["cache-control"] == "no-store"
    project = created.json()["project"]
    assert project["organization_id"] == organization["id"]
    assert project["slug"] == "payments-api"
    assert project["environment"] == "staging"

    duplicate = client.post(
        endpoint, headers=_session(client, "owner@example.test"), json=payload
    )
    assert duplicate.status_code == 409

    other_organization = app.state.tenant_repository.create_organization(
        "Other", "other"
    )
    assert app.state.tenant_repository.get_project(
        other_organization["id"], project["id"]
    ) is None
    events = app.state.tenant_audit.list_events(organization["id"], limit=10)
    assert any(event["event_type"] == "project.created" for event in events)


def test_organization_and_project_slugs_are_validated(tmp_path):
    app = create_app(tmp_path / "slug-validation.db")
    user = _active_user(app, "slug@example.test")
    client = TestClient(app)
    headers = _session(client, user["email_normalized"])

    invalid_org = client.post(
        "/api/v1/organizations",
        headers=headers,
        json={"name": "Acme", "slug": "Not A Slug"},
    )
    assert invalid_org.status_code == 422

    organization = app.state.tenant_repository.create_organization("Acme", "acme")
    app.state.tenant_repository.add_member(
        organization["id"], user["id"], role="owner", status="active"
    )
    invalid_project = client.post(
        f"/api/v1/organizations/{organization['id']}/projects",
        headers=headers,
        json={"name": "Bad Project", "slug": "../bad"},
    )
    assert invalid_project.status_code == 422
