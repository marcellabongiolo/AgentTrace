import hashlib
from urllib.parse import urlsplit

from fastapi.testclient import TestClient

from agenttrace.api import create_app


class RecordingEmailSender:
    def __init__(self, fail=False):
        self.fail = fail
        self.messages = []

    def send_verification(self, recipient, verification_url, expires_in_minutes):
        if self.fail:
            raise RuntimeError("simulated SMTP outage")
        self.messages.append((recipient, verification_url, expires_in_minutes))


def _signup_app(tmp_path, sender=None, enabled=True):
    return create_app(
        tmp_path / "verified-signup.db",
        allow_anonymous=True,
        rate_limit_secret="stable-signup-test-secret",
        public_signup_enabled=enabled,
        email_sender=sender,
    )


def test_signup_requires_email_proof_before_user_can_authenticate(tmp_path):
    sender = RecordingEmailSender()
    app = _signup_app(tmp_path, sender)
    client = TestClient(app)

    response = client.post(
        "/api/v1/auth/signup",
        json={"email": " New.User@Example.Test "},
    )
    assert response.status_code == 202
    assert response.headers["cache-control"] == "no-store"
    assert "token" not in response.text
    assert "example.test" not in response.text
    assert len(sender.messages) == 1

    recipient, verification_url, expires_minutes = sender.messages[0]
    assert recipient == "new.user@example.test"
    assert expires_minutes == 30
    assert urlsplit(verification_url).fragment.startswith("token=")
    token = urlsplit(verification_url).fragment.removeprefix("token=")

    user = app.state.tenant_repository.get_user_by_email(recipient)
    assert user is not None
    assert user["status"] == "pending_verification"
    assert user["password_hash"] is None

    connection = app.state.store._connect()
    try:
        stored = connection.execute(
            "SELECT token_hash, consumed_at FROM email_verification_tokens"
        ).fetchone()
    finally:
        connection.close()
    assert stored["token_hash"] == hashlib.sha256(token.encode("ascii")).hexdigest()
    assert token not in stored["token_hash"]

    # A pending account cannot sign in until the owner of the mailbox proves access.
    login = client.post(
        "/api/v1/auth/login",
        json={"email": recipient, "password": "not-yet-set-password"},
    )
    assert login.status_code == 401

    verified = client.post(
        "/api/v1/auth/verify-email",
        json={"token": token, "password": "a-strong-password-123"},
    )
    assert verified.status_code == 200
    assert verified.headers["cache-control"] == "no-store"
    assert verified.json() == {"verified": True}

    activated = app.state.tenant_repository.get_user_by_email(recipient)
    assert activated["status"] == "active"
    assert activated["password_hash"]
    connection = app.state.store._connect()
    try:
        timestamp = connection.execute(
            "SELECT email_verified_at FROM users WHERE id = ?", (user["id"],)
        ).fetchone()["email_verified_at"]
        consumed = connection.execute(
            "SELECT consumed_at FROM email_verification_tokens"
        ).fetchone()["consumed_at"]
    finally:
        connection.close()
    assert timestamp is not None
    assert consumed is not None

    replay = client.post(
        "/api/v1/auth/verify-email",
        json={"token": token, "password": "another-strong-password"},
    )
    assert replay.status_code == 400

    successful_login = client.post(
        "/api/v1/auth/login",
        json={"email": recipient, "password": "a-strong-password-123"},
    )
    assert successful_login.status_code == 200
    assert successful_login.json()["session_token"]


def test_resending_signup_invalidates_previous_unconsumed_token(tmp_path):
    sender = RecordingEmailSender()
    app = _signup_app(tmp_path, sender)
    client = TestClient(app)

    for _ in range(2):
        response = client.post(
            "/api/v1/auth/signup", json={"email": "resend@example.test"}
        )
        assert response.status_code == 202

    first_token = urlsplit(sender.messages[0][1]).fragment.removeprefix("token=")
    second_token = urlsplit(sender.messages[1][1]).fragment.removeprefix("token=")
    assert first_token != second_token

    stale = client.post(
        "/api/v1/auth/verify-email",
        json={"token": first_token, "password": "a-strong-password-123"},
    )
    assert stale.status_code == 400
    latest = client.post(
        "/api/v1/auth/verify-email",
        json={"token": second_token, "password": "a-strong-password-123"},
    )
    assert latest.status_code == 200


def test_signup_response_does_not_disclose_existing_active_accounts(tmp_path):
    sender = RecordingEmailSender()
    app = _signup_app(tmp_path, sender)
    user = app.state.tenant_repository.create_user("existing@example.test")
    connection = app.state.store._connect()
    try:
        with connection:
            connection.execute(
                "UPDATE users SET status = 'active' WHERE id = ?", (user["id"],)
            )
    finally:
        connection.close()

    client = TestClient(app)
    response = client.post(
        "/api/v1/auth/signup",
        json={"email": "existing@example.test"},
    )
    assert response.status_code == 202
    assert response.json() == {
        "message": "If this address can be registered, a verification link will be sent."
    }
    assert sender.messages == []


def test_signup_is_disabled_by_default_and_requires_sender_when_enabled(tmp_path, monkeypatch):
    client = TestClient(create_app(tmp_path / "signup-disabled.db", allow_anonymous=True))
    assert client.post(
        "/api/v1/auth/signup", json={"email": "user@example.test"}
    ).status_code == 404

    monkeypatch.delenv("AGENTTRACE_EMAIL_HOST", raising=False)
    monkeypatch.delenv("AGENTTRACE_EMAIL_FROM", raising=False)
    monkeypatch.delenv("AGENTTRACE_EMAIL_USERNAME", raising=False)
    monkeypatch.delenv("AGENTTRACE_EMAIL_PASSWORD", raising=False)
    import pytest
    with pytest.raises(ValueError, match="TLS SMTP"):
        create_app(
            tmp_path / "signup-without-mail.db",
            allow_anonymous=True,
            public_signup_enabled=True,
        )


def test_signup_rate_limit_is_shared_and_delivery_failure_revokes_token(tmp_path):
    sender = RecordingEmailSender(fail=True)
    app = _signup_app(tmp_path, sender)
    client = TestClient(app)

    first = client.post(
        "/api/v1/auth/signup", json={"email": "pending@example.test"}
    )
    assert first.status_code == 202
    assert first.json() == {
        "message": "If this address can be registered, a verification link will be sent."
    }
    connection = app.state.store._connect()
    try:
        remaining = connection.execute(
            "SELECT COUNT(*) AS count FROM email_verification_tokens"
        ).fetchone()["count"]
    finally:
        connection.close()
    assert remaining == 0

    # Requests are still deliberately generic, including when delivery fails.
    for _ in range(2):
        assert client.post(
            "/api/v1/auth/signup", json={"email": "pending@example.test"}
        ).status_code == 202
    limited = client.post(
        "/api/v1/auth/signup", json={"email": "pending@example.test"}
    )
    assert limited.status_code == 429
    assert limited.headers.get("Retry-After")
