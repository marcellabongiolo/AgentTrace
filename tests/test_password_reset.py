from datetime import datetime, timedelta, timezone

import pytest

from agenttrace.password_reset import _consume_reset_token, _issue_reset_token
from agenttrace.storage import TraceStore
from agenttrace.tenant_auth import AuthenticationError, TenantAuthService, hash_password
from agenttrace.tenant_repository import SQLiteTenantRepository


@pytest.fixture
def repository(tmp_path):
    store = TraceStore(tmp_path / "password-reset.db")
    repo = SQLiteTenantRepository(store)
    user = repo.create_user("reset@example.com", password_hash=hash_password("old password long enough"))
    with repo._connection() as connection:
        connection.execute(
            "UPDATE users SET status = 'active' WHERE id = ?", (user["id"],)
        )
    yield repo
    store._connect().close()


def test_reset_changes_password_and_revokes_existing_sessions(repository):
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    service = TenantAuthService(repository)
    _, session = service.authenticate("reset@example.com", "old password long enough", now=now)
    token = _issue_reset_token(repository, "reset@example.com", now)
    assert token
    assert _consume_reset_token(repository, token, "new password long enough", now + timedelta(minutes=1))
    with pytest.raises(AuthenticationError):
        service.authenticate("reset@example.com", "old password long enough", now=now + timedelta(minutes=2))
    assert service.resolve_session(session, now=now + timedelta(minutes=2)) is None
    service.authenticate("reset@example.com", "new password long enough", now=now + timedelta(minutes=2))


def test_expired_reset_token_is_rejected(repository):
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    token = _issue_reset_token(repository, "reset@example.com", now)
    assert token
    assert not _consume_reset_token(
        repository, token, "new password long enough", now + timedelta(minutes=31)
    )


def test_reset_token_can_only_be_used_once(repository):
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    token = _issue_reset_token(repository, "reset@example.com", now)
    assert token
    consumed_at = now + timedelta(minutes=1)
    assert _consume_reset_token(repository, token, "new password long enough", consumed_at)
    assert not _consume_reset_token(
        repository, token, "another password long enough", consumed_at + timedelta(minutes=1)
    )


def test_unknown_email_does_not_issue_token(repository):
    assert _issue_reset_token(repository, "missing@example.com", datetime.now(timezone.utc)) is None
