from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from typing import Any


REDACTED = "[REDACTED]"

_SENSITIVE_KEY_NAMES = {
    "auth",
    "authorization",
    "proxyauthorization",
    "apikey",
    "token",
    "accesstoken",
    "refreshtoken",
    "authtoken",
    "cookie",
    "setcookie",
    "password",
    "passwd",
    "clientsecret",
    "privatekey",
    "credential",
    "credentials",
}

_DEFAULT_PATTERNS = (
    re.compile(r"(?i)\\bBearer\\s+[A-Za-z0-9._~+/=-]+"),
    re.compile(r"\\bsk-(?:proj-)?[A-Za-z0-9_-]{12,}\\b"),
    re.compile(r"\\bAKIA[0-9A-Z]{16}\\b"),
    re.compile(r"\\bgh[pousr]_[A-Za-z0-9]{20,}\\b"),
    re.compile(r"\\bxox[baprs]-[A-Za-z0-9-]{10,}\\b"),
    re.compile(
        r"(?i)\\b(api[_-]?key|access[_-]?token|refresh[_-]?token|"
        r"client[_-]?secret|password|passwd)\\b(\\s*[:=]\\s*)"
        r"(?:\"[^\"]*\"|'[^']*'|[^\\s,;}\\]]+)"
    ),
    re.compile(
        r"\\beyJ[A-Za-z0-9_-]{10,}\\.[A-Za-z0-9_-]{10,}\\."
        r"[A-Za-z0-9_-]{10,}\\b"
    ),
)


def _is_sensitive_key(key: Any) -> bool:
    normalized = re.sub(r"[^a-z0-9]", "", str(key).lower())
    return (
        normalized in _SENSITIVE_KEY_NAMES
        or normalized.endswith(("secret", "password", "passwd", "apikey", "authorization", "cookie", "credential"))
        or normalized.endswith("token")
    )


class TelemetryRedactor:
    """Redact common credentials from structured telemetry before persistence."""

    def __init__(self, extra_patterns: Sequence[str] | None = None) -> None:
        self._patterns = list(_DEFAULT_PATTERNS)
        for pattern in extra_patterns or ():
            try:
                self._patterns.append(re.compile(pattern))
            except re.error as exc:
                raise ValueError(f"Invalid telemetry redaction regex: {pattern!r}") from exc

    def redact(self, value: Any) -> Any:
        if isinstance(value, Mapping):
            return {
                key: REDACTED if _is_sensitive_key(key) else self.redact(item)
                for key, item in value.items()
            }
        if isinstance(value, list):
            return [self.redact(item) for item in value]
        if isinstance(value, tuple):
            return tuple(self.redact(item) for item in value)
        if isinstance(value, str):
            redacted = value
            for pattern in self._patterns:
                redacted = pattern.sub(REDACTED, redacted)
            return redacted
        return value
