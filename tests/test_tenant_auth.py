from datetime import datetime, timedelta, timezone

import pytest

from agenttrace.storage import TraceStore
from agenttrace.tenant_auth import (
    AuthenticationError,
    TenantAuthService,
    has_permission,
    hash_password,
    verify_password,
)
from agenttrace.tenant_repository import SQLiteTenantRepository


@pytest.fixture
def auth_context(tmp_path):
    store = TraceStore(tmp_path / "tenant-auth.db")
    repository = SQLiteTenantRepository(store)
    yield store, repository
    store._connect().close()


def _active_user(store, repository, email="owner@example.test"):
    password_hash = hash_password("correct horse battery staple")
    user = repository.create_user(email, password_hash=password_hash)
    connection = store._connect()
    try:
        with connection:
            connection.execute(
                "UPDATE users SET status = 'active' WHERE id = ?", (user["id"],)
            )
    finally:
        connection.close()
    return user


def test_password_hashing_uses_salted_verifiable_hashes():
    first = hash_password("correct horse battery staple")
    second = hash_password("correct horse battery staple")

    assert first != second
    assert verify_password("correct horse battery staple", first)
    assert not verify_password("wrong password here", first)
    assert not verify_password("correct horse battery staple", "invalid")
    with pytest.raises(ValueError):
        hash_password("short")


def test_authentication_creates_persistent_revocable_session(auth_context):
    store, repository = auth_context
    user = _active_user(store, repository)
    service = TenantAuthService(repository)
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)

    safe_user, token = service.authenticate(
        user["email_normalized"], "correct horse battery staple", now=now
    )

    assert safe_user == {
        "id": user["id"],
        "email_normalized": user["email_normalized"],
    }
    assert token not in str(repository.get_session_user)
    assert service.resolve_session(token, now=now + timedelta(minutes=1)) == safe_user

    connection = store._connect()
    try:
        stored = connection.execute(
            "SELECT token_hash FROM user_sessions WHERE user_id = ?", (user["id"],)
        ).fetchone()
    finally:
        connection.close()
    assert stored is not None
    assert stored["token_hash"] != token

    service.revoke_session(token, now=now + timedelta(minutes=2))
    assert service.resolve_session(token, now=now + timedelta(minutes=3)) is None


def test_authentication_rejects_pending_users_and_bad_passwords(auth_context):
    store, repository = auth_context
    user = repository.create_user(
        "pending@example.test",
        password_hash=hash_password("correct horse battery staple"),
    )
    service = TenantAuthService(repository)

    with pytest.raises(AuthenticationError):
        service.authenticate(user["email_normalized"], "correct horse battery staple")
    connection = store._connect()
    try:
        with connection:
            connection.execute(
                "UPDATE users SET status = 'active' WHERE id = ?", (user["id"],)
            )
    finally:
        connection.close()
    with pytest.raises(AuthenticationError):
        service.authenticate(user["email_normalized"], "incorrect password")


def test_session_expiration_is_enforced(auth_context):
    store, repository = auth_context
    user = _active_user(store, repository, "expiry@example.test")
    service = TenantAuthService(repository)
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    _, token = service.authenticate(
        user["email_normalized"], "correct horse battery staple", now=now
    )

    assert service.resolve_session(token, now=now + timedelta(hours=7)) is not None
    assert service.resolve_session(token, now=now + timedelta(hours=9)) is None


@pytest.mark.parametrize(
    ("role", "action", "allowed"),
    [
        ("owner", "organization:delete", True),
        ("admin", "organization:delete", False),
        ("admin", "members:manage", True),
        ("member", "traces:read", True),
        ("member", "projects:create", False),
        ("viewer", "traces:read", True),
        ("viewer", "keys:manage", False),
    ],
)
def test_role_permissions(role, action, allowed):
    membership = {"role": role, "status": "active"}
    assert has_permission(membership, action) is allowed


def test_suspended_membership_has_no_permissions():
    assert not has_permission(
        {"role": "owner", "status": "suspended"}, "organization:delete"
    )
