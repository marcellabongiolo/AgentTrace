from datetime import datetime, timedelta, timezone

import pytest

from agenttrace.email_verification import _consume_verification, _create_pending_account
from agenttrace.storage import TraceStore
from agenttrace.tenant_auth import AuthenticationError, TenantAuthService
from agenttrace.tenant_repository import SQLiteTenantRepository


@pytest.fixture
def repository(tmp_path):
    store = TraceStore(tmp_path / "verification.db")
    repo = SQLiteTenantRepository(store)
    yield repo
    store._connect().close()


def test_registration_creates_pending_user_and_hashed_single_use_token(repository):
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    token = _create_pending_account(repository, "Person@Example.com",
                                    "correct horse battery staple", now, "Acme AI Labs")
    assert token
    user = repository.get_user_by_email("person@example.com")
    assert user["status"] == "pending_verification"
    with pytest.raises(AuthenticationError):
        TenantAuthService(repository).authenticate(
            "person@example.com", "correct horse battery staple"
        )
    connection = repository.store._connect()
    try:
        saved = connection.execute(
            "SELECT token_hash, expires_at, used_at FROM email_verification_tokens"
        ).fetchone()
    finally:
        connection.close()
    assert saved["token_hash"] != token
    assert saved["used_at"] is None


def test_verification_activates_account_and_token_cannot_be_reused(repository):
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    token = _create_pending_account(repository, "person@example.com",
                                    "correct horse battery staple", now, "Acme AI Labs")
    assert _consume_verification(repository, token, now + timedelta(minutes=1))
    assert repository.get_user_by_email("person@example.com")["status"] == "active"
    with repository._connection() as connection:
        organization = connection.execute(
            """SELECT o.name, o.slug, m.role, m.status
               FROM organizations o
               JOIN organization_memberships m ON m.organization_id = o.id
               WHERE m.user_id = ?""",
            (repository.get_user_by_email("person@example.com")["id"],),
        ).fetchone()
    assert organization["name"] == "Acme AI Labs"
    assert organization["slug"].startswith("acme-ai-labs-")
    assert organization["role"] == "owner"
    assert organization["status"] == "active"
    with repository._connection() as connection:
        projects = connection.execute(
            """SELECT p.name, p.slug, p.environment, p.status
               FROM projects p
               JOIN organizations o ON o.id = p.organization_id
               JOIN organization_memberships m ON m.organization_id = o.id
               WHERE m.user_id = ?""",
            (repository.get_user_by_email("person@example.com")["id"],),
        ).fetchall()
    assert len(projects) == 1
    assert projects[0]["name"] == "My First Project"
    assert projects[0]["slug"] == "default"
    assert projects[0]["environment"] == "production"
    assert projects[0]["status"] == "active"
    assert not _consume_verification(repository, token, now + timedelta(minutes=2))
    with repository._connection() as connection:
        assert connection.execute("SELECT COUNT(*) FROM projects").fetchone()[0] == 1


def test_expired_verification_token_is_rejected(repository):
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    token = _create_pending_account(repository, "person@example.com",
                                    "correct horse battery staple", now)
    assert not _consume_verification(repository, token, now + timedelta(hours=25))
    assert repository.get_user_by_email("person@example.com")["status"] == "pending_verification"
    with repository._connection() as connection:
        assert connection.execute("SELECT COUNT(*) FROM organizations").fetchone()[0] == 0
        assert connection.execute("SELECT COUNT(*) FROM projects").fetchone()[0] == 0
