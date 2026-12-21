"""Public account registration and email-verification endpoints.

Verification tokens are high-entropy, single-use values. Only SHA-256 digests
are persisted; delivery credentials are read exclusively from environment.
"""
from __future__ import annotations

import hashlib
import os
import re
import secrets
import smtplib
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request, Response, status
from pydantic import BaseModel, Field

from .tenant_auth import hash_password
from .tenant_rate_limit import RateLimitExceeded

router = APIRouter(prefix="/api/v1/auth", tags=["account registration"])
TOKEN_TTL = timedelta(hours=24)


class RegisterPayload(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=12, max_length=1024)
    organization_name: str = Field(min_length=2, max_length=120)


class VerifyEmailPayload(BaseModel):
    token: str = Field(min_length=32, max_length=128, pattern=r"^[A-Za-z0-9_-]+$")


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode("ascii")).hexdigest()


def _send_verification_email(email: str, token: str) -> None:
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
    message["Subject"] = "Confirm your AgentTrace email"
    message["From"] = sender
    message["To"] = email
    message.set_content(
        "Welcome to AgentTrace. Confirm your email using the link below. "
        "This link expires in 24 hours and can only be used once.\n\n"
        f"{origin}/verify-email?token={token}\n"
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


def _create_pending_account(
    repository: Any, email: str, password: str, now: datetime,
    organization_name: str = "My Organization",
) -> str | None:
    normalized = email.strip().lower()
    organization_name = organization_name.strip()
    if not 2 <= len(organization_name) <= 120:
        raise ValueError("Organization name must contain between 2 and 120 characters")
    if repository.get_user_by_email(normalized):
        return None
    raw_token = secrets.token_urlsafe(32)
    token_hash = _digest(raw_token)
    user_id = str(uuid4())
    p = repository.placeholder
    with repository._connection() as connection:
        user = connection.execute(
            f"""INSERT INTO users (id, email_normalized, password_hash)
                VALUES ({p}, {p}, {p})
                RETURNING id""",
            (repository._db_id(user_id), normalized, hash_password(password)),
        ).fetchone()
        connection.execute(
            f"""INSERT INTO email_verification_tokens
                (id, user_id, token_hash, expires_at, organization_name)
                VALUES ({p}, {p}, {p}, {p}, {p})""",
            (repository._db_id(str(uuid4())), user["id"], token_hash,
             repository._db_timestamp(now + TOKEN_TTL), organization_name),
        )
    return raw_token


def _delete_pending_account(repository: Any, email: str) -> None:
    p = repository.placeholder
    with repository._connection() as connection:
        connection.execute(
            f"DELETE FROM users WHERE email_normalized = {p} AND status = 'pending_verification'",
            (email.strip().lower(),),
        )


def _consume_verification(repository: Any, token: str, now: datetime) -> bool:
    p = repository.placeholder
    with repository._connection() as connection:
        row = connection.execute(
            f"""UPDATE email_verification_tokens
                SET used_at = {p}
                WHERE token_hash = {p} AND used_at IS NULL AND expires_at > {p}
                RETURNING user_id, organization_name""",
            (repository._db_timestamp(now), _digest(token), repository._db_timestamp(now)),
        ).fetchone()
        if row is None:
            return False
        updated = connection.execute(
            f"""UPDATE users SET status = 'active', email_verified_at = {p},
                updated_at = CURRENT_TIMESTAMP
                WHERE id = {p} AND status = 'pending_verification'
                RETURNING email_normalized""",
            (repository._db_timestamp(now), row["user_id"]),
        ).fetchone()
        if updated is None:
            return False
        organization_name = row["organization_name"]
        base_slug = re.sub(r"[^a-z0-9]+", "-", organization_name.lower()).strip("-")
        base_slug = base_slug[:48].strip("-") or "organization"
        organization_slug = f"{base_slug}-{uuid4().hex[:8]}"
        organization_id = str(uuid4())
        connection.execute(
            f"""INSERT INTO organizations (id, name, slug)
                VALUES ({p}, {p}, {p})""",
            (repository._db_id(organization_id), organization_name, organization_slug),
        )
        connection.execute(
            f"""INSERT INTO organization_memberships
                (organization_id, user_id, role, status)
                VALUES ({p}, {p}, 'owner', 'active')""",
            (repository._db_id(organization_id), row["user_id"]),
        )
        connection.execute(
            f"""INSERT INTO projects (id, organization_id, name, slug, environment)
                VALUES ({p}, {p}, {p}, {p}, {p})""",
            (repository._db_id(str(uuid4())), repository._db_id(organization_id),
             "My First Project", "default", "production"),
        )
        return True


@router.post("/register", status_code=status.HTTP_202_ACCEPTED)
def register(payload: RegisterPayload, request: Request, response: Response) -> dict[str, str]:
    response.headers["Cache-Control"] = "no-store"
    email = payload.email.strip().lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise HTTPException(status_code=422, detail="A valid email address is required")
    try:
        request.app.state.tenant_rate_limiter.check(
            "auth-register-email", email, max_attempts=5, window_seconds=3600
        )
    except RateLimitExceeded as exc:
        raise HTTPException(
            status_code=429, detail="Too many registration attempts. Try again later.",
            headers={"Retry-After": str(exc.retry_after_seconds)},
        ) from exc
    if not os.getenv("AGENTTRACE_SMTP_HOST") or not os.getenv("AGENTTRACE_EMAIL_FROM"):
        raise HTTPException(status_code=503, detail="Email delivery is not configured")
    token = _create_pending_account(
        request.app.state.tenant_repository, email, payload.password,
        datetime.now(timezone.utc), payload.organization_name
    )
    if token:
        try:
            _send_verification_email(email, token)
        except Exception as exc:
            _delete_pending_account(request.app.state.tenant_repository, email)
            raise HTTPException(
                status_code=503, detail="Email delivery is temporarily unavailable"
            ) from exc
    return {"message": "If this address can be registered, a verification email will be sent."}


@router.post("/verify-email")
def verify_email(payload: VerifyEmailPayload, request: Request, response: Response) -> dict[str, str]:
    response.headers["Cache-Control"] = "no-store"
    verified = _consume_verification(
        request.app.state.tenant_repository, payload.token, datetime.now(timezone.utc)
    )
    if not verified:
        raise HTTPException(status_code=400, detail="Verification link is invalid or expired")
    return {"message": "Email verified. You can now sign in."}
