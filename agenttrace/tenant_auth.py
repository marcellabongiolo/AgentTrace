"""User authentication primitives and organization role policy.

This module deliberately exposes no public signup or HTTP routes. Account
activation and invitation verification must be implemented before onboarding.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

from .tenant_repository import _TenantRepository

_PASSWORD_SCHEME = "pbkdf2_sha256"
_PASSWORD_ITERATIONS = 600_000
_PASSWORD_MIN_LENGTH = 12
_SESSION_TTL = timedelta(hours=8)
_SESSION_TOKEN_LENGTH = 43

ROLE_PERMISSIONS: dict[str, frozenset[str]] = {
    "owner": frozenset({
        "traces:read",
        "projects:create",
        "projects:update",
        "keys:manage",
        "members:manage",
        "organization:manage",
        "organization:delete",
    }),
    "admin": frozenset({
        "traces:read",
        "projects:create",
        "projects:update",
        "keys:manage",
        "members:manage",
        "organization:manage",
    }),
    "member": frozenset({"traces:read"}),
    "viewer": frozenset({"traces:read"}),
}


class AuthenticationError(ValueError):
    """Raised when user credentials cannot establish an active identity."""


def hash_password(password: str) -> str:
    if not isinstance(password, str) or not _PASSWORD_MIN_LENGTH <= len(password) <= 1024:
        raise ValueError("Password must contain between 12 and 1024 characters")
    salt = secrets.token_bytes(16)
    derived = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, _PASSWORD_ITERATIONS
    )
    return "$".join((
        _PASSWORD_SCHEME,
        str(_PASSWORD_ITERATIONS),
        salt.hex(),
        derived.hex(),
    ))


def verify_password(password: str, encoded: str | None) -> bool:
    if not isinstance(password, str) or not isinstance(encoded, str) or len(password) > 1024:
        return False
    try:
        scheme, iterations_text, salt_text, digest_text = encoded.split("$")
        iterations = int(iterations_text)
        salt = bytes.fromhex(salt_text)
        expected = bytes.fromhex(digest_text)
        if (
            scheme != _PASSWORD_SCHEME
            or iterations < 100_000
            or iterations > 2_000_000
            or len(salt) != 16
            or len(expected) != 32
        ):
            return False
    except (ValueError, TypeError):
        return False
    actual = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, iterations
    )
    return hmac.compare_digest(actual, expected)


def _token_digest(token: str) -> str:
    return hashlib.sha256(token.encode("ascii")).hexdigest()


class TenantAuthService:
    """Credential and persistent-session service over a tenant repository."""

    def __init__(self, repository: _TenantRepository) -> None:
        self.repository = repository

    def authenticate(
        self, email: str, password: str, *, now: datetime | None = None
    ) -> tuple[dict[str, Any], str]:
        user = self.repository.get_user_by_email(email)
        encoded = user.get("password_hash") if user else None
        password_valid = verify_password(password, encoded)
        if not user or user.get("status") != "active" or not password_valid:
            raise AuthenticationError("Invalid email or password")
        token = secrets.token_urlsafe(32)
        current = now or datetime.now(timezone.utc)
        expires_at = current + _SESSION_TTL
        self.repository.create_session(
            user["id"], _token_digest(token), expires_at
        )
        safe_user = {
            "id": user["id"],
            "email_normalized": user["email_normalized"],
        }
        return safe_user, token

    def resolve_session(
        self, token: str | None, *, now: datetime | None = None
    ) -> dict[str, Any] | None:
        if not isinstance(token, str) or len(token) != _SESSION_TOKEN_LENGTH:
            return None
        if not all(char.isascii() and (char.isalnum() or char in "_-") for char in token):
            return None
        current = now or datetime.now(timezone.utc)
        user = self.repository.get_session_user(_token_digest(token), current)
        if not user or user.get("status") != "active":
            return None
        return {
            "id": user["id"],
            "email_normalized": user["email_normalized"],
        }

    def revoke_session(
        self, token: str | None, *, now: datetime | None = None
    ) -> None:
        if not isinstance(token, str) or len(token) != _SESSION_TOKEN_LENGTH:
            return
        if not all(char.isascii() and (char.isalnum() or char in "_-") for char in token):
            return
        self.repository.revoke_session(
            _token_digest(token), now or datetime.now(timezone.utc)
        )


def has_permission(membership: dict[str, Any] | None, action: str) -> bool:
    """Return whether an active organization membership grants an action."""
    if not membership or membership.get("status") != "active":
        return False
    role = membership.get("role")
    return action in ROLE_PERMISSIONS.get(role, frozenset())
