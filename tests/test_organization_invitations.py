from datetime import datetime, timedelta, timezone
import hashlib

from fastapi.testclient import TestClient

from agenttrace.api import create_app
from agenttrace.tenant_auth import hash_password


def _active_user(app, email: str) -> dict:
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
    return user


def _session(client: TestClient, email: str) -> dict[str, str]:
    response = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "correct horse battery staple"},
    )
    assert response.status_code == 200
    return {"X-AgentTrace-Session": response.json()["session_token"]}


def _organization_with_owner(app):
    repository = app.state.tenant_repository
    organization = repository.create_organization("Invitations", "invitations")
    owner = _active_user(app, "owner@example.test")
    repository.add_member(organization["id"], owner["id"], role="owner", status="active")
    return organization, owner


def test_invitation_token_is_hashed_and_only_matching_account_can_accept(tmp_path):
    app = create_app(tmp_path / "invitation.db", allow_anonymous=True)
    organization, _ = _organization_with_owner(app)
    invitee = _active_user(app, "invitee@example.test")
    outsider = _active_user(app, "outsider@example.test")
    client = TestClient(app)

    created = client.post(
        f"/api/v1/organizations/{organization['id']}/invitations",
        headers=_session(client, "owner@example.test"),
        json={"email": "INVITEE@example.test", "role": "member"},
    )
    assert created.status_code == 201
    assert created.headers["cache-control"] == "no-store"
    token = created.json()["token"]
    assert created.json()["email"] == "invitee@example.test"

    connection = app.state.store._connect()
    try:
        stored = connection.execute(
            "SELECT token_hash FROM organization_invitations WHERE id = ?",
            (created.json()["id"],),
        ).fetchone()
    finally:
        connection.close()
    assert stored["token_hash"] == hashlib.sha256(token.encode("ascii")).hexdigest()
    assert stored["token_hash"] != token

    wrong_account = client.post(
        "/api/v1/invitations/accept",
        headers=_session(client, "outsider@example.test"),
        json={"token": token},
    )
    assert wrong_account.status_code == 404
    assert app.state.tenant_repository.get_membership(organization["id"], outsider["id"]) is None

    accepted = client.post(
        "/api/v1/invitations/accept",
        headers=_session(client, "invitee@example.test"),
        json={"token": token},
    )
    assert accepted.status_code == 200
    assert accepted.json() == {
        "organization_id": organization["id"],
        "role": "member",
        "membership_status": "active",
    }
    membership = app.state.tenant_repository.get_membership(organization["id"], invitee["id"])
    assert membership["status"] == "active"
    assert membership["role"] == "member"

    replay = client.post(
        "/api/v1/invitations/accept",
        headers=_session(client, "invitee@example.test"),
        json={"token": token},
    )
    assert replay.status_code == 404
    events = app.state.tenant_audit.list_events(organization["id"], limit=20)
    assert any(item["event_type"] == "organization_invitation.created" for item in events)
    assert any(item["event_type"] == "organization_invitation.accepted" for item in events)
    assert all(token not in str(item) for item in events)
    assert all("email" not in item["metadata"] for item in events)


def test_invitation_expiry_and_admin_role_restrictions(tmp_path):
    app = create_app(tmp_path / "invitation-guards.db", allow_anonymous=True)
    organization, _ = _organization_with_owner(app)
    _active_user(app, "member@example.test")
    admin = _active_user(app, "admin@example.test")
    app.state.tenant_repository.add_member(
        organization["id"], admin["id"], role="admin", status="active"
    )
    client = TestClient(app)

    forbidden = client.post(
        f"/api/v1/organizations/{organization['id']}/invitations",
        headers=_session(client, "admin@example.test"),
        json={"email": "member@example.test", "role": "admin"},
    )
    assert forbidden.status_code == 403

    created = client.post(
        f"/api/v1/organizations/{organization['id']}/invitations",
        headers=_session(client, "owner@example.test"),
        json={"email": "member@example.test", "role": "viewer"},
    )
    assert created.status_code == 201
    connection = app.state.store._connect()
    try:
        with connection:
            connection.execute(
                "UPDATE organization_invitations SET expires_at = ? WHERE id = ?",
                ((datetime.now(timezone.utc) - timedelta(hours=1)).isoformat(), created.json()["id"]),
            )
    finally:
        connection.close()
    expired = client.post(
        "/api/v1/invitations/accept",
        headers=_session(client, "member@example.test"),
        json={"token": created.json()["token"]},
    )
    assert expired.status_code == 404


def test_pending_invitation_can_be_revoked_and_cannot_be_accepted(tmp_path):
    app = create_app(tmp_path / "invitation-revoke.db", allow_anonymous=True)
    organization, _ = _organization_with_owner(app)
    _active_user(app, "invitee@example.test")
    client = TestClient(app)
    owner_headers = _session(client, "owner@example.test")
    created = client.post(
        f"/api/v1/organizations/{organization['id']}/invitations",
        headers=owner_headers,
        json={"email": "invitee@example.test", "role": "viewer"},
    )
    assert created.status_code == 201

    revoked = client.delete(
        f"/api/v1/organizations/{organization['id']}/invitations/{created.json()['id']}",
        headers=owner_headers,
    )
    assert revoked.status_code == 200
    accepted = client.post(
        "/api/v1/invitations/accept",
        headers=_session(client, "invitee@example.test"),
        json={"token": created.json()["token"]},
    )
    assert accepted.status_code == 404
    assert app.state.tenant_repository.get_membership(
        organization["id"], app.state.tenant_repository.get_user_by_email("invitee@example.test")["id"]
    ) is None
