"""Database-backed account throttling for authentication endpoints."""

from __future__ import annotations

import hashlib
import hmac
import time

from .tenant_repository import _TenantRepository


class RateLimitExceeded(Exception):
    """Raised when an authentication identity exceeds its fixed-window budget."""

    def __init__(self, retry_after_seconds: int) -> None:
        self.retry_after_seconds = max(1, int(retry_after_seconds))
        super().__init__("Too many authentication attempts")


class TenantRateLimiter:
    """Share account-level authentication limits across workers via the DB."""

    def __init__(self, repository: _TenantRepository, secret: str) -> None:
        if not isinstance(secret, str) or not secret:
            raise ValueError("A stable rate-limit secret is required")
        self.repository = repository
        self._secret = hashlib.sha256(secret.encode("utf-8")).digest()

    def check(
        self,
        scope: str,
        identifier: str,
        *,
        max_attempts: int = 10,
        window_seconds: int = 900,
        now_epoch: int | None = None,
    ) -> None:
        if not scope or not isinstance(identifier, str):
            raise ValueError("Rate-limit scope and identifier are required")
        if max_attempts < 1 or window_seconds < 1:
            raise ValueError("Rate-limit thresholds must be positive")
        normalized = identifier.strip().casefold()
        if not normalized:
            normalized = "[empty]"
        material = f"{scope.strip()}\\0{normalized}".encode("utf-8")
        bucket_key = hmac.new(self._secret, material, hashlib.sha256).hexdigest()
        now_value = int(time.time()) if now_epoch is None else int(now_epoch)
        attempts, window_started_at = self.repository.consume_rate_limit(
            bucket_key, now_value, window_seconds
        )
        if attempts > max_attempts:
            retry_after = window_started_at + window_seconds - now_value
            raise RateLimitExceeded(retry_after)
