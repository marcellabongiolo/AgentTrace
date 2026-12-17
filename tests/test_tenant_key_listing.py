from fastapi.testclient import TestClient

from agenttrace.api import create_app
from agenttrace.tenant_auth import hash_password


def _member(app, email: str, role: str):
    repository = app.state.tenant_repository
    organization = repository.create_organization(f"Org {email}", email.split("@")[0])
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
    repository.add_member(organization["id"], user["id"], role=role, status="active")
    return organization, project


def _session(client: TestClient, email: str):
    response = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "correct horse battery staple"},
    )
    assert response.status_code == 200
    return {"X-AgentTrace-Session": response.json()["session_token"]}


def test_project_key_listing_is_scoped_and_never_exposes_secret_hash(tmp_path):
    app = create_app(tmp_path / "key-listing.db", allow_anonymous=True)
    organization, project = _member(app, "owner@example.test", "owner")
    client = TestClient(app)
    headers = _session(client, "owner@example.test")
    base = f"/api/v1/organizations/{organization['id']}/projects/{project['id']}/keys"

    issued = client.post(base, headers=headers, json={})
    assert issued.status_code == 201
    listing = client.get(base, headers=headers)
    assert listing.status_code == 200
    assert listing.headers["cache-control"] == "no-store"
    assert len(listing.json()) == 1
    item = listing.json()[0]
    assert item["id"] == issued.json()["id"]
    assert item["key_prefix"] == issued.json()["key_prefix"]
    assert item["scopes"] == ["traces:write"]
    assert "secret_hash" not in item
    assert "secret" not in item


def test_project_key_listing_requires_key_management_permission(tmp_path):
    app = create_app(tmp_path / "key-listing-role.db", allow_anonymous=True)
    organization, project = _member(app, "member@example.test", "member")
    client = TestClient(app)
    headers = _session(client, "member@example.test")
    base = f"/api/v1/organizations/{organization['id']}/projects/{project['id']}/keys"
    assert client.get(base, headers=headers).status_code == 403


def test_project_key_listing_cannot_cross_project_scope(tmp_path):
    app = create_app(tmp_path / "key-listing-scope.db", allow_anonymous=True)
    organization, project = _member(app, "owner@example.test", "owner")
    other_project = app.state.tenant_repository.create_project(
        organization["id"], "Staging", "staging"
    )
    client = TestClient(app)
    headers = _session(client, "owner@example.test")
    issued = client.post(
        f"/api/v1/organizations/{organization['id']}/projects/{project['id']}/keys",
        headers=headers,
        json={},
    )
    assert issued.status_code == 201
    other_listing = client.get(
        f"/api/v1/organizations/{organization['id']}/projects/{other_project['id']}/keys",
        headers=headers,
    )
    assert other_listing.status_code == 200
    assert other_listing.json() == []
