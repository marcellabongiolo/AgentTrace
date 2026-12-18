from fastapi.testclient import TestClient
import pytest

from agenttrace.api import create_app
from agenttrace.storage import TraceStore
from agenttrace.tenant_rate_limit import RateLimitExceeded, TenantRateLimiter
from agenttrace.tenant_repository import SQLiteTenantRepository


def test_rate_limit_uses_persistent_fixed_windows_and_hashed_identifiers(tmp_path):
    database = tmp_path / "rate-limit.db"
    store = TraceStore(database)
    repository = SQLiteTenantRepository(store)
    limiter = TenantRateLimiter(repository, "a shared test secret")

    limiter.check(
        "auth-login-email", "Person@Example.Test",
        max_attempts=2, window_seconds=60, now_epoch=1_000,
    )
    limiter.check(
        "auth-login-email", "person@example.test",
        max_attempts=2, window_seconds=60, now_epoch=1_010,
    )
    with pytest.raises(RateLimitExceeded) as blocked:
        limiter.check(
            "auth-login-email", "person@example.test",
            max_attempts=2, window_seconds=60, now_epoch=1_020,
        )
    assert blocked.value.retry_after_seconds == 40

    connection = store._connect()
    try:
        rows = connection.execute(
            "SELECT bucket_key, attempt_count FROM auth_rate_limit_buckets"
        ).fetchall()
    finally:
        connection.close()
    assert len(rows) == 1
    assert rows[0]["attempt_count"] == 3
    assert "person@example.test" not in rows[0]["bucket_key"]

    # The first request after the fixed window starts a fresh window.
    limiter.check(
        "auth-login-email", "person@example.test",
        max_attempts=2, window_seconds=60, now_epoch=1_060,
    )


def test_login_throttle_is_shared_between_api_instances(tmp_path):
    database = tmp_path / "shared-auth-throttle.db"
    secret = "same stable secret across workers"
    first = TestClient(create_app(
        database, allow_anonymous=True, rate_limit_secret=secret
    ))
    for _ in range(10):
        response = first.post(
            "/api/v1/auth/login",
            json={"email": "owner@example.test", "password": "wrong password"},
        )
        assert response.status_code == 401

    second = TestClient(create_app(
        database, allow_anonymous=True, rate_limit_secret=secret
    ))
    blocked = second.post(
        "/api/v1/auth/login",
        json={"email": "OWNER@example.test", "password": "wrong password"},
    )
    assert blocked.status_code == 429
    retry_after = int(blocked.headers["Retry-After"])
    assert 1 <= retry_after <= 900
    assert blocked.headers["Cache-Control"] == "no-store"
