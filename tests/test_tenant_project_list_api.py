from fastapi.testclient import TestClient

from agenttrace.api import create_app
from agenttrace.tenant_auth import hash_password


def _active_member(app, email: str, organization_id: str, role: str = "viewer"):
    repository = app.state.tenant_repository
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
    repository.add_member(organization_id, user["id"], role=role, status="active")
    return user


def _login(client: TestClient, email: str) -> dict[str, str]:
    response = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "correct horse battery staple"},
    )
    assert response.status_code == 200
    return {"X-AgentTrace-Session": response.json()["session_token"]}


def test_project_listing_requires_active_membership_and_is_organization_scoped(tmp_path):
    app = create_app(tmp_path / "tenant-project-list.db", allow_anonymous=True)
    repository = app.state.tenant_repository
    org_a = repository.create_organization("Org A", "org-a")
    org_b = repository.create_organization("Org B", "org-b")
    project_a = repository.create_project(org_a["id"], "Production", "production")
    repository.create_project(org_b["id"], "Private", "private")
    _active_member(app, "a@example.test", org_a["id"])
    client = TestClient(app)
    headers = _login(client, "a@example.test")

    own = client.get(f"/api/v1/organizations/{org_a['id']}/projects", headers=headers)
    assert own.status_code == 200
    assert own.headers["cache-control"] == "no-store"
    assert [item["id"] for item in own.json()] == [project_a["id"]]

    foreign = client.get(f"/api/v1/organizations/{org_b['id']}/projects", headers=headers)
    assert foreign.status_code == 403


def test_project_listing_requires_session_and_hides_inactive_projects(tmp_path):
    app = create_app(tmp_path / "tenant-project-list-inactive.db", allow_anonymous=True)
    repository = app.state.tenant_repository
    organization = repository.create_organization("Org", "org")
    active = repository.create_project(organization["id"], "Active", "active")
    inactive = repository.create_project(organization["id"], "Paused", "paused")
    connection = app.state.store._connect()
    try:
        with connection:
            connection.execute(
                "UPDATE projects SET status = 'suspended' WHERE id = ?", (inactive["id"],)
            )
    finally:
        connection.close()
    _active_member(app, "viewer@example.test", organization["id"])
    client = TestClient(app)

    assert client.get(f"/api/v1/organizations/{organization['id']}/projects").status_code == 401
    headers = _login(client, "viewer@example.test")
    response = client.get(
        f"/api/v1/organizations/{organization['id']}/projects", headers=headers
    )
    assert response.status_code == 200
    assert [item["id"] for item in response.json()] == [active["id"]]
