"""Password-reset request and completion with hashed, single-use tokens."""
from __future__ import annotations

import hashlib
import os
import secrets
import smtplib
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field

from .tenant_auth import hash_password
from .tenant_rate_limit import RateLimitExceeded

router = APIRouter(prefix="/api/v1/auth", tags=["password recovery"])
TOKEN_TTL = timedelta(minutes=30)


class PasswordResetRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)


class PasswordResetComplete(BaseModel):
    token: str = Field(min_length=32, max_length=128, pattern=r"^[A-Za-z0-9_-]+$")
    password: str = Field(min_length=12, max_length=1024)


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode("ascii")).hexdigest()


def _send_reset_email(email: str, token: str) -> None:
    host = os.getenv("AGENTTRACE_SMTP_HOST")
    sender = os.getenv("AGENTTRACE_EMAIL_FROM")
    origin = os.getenv("AGENTTRACE_DASHBOARD_ORIGIN", "http://localhost:3000").rstrip("/")
    if not host or not sender:
        raise RuntimeError("SMTP is not configured")
    port = int(os.getenv("AGENTTRACE_SMTP_PORT", "587"))
    username = os.getenv("AGENTTRACE_SMTP_USERNAME")
    password = os.getenv("AGENTTRACE_SMTP_PASSWORD")
    use_ssl = os.getenv("AGENTTRACE_SMTP_SSL", "0") == "1"
    use_starttls = os.getenv("AGENTTRACE_SMTP_STARTTLS", "1") == "1" and not use_ssl
    message = EmailMessage()
    message["Subject"] = "Reset your AgentTrace password"
    message["From"] = sender
    message["To"] = email
    message.set_content(
        "A password reset was requested for your AgentTrace account. "
        "If you made this request, use the link below. It expires in 30 minutes "
        "and can only be used once. If you did not request this, ignore this email.\n\n"
        f"{origin}/reset-password?token={token}\n"
    )
    client = smtplib.SMTP_SSL(host, port, timeout=10) if use_ssl else smtplib.SMTP(host, port, timeout=10)
    try:
        if use_starttls:
            client.starttls()
        if username:
            client.login(username, password or "")
        client.send_message(message)
    finally:
        client.quit()


def _issue_reset_token(repository: Any, email: str, now: datetime) -> str | None:
    user = repository.get_user_by_email(email.strip().lower())
    if not user or user.get("status") != "active":
        return None
    token = secrets.token_urlsafe(32)
    p = repository.placeholder
    with repository._connection() as connection:
        connection.execute(
            f"UPDATE password_reset_tokens SET used_at = {p} "
            "WHERE user_id = " + p + " AND used_at IS NULL",
            (repository._db_timestamp(now), repository._db_id(user["id"])),
        )
        connection.execute(
            f"""INSERT INTO password_reset_tokens
                (id, user_id, token_hash, expires_at)
                VALUES ({p}, {p}, {p}, {p})""",
            (repository._db_id(str(uuid4())), repository._db_id(user["id"]),
             _digest(token), repository._db_timestamp(now + TOKEN_TTL)),
        )
    return token


def _consume_reset_token(repository: Any, token: str, new_password: str, now: datetime) -> bool:
    password_hash = hash_password(new_password)
    p = repository.placeholder
    with repository._connection() as connection:
        row = connection.execute(
            f"""UPDATE password_reset_tokens
                SET used_at = {p}
                WHERE token_hash = {p} AND used_at IS NULL AND expires_at > {p}
                RETURNING user_id""",
            (repository._db_timestamp(now), _digest(token), repository._db_timestamp(now)),
        ).fetchone()
        if row is None:
            return False
        changed = connection.execute(
            f"""UPDATE users SET password_hash = {p}, updated_at = CURRENT_TIMESTAMP
                WHERE id = {p} AND status = 'active'""",
            (password_hash, row["user_id"]),
        )
        if changed.rowcount != 1:
            return False
        connection.execute(
            f"""UPDATE user_sessions SET revoked_at = {p}
                WHERE user_id = {p} AND revoked_at IS NULL""",
            (repository._db_timestamp(now), row["user_id"]),
        )
    return True


@router.post("/request-password-reset", status_code=202)
def request_password_reset(
    payload: PasswordResetRequest, request: Request, response: Response
) -> dict[str, str]:
    response.headers["Cache-Control"] = "no-store"
    email = payload.email.strip().lower()
    try:
        request.app.state.tenant_rate_limiter.check(
            "auth-password-reset", email, max_attempts=5, window_seconds=3600
        )
    except RateLimitExceeded as exc:
        raise HTTPException(
            status_code=429, detail="Too many requests. Try again later.",
            headers={"Retry-After": str(exc.retry_after_seconds)},
        ) from exc
    if not os.getenv("AGENTTRACE_SMTP_HOST") or not os.getenv("AGENTTRACE_EMAIL_FROM"):
        raise HTTPException(status_code=503, detail="Email delivery is not configured")
    token = _issue_reset_token(
        request.app.state.tenant_repository, email, datetime.now(timezone.utc)
    )
    if token:
        try:
            _send_reset_email(email, token)
        except Exception as exc:
            raise HTTPException(status_code=503, detail="Email delivery is temporarily unavailable") from exc
    return {"message": "If an active account exists for this address, a password reset email will be sent."}


@router.post("/reset-password")
def reset_password(
    payload: PasswordResetComplete, request: Request, response: Response
) -> dict[str, str]:
    response.headers["Cache-Control"] = "no-store"
    changed = _consume_reset_token(
        request.app.state.tenant_repository, payload.token, payload.password,
        datetime.now(timezone.utc),
    )
    if not changed:
        raise HTTPException(status_code=400, detail="Password reset link is invalid or expired")
    return {"message": "Password updated. Please sign in again."}
