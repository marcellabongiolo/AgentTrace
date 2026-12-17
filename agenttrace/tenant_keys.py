"""Project-scoped ingestion credentials for tenant telemetry."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4


class ProjectKeyError(ValueError):
    """A project key is invalid, revoked, expired, or lacks the required scope."""


class TenantProjectKeyService:
    """Issue one-time project secrets and validate them against persisted hashes."""

    _PREFIX = "atp_"
    _ALLOWED_SCOPES = frozenset({"traces:write"})

    def __init__(self, repository: Any) -> None:
        self.repository = repository

    @staticmethod
    def _now() -> datetime:
        return datetime.now(timezone.utc)

    @staticmethod
    def _digest(secret: str) -> str:
        return hashlib.sha256(secret.encode("utf-8")).hexdigest()

    def issue(
        self,
        organization_id: str,
        project_id: str,
        *,
        scopes: list[str] | None = None,
        expires_at: datetime | None = None,
        now: datetime | None = None,
    ) -> tuple[dict[str, Any], str]:
        selected_scopes = ["traces:write"] if scopes is None else scopes
        if (
            not selected_scopes
            or len(selected_scopes) != len(set(selected_scopes))
            or not set(selected_scopes).issubset(self._ALLOWED_SCOPES)
        ):
            raise ValueError("Only the traces:write scope is currently supported")
        current = now or self._now()
        if expires_at is not None:
            if expires_at.tzinfo is None:
                raise ValueError("expires_at must include a timezone")
            if expires_at <= current:
                raise ValueError("expires_at must be in the future")
        key_id = str(uuid4())
        secret = secrets.token_urlsafe(32)
        raw_key = f"{self._PREFIX}{key_id.replace('-', '')}_{secret}"
        key_prefix = raw_key[:12]
        record = self.repository.create_project_key(
            organization_id,
            project_id,
            key_id,
            key_prefix,
            self._digest(raw_key),
            selected_scopes,
            expires_at,
        )
        return record, raw_key

    def authenticate(
        self, raw_key: str | None, *, required_scope: str = "traces:write",
        now: datetime | None = None,
    ) -> dict[str, Any]:
        if not isinstance(raw_key, str) or len(raw_key) > 256:
            raise ProjectKeyError("Invalid project key")
        parts = raw_key.split("_", 2)
        if len(parts) != 3 or parts[0] != "atp" or len(parts[1]) != 32:
            raise ProjectKeyError("Invalid project key")
        try:
            key_id = str(__import__("uuid").UUID(hex=parts[1]))
        except ValueError as exc:
            raise ProjectKeyError("Invalid project key") from exc
        record = self.repository.get_project_key(key_id)
        candidate = self._digest(raw_key)
        expected = record.get("secret_hash", "") if record else "0" * 64
        if not hmac.compare_digest(candidate, expected):
            raise ProjectKeyError("Invalid project key")
        if record["revoked_at"] is not None:
            raise ProjectKeyError("Project key has been revoked")
        if record["organization_status"] != "active" or record["project_status"] != "active":
            raise ProjectKeyError("Project or organization is inactive")
        expires_at = record.get("expires_at")
        if isinstance(expires_at, str):
            expires_at = datetime.fromisoformat(expires_at.replace("Z", "+00:00"))
        current = now or self._now()
        if expires_at is not None:
            if expires_at.tzinfo is None:
                expires_at = expires_at.replace(tzinfo=timezone.utc)
            if expires_at <= current:
                raise ProjectKeyError("Project key has expired")
        if required_scope not in record["scopes"]:
            raise ProjectKeyError("Project key does not grant the required scope")
        self.repository.mark_project_key_used(key_id, current)
        return {
            "organization_id": record["organization_id"],
            "project_id": record["project_id"],
            "key_id": key_id,
            "scopes": record["scopes"],
        }

    def revoke(
        self, organization_id: str, project_id: str, key_id: str,
        *, now: datetime | None = None,
    ) -> bool:
        return self.repository.revoke_project_key(
            organization_id, project_id, key_id, now or self._now()
        )
