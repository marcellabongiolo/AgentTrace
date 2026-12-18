import hashlib
import hmac
import json
import logging
import os
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Annotated

from fastapi import BackgroundTasks, Depends, FastAPI, Header, HTTPException, Query, Response, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, field_validator

from .diagnostic_report import diagnostic_report
from .email_delivery import SMTPEmailSender
from .redaction import TelemetryRedactor
from .schemas import TracePayload
from .storage import TraceStore
from .tenant_auth import AuthenticationError, TenantAuthService, has_permission, hash_password
from .tenant_repository import SQLiteTenantRepository
from .tenant_telemetry import TenantTelemetryRepository
from .tenant_keys import ProjectKeyError, TenantProjectKeyService
from .tenant_key_listing import list_project_keys
from .tenant_audit import TenantAuditRepository
from .tenant_rate_limit import RateLimitExceeded, TenantRateLimiter

logger = logging.getLogger(__name__)


def _deliver_verification_email(
    sender,
    repository,
    recipient: str,
    raw_token: str,
    dashboard_origin: str,
    token_hash: str,
) -> None:
    try:
        verification_url = SMTPEmailSender.verification_url(
            raw_token, dashboard_origin
        )
        sender.send_verification(recipient, verification_url, 30)
    except Exception:
        repository.revoke_email_verification(token_hash)
        logger.warning("Email verification delivery failed")


class LoginPayload(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=1024)


class SignupPayload(BaseModel):
    email: str = Field(
        min_length=6, max_length=320,
        pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$",
    )

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value: object) -> object:
        return value.strip().casefold() if isinstance(value, str) else value


class VerifyEmailPayload(BaseModel):
    token: str = Field(min_length=32, max_length=128, pattern="^[A-Za-z0-9_-]+$")
    password: str = Field(min_length=12, max_length=1024)


class ProjectKeyPayload(BaseModel):
    scopes: list[str] = Field(default_factory=lambda: ["traces:write"])
    expires_at: datetime | None = None


class MembershipUpdatePayload(BaseModel):
    role: str = Field(pattern="^(owner|admin|member|viewer)$")
    status: str = Field(pattern="^(invited|active|suspended)$")


class OrganizationInvitationPayload(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    role: str = Field(default="member", pattern="^(admin|member|viewer)$")
    expires_in_hours: int = Field(default=168, ge=1, le=720)


class AcceptInvitationPayload(BaseModel):
    token: str = Field(min_length=32, max_length=128, pattern="^[A-Za-z0-9_-]+$")


class OrganizationCreatePayload(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    slug: str = Field(min_length=1, max_length=63, pattern="^[a-z0-9](?:[a-z0-9-]*[a-z0-9])?$")


class ProjectCreatePayload(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    slug: str = Field(min_length=1, max_length=63, pattern="^[a-z0-9](?:[a-z0-9-]*[a-z0-9])?$")
    environment: str = Field(default="production", min_length=1, max_length=32)


def _create_store(database_url: str | None, database_path: str | Path | None):
    if database_url:
        if not database_url.startswith(("postgresql://", "postgres://")):
            raise ValueError("AGENTTRACE_DATABASE_URL must use postgresql:// or postgres://")
        try:
            from .postgres_storage import PostgresTraceStore
        except ImportError as exc:
            raise RuntimeError(
                "PostgreSQL support requires: pip install agenttrace[postgres]"
            ) from exc
        return PostgresTraceStore(database_url)
    return TraceStore(database_path or os.getenv("AGENTTRACE_DATABASE", "data/agenttrace.db"))


def _load_project_keys(
    configured_key: str | None,
    project_keys: dict[str, str] | None,
) -> dict[str, str]:
    """Return credential -> project mapping; secrets are read from environment/config only."""
    if project_keys is None:
        project_keys = {}
        for item in os.getenv("AGENTTRACE_PROJECT_KEYS", "").split(","):
            if not item.strip():
                continue
            project, separator, secret = item.partition(":")
            if not separator or not project.strip() or not secret.strip():
                raise ValueError(
                    "AGENTTRACE_PROJECT_KEYS entries must use project_name:secret format"
                )
            project_keys[project.strip()] = secret.strip()

    credentials: dict[str, str] = {}
    for project, secret in project_keys.items():
        project_name = project.strip()
        if not project_name or not secret:
            raise ValueError("Project names and API keys must not be empty")
        if secret in credentials:
            raise ValueError("The same API key cannot be assigned to multiple projects")
        credentials[secret] = project_name

    if configured_key:
        existing = credentials.get(configured_key)
        if existing is not None and existing != "default":
            raise ValueError("AGENTTRACE_API_KEY conflicts with a project API key")
        credentials[configured_key] = "default"
    return credentials


def create_app(
    database_path: str | Path | None = None,
    api_key: str | None = None,
    project_keys: dict[str, str] | None = None,
    allow_anonymous: bool | None = None,
    redaction_patterns: list[str] | None = None,
    database_url: str | None = None,
    rate_limit_secret: str | None = None,
    public_signup_enabled: bool | None = None,
    email_sender: SMTPEmailSender | None = None,
) -> FastAPI:
    app = FastAPI(
        title="TracePilot API",
        version="0.2.0",
        description="Ingestion and query API for structured AI-agent execution traces.",
    )

    configured_key = api_key if api_key is not None else os.getenv("AGENTTRACE_API_KEY")
    credentials = _load_project_keys(configured_key, project_keys)
    if allow_anonymous is None:
        allow_anonymous = os.getenv("AGENTTRACE_ALLOW_ANONYMOUS") == "1"

    if public_signup_enabled is None:
        public_signup_enabled = os.getenv("AGENTTRACE_PUBLIC_SIGNUP_ENABLED") == "1"
    if public_signup_enabled and email_sender is None:
        email_sender = SMTPEmailSender.from_environment()
        if email_sender is None:
            raise ValueError(
                "Public signup requires a configured TLS SMTP email sender"
            )
    public_dashboard_origin = os.getenv(
        "AGENTTRACE_DASHBOARD_ORIGIN", "http://localhost:3000"
    )
    if public_signup_enabled:
        try:
            SMTPEmailSender.verification_url(
                "startup-validation-token", public_dashboard_origin
            )
        except ValueError as exc:
            raise ValueError(
                "Public signup requires a valid AGENTTRACE_DASHBOARD_ORIGIN"
            ) from exc

    if redaction_patterns is None:
        configured_patterns = os.getenv("AGENTTRACE_REDACTION_PATTERNS", "")
        try:
            parsed_patterns = json.loads(configured_patterns) if configured_patterns else []
        except json.JSONDecodeError as exc:
            raise ValueError("AGENTTRACE_REDACTION_PATTERNS must be a JSON array of regex strings") from exc
        if not isinstance(parsed_patterns, list) or not all(
            isinstance(pattern, str) for pattern in parsed_patterns
        ):
            raise ValueError("AGENTTRACE_REDACTION_PATTERNS must be a JSON array of regex strings")
        redaction_patterns = parsed_patterns
    app.state.redactor = TelemetryRedactor(redaction_patterns)

    configured_database_url = database_url or os.getenv("AGENTTRACE_DATABASE_URL")
    app.state.store = _create_store(configured_database_url, database_path)
    if hasattr(app.state.store, "pool"):
        from .tenant_repository import PostgresTenantRepository

        app.state.tenant_repository = PostgresTenantRepository(app.state.store)
    else:
        app.state.tenant_repository = SQLiteTenantRepository(app.state.store)
    app.state.tenant_auth = TenantAuthService(app.state.tenant_repository)
    stable_rate_limit_secret = (
        rate_limit_secret
        or os.getenv("AGENTTRACE_RATE_LIMIT_SECRET")
        or configured_key
        or (sorted(credentials)[0] if credentials else None)
        or secrets.token_urlsafe(32)
    )
    app.state.tenant_rate_limiter = TenantRateLimiter(
        app.state.tenant_repository, stable_rate_limit_secret
    )
    app.state.public_signup_enabled = bool(public_signup_enabled)
    app.state.email_sender = email_sender
    app.state.dashboard_origin = public_dashboard_origin
    app.state.tenant_telemetry = TenantTelemetryRepository(app.state.store)
    app.state.project_keys = TenantProjectKeyService(app.state.tenant_repository)
    app.state.tenant_audit = TenantAuditRepository(app.state.tenant_repository)
    if callable(getattr(app.state.store, "close", None)):
        app.add_event_handler("shutdown", app.state.store.close)

    origins = [
        item.strip()
        for item in os.getenv(
            "AGENTTRACE_CORS_ORIGINS",
            "http://localhost:3000",
        ).split(",")
        if item.strip()
    ]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-AgentTrace-Session"],
    )

    def require_project(
        authorization: Annotated[str | None, Header()] = None,
    ) -> str:
        if not credentials:
            if allow_anonymous:
                return "default"
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Server has no API key configured",
            )

        supplied = (authorization or "").encode()
        for secret, project in credentials.items():
            expected = f"Bearer {secret}".encode()
            if hmac.compare_digest(supplied, expected):
                return project
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing API key",
        )

    def require_user(
        session_token: Annotated[str | None, Header(alias="X-AgentTrace-Session")] = None,
    ) -> dict:
        user = app.state.tenant_auth.resolve_session(session_token)
        if user is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Valid user session required",
            )
        return user

    Project = Annotated[str, Depends(require_project)]
    User = Annotated[dict, Depends(require_user)]

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/api/v1/auth/signup", status_code=status.HTTP_202_ACCEPTED)
    def signup(
        payload: SignupPayload,
        response: Response,
        background_tasks: BackgroundTasks,
    ) -> dict[str, str]:
        response.headers["Cache-Control"] = "no-store"
        if not app.state.public_signup_enabled or app.state.email_sender is None:
            raise HTTPException(status_code=404, detail="Signup is not enabled")
        try:
            app.state.tenant_rate_limiter.check(
                "auth-signup-email",
                payload.email,
                max_attempts=3,
                window_seconds=3600,
            )
        except RateLimitExceeded as exc:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many signup requests. Try again later.",
                headers={
                    "Retry-After": str(exc.retry_after_seconds),
                    "Cache-Control": "no-store",
                },
            ) from exc

        generic_message = (
            "If this address can be registered, a verification link will be sent."
        )
        user = app.state.tenant_repository.get_or_create_pending_user(payload.email)
        if user["status"] != "pending_verification":
            return {"message": generic_message}

        raw_token = secrets.token_urlsafe(32)
        token_hash = hashlib.sha256(raw_token.encode("ascii")).hexdigest()
        expires_at = datetime.now(timezone.utc) + timedelta(minutes=30)
        verification = app.state.tenant_repository.create_email_verification(
            user["id"], token_hash, expires_at
        )
        if verification is None:
            return {"message": generic_message}
        background_tasks.add_task(
            _deliver_verification_email,
            app.state.email_sender,
            app.state.tenant_repository,
            user["email_normalized"],
            raw_token,
            app.state.dashboard_origin,
            token_hash,
        )
        return {"message": generic_message}

    @app.post("/api/v1/auth/verify-email")
    def verify_email(payload: VerifyEmailPayload, response: Response) -> dict[str, bool]:
        response.headers["Cache-Control"] = "no-store"
        if not app.state.public_signup_enabled:
            raise HTTPException(status_code=404, detail="Email verification is not enabled")
        try:
            app.state.tenant_rate_limiter.check(
                "auth-email-verification",
                payload.token,
                max_attempts=10,
                window_seconds=900,
            )
        except RateLimitExceeded as exc:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many verification attempts. Try again later.",
                headers={
                    "Retry-After": str(exc.retry_after_seconds),
                    "Cache-Control": "no-store",
                },
            ) from exc
        token_hash = hashlib.sha256(payload.token.encode("ascii")).hexdigest()
        now = datetime.now(timezone.utc)
        if not app.state.tenant_repository.email_verification_token_is_valid(
            token_hash, now
        ):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Verification link is invalid, expired, or already used",
            )
        try:
            user = app.state.tenant_repository.consume_email_verification(
                token_hash,
                hash_password(payload.password),
                now,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        if user is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Verification link is invalid, expired, or already used",
            )
        return {"verified": True}

    @app.post("/api/v1/auth/login")
    def login(payload: LoginPayload, response: Response) -> dict:
        response.headers["Cache-Control"] = "no-store"
        try:
            app.state.tenant_rate_limiter.check(
                "auth-login-email",
                payload.email,
                max_attempts=10,
                window_seconds=900,
            )
        except RateLimitExceeded as exc:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many login attempts. Try again later.",
                headers={"Retry-After": str(exc.retry_after_seconds), "Cache-Control": "no-store"},
            ) from exc
        try:
            user, session_token = app.state.tenant_auth.authenticate(
                payload.email, payload.password
            )
        except AuthenticationError as exc:
            target = app.state.tenant_repository.get_user_by_email(payload.email)
            if target:
                for organization in app.state.tenant_repository.list_user_organizations(target["id"]):
                    app.state.tenant_audit.record(
                        organization["id"], "auth.login_failed", "user_account",
                        resource_id=target["id"], metadata={"reason": "invalid_credentials"},
                    )
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password",
            ) from exc
        for organization in app.state.tenant_repository.list_user_organizations(user["id"]):
            app.state.tenant_audit.record(
                organization["id"], "auth.login_succeeded", "user_session",
                actor_user_id=user["id"], metadata={"method": "credentials"},
            )
        return {"user": user, "session_token": session_token}

    @app.get("/api/v1/auth/me")
    def current_user(user: User, response: Response) -> dict:
        response.headers["Cache-Control"] = "no-store"
        organizations = app.state.tenant_repository.list_user_organizations(user["id"])
        return {"user": user, "organizations": organizations}

    @app.post("/api/v1/organizations", status_code=status.HTTP_201_CREATED)
    def create_organization(
        payload: OrganizationCreatePayload, user: User, response: Response
    ) -> dict:
        repository = app.state.tenant_repository
        if repository.get_organization_by_slug(payload.slug):
            raise HTTPException(status_code=409, detail="Organization slug is already in use")
        try:
            organization = repository.create_organization_with_owner(
                payload.name, payload.slug, user["id"]
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        app.state.tenant_audit.record(
            organization["id"], "organization.created", "organization",
            actor_user_id=user["id"], resource_id=organization["id"],
        )
        response.headers["Cache-Control"] = "no-store"
        return {
            "organization": organization,
            "membership": {"role": "owner", "status": "active"},
        }

    @app.post(
        "/api/v1/organizations/{organization_id}/projects",
        status_code=status.HTTP_201_CREATED,
    )
    def create_organization_project(
        organization_id: str,
        payload: ProjectCreatePayload,
        user: User,
        response: Response,
    ) -> dict:
        repository = app.state.tenant_repository
        organization = repository.get_organization(organization_id)
        if not organization or organization["status"] != "active":
            raise HTTPException(status_code=404, detail="Organization not found")
        membership = repository.get_membership(organization_id, user["id"])
        if not has_permission(membership, "projects:create"):
            raise HTTPException(status_code=403, detail="Organization access denied")
        if any(
            project["slug"] == payload.slug
            for project in repository.list_projects(organization_id)
        ):
            raise HTTPException(status_code=409, detail="Project slug is already in use")
        try:
            project = repository.create_project(
                organization_id, payload.name, payload.slug,
                environment=payload.environment,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        app.state.tenant_audit.record(
            organization_id, "project.created", "project",
            actor_user_id=user["id"], resource_id=project["id"],
            metadata={"environment": project["environment"]},
        )
        response.headers["Cache-Control"] = "no-store"
        return {"project": project}

    @app.post("/api/v1/auth/logout")
    def logout(
        response: Response,
        session_token: Annotated[str | None, Header(alias="X-AgentTrace-Session")] = None,
    ) -> dict[str, bool]:
        response.headers["Cache-Control"] = "no-store"
        user = app.state.tenant_auth.resolve_session(session_token)
        if user:
            for organization in app.state.tenant_repository.list_user_organizations(user["id"]):
                app.state.tenant_audit.record(
                    organization["id"], "auth.logout", "user_session",
                    actor_user_id=user["id"],
                )
        app.state.tenant_auth.revoke_session(session_token)
        return {"ok": True}

    @app.post(
        "/api/v1/organizations/{organization_id}/invitations",
        status_code=status.HTTP_201_CREATED,
    )
    def create_organization_invitation(
        organization_id: str,
        payload: OrganizationInvitationPayload,
        user: User,
        response: Response,
    ) -> dict:
        repository = app.state.tenant_repository
        organization = repository.get_organization(organization_id)
        if not organization or organization["status"] != "active":
            raise HTTPException(status_code=404, detail="Organization not found")
        membership = repository.get_membership(organization_id, user["id"])
        if not has_permission(membership, "members:manage"):
            raise HTTPException(status_code=403, detail="Organization access denied")
        if membership["role"] != "owner" and payload.role == "admin":
            raise HTTPException(status_code=403, detail="Only owners can invite administrators")
        email = payload.email.strip().lower()
        existing_user = repository.get_user_by_email(email)
        if existing_user and repository.get_membership(organization_id, existing_user["id"]):
            raise HTTPException(status_code=409, detail="User already belongs to this organization")
        raw_token = secrets.token_urlsafe(32)
        expires_at = datetime.now(timezone.utc) + timedelta(hours=payload.expires_in_hours)
        try:
            invitation = repository.create_invitation(
                organization_id, email, payload.role,
                hashlib.sha256(raw_token.encode("ascii")).hexdigest(),
                expires_at, user["id"],
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        app.state.tenant_audit.record(
            organization_id, "organization_invitation.created", "organization_invitation",
            actor_user_id=user["id"], resource_id=invitation["id"],
            metadata={"role": payload.role},
        )
        response.headers["Cache-Control"] = "no-store"
        return {
            "id": invitation["id"], "email": email, "role": payload.role,
            "expires_at": invitation["expires_at"], "token": raw_token,
        }

    @app.delete(
        "/api/v1/organizations/{organization_id}/invitations/{invitation_id}"
    )
    def revoke_organization_invitation(
        organization_id: str, invitation_id: str, user: User, response: Response
    ) -> dict[str, bool]:
        repository = app.state.tenant_repository
        organization = repository.get_organization(organization_id)
        if not organization or organization["status"] != "active":
            raise HTTPException(status_code=404, detail="Organization not found")
        membership = repository.get_membership(organization_id, user["id"])
        if not has_permission(membership, "members:manage"):
            raise HTTPException(status_code=403, detail="Organization access denied")
        revoked = repository.revoke_invitation(
            organization_id, invitation_id, datetime.now(timezone.utc)
        )
        if not revoked:
            raise HTTPException(status_code=404, detail="Pending invitation not found")
        app.state.tenant_audit.record(
            organization_id, "organization_invitation.revoked", "organization_invitation",
            actor_user_id=user["id"], resource_id=invitation_id,
        )
        response.headers["Cache-Control"] = "no-store"
        return {"revoked": True}

    @app.post("/api/v1/invitations/accept")
    def accept_organization_invitation(
        payload: AcceptInvitationPayload, user: User, response: Response
    ) -> dict:
        token_hash = hashlib.sha256(payload.token.encode("ascii")).hexdigest()
        try:
            accepted = app.state.tenant_repository.accept_invitation(
                token_hash, user["id"], user["email_normalized"], datetime.now(timezone.utc)
            )
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        if accepted is None:
            raise HTTPException(
                status_code=404,
                detail="Invitation is invalid, expired, revoked, or belongs to another account",
            )
        app.state.tenant_audit.record(
            accepted["organization_id"], "organization_invitation.accepted",
            "organization_invitation", actor_user_id=user["id"],
            resource_id=accepted["invitation_id"], metadata={"role": accepted["role"]},
        )
        response.headers["Cache-Control"] = "no-store"
        return {
            "organization_id": accepted["organization_id"],
            "role": accepted["role"],
            "membership_status": "active",
        }

    @app.patch("/api/v1/organizations/{organization_id}/members/{target_user_id}")
    def update_organization_member(
        organization_id: str,
        target_user_id: str,
        payload: MembershipUpdatePayload,
        user: User,
        response: Response,
    ) -> dict:
        repository = app.state.tenant_repository
        organization = repository.get_organization(organization_id)
        if not organization or organization["status"] != "active":
            raise HTTPException(status_code=404, detail="Organization not found")
        actor_membership = repository.get_membership(organization_id, user["id"])
        if not has_permission(actor_membership, "members:manage"):
            raise HTTPException(status_code=403, detail="Organization access denied")
        if target_user_id == user["id"]:
            raise HTTPException(status_code=409, detail="Members cannot change their own membership")
        target = repository.get_membership(organization_id, target_user_id)
        if target is None:
            raise HTTPException(status_code=404, detail="Organization member not found")
        if actor_membership["role"] != "owner" and (
            target["role"] in {"owner", "admin"} or payload.role in {"owner", "admin"}
        ):
            raise HTTPException(status_code=403, detail="Only owners can manage owner/admin roles")
        if target["role"] == "owner" and target["status"] == "active" and (
            payload.role != "owner" or payload.status != "active"
        ):
            active_owners = sum(
                member["role"] == "owner" and member["status"] == "active"
                for member in repository.list_members(organization_id)
            )
            if active_owners <= 1:
                raise HTTPException(status_code=409, detail="An organization must retain an active owner")
        try:
            updated = repository.update_membership(
                organization_id, target_user_id, role=payload.role, status=payload.status
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        if updated is None:
            raise HTTPException(status_code=404, detail="Organization member not found")
        changed = {
            field: {"from": target[field], "to": updated[field]}
            for field in ("role", "status") if target[field] != updated[field]
        }
        if changed:
            app.state.tenant_audit.record(
                organization_id, "organization_member.updated", "organization_membership",
                actor_user_id=user["id"], resource_id=target_user_id,
                metadata=changed,
            )
        response.headers["Cache-Control"] = "no-store"
        return updated

    @app.get("/api/v1/organizations/{organization_id}/audit-events")
    def list_tenant_audit_events(
        organization_id: str,
        user: User,
        response: Response,
        limit: Annotated[int, Query(ge=1, le=200)] = 50,
        before_id: Annotated[int | None, Query(ge=1)] = None,
    ) -> list[dict]:
        organization = app.state.tenant_repository.get_organization(organization_id)
        if not organization or organization["status"] != "active":
            raise HTTPException(status_code=404, detail="Organization not found")
        membership = app.state.tenant_repository.get_membership(organization_id, user["id"])
        if not has_permission(membership, "organization:manage"):
            raise HTTPException(status_code=403, detail="Organization access denied")
        response.headers["Cache-Control"] = "no-store"
        return app.state.tenant_audit.list_events(
            organization_id, limit=limit, before_id=before_id
        )

    def authorize_tenant_project(
        user: dict, organization_id: str, project_id: str,
        permission: str = "traces:read",
    ) -> tuple[str, str]:
        repository = app.state.tenant_repository
        organization = repository.get_organization(organization_id)
        membership = repository.get_membership(organization_id, user["id"])
        if not organization or organization["status"] != "active":
            raise HTTPException(status_code=404, detail="Project not found")
        if not has_permission(membership, permission):
            raise HTTPException(status_code=403, detail="Organization access denied")
        project = repository.get_project(organization_id, project_id)
        if not project or project["status"] != "active":
            raise HTTPException(status_code=404, detail="Project not found")
        return organization_id, project_id

    @app.get("/api/v1/organizations/{organization_id}/projects")
    def list_tenant_projects(
        organization_id: str, user: User, response: Response
    ) -> list[dict]:
        repository = app.state.tenant_repository
        organization = repository.get_organization(organization_id)
        if not organization or organization["status"] != "active":
            raise HTTPException(status_code=404, detail="Organization not found")
        membership = repository.get_membership(organization_id, user["id"])
        if not has_permission(membership, "traces:read"):
            raise HTTPException(status_code=403, detail="Organization access denied")
        response.headers["Cache-Control"] = "no-store"
        return [
            project
            for project in repository.list_projects(organization_id)
            if project["status"] == "active"
        ]

    @app.get("/api/v1/organizations/{organization_id}/projects/{project_id}/traces")
    def list_tenant_traces(
        organization_id: str,
        project_id: str,
        user: User,
        limit: Annotated[int, Query(ge=1, le=200)] = 50,
        trace_status: Annotated[str | None, Query(alias="status")] = None,
    ) -> list[dict]:
        org_id, proj_id = authorize_tenant_project(user, organization_id, project_id)
        return app.state.tenant_telemetry.list_traces(
            org_id, proj_id, limit=limit, status=trace_status
        )

    @app.get("/api/v1/organizations/{organization_id}/projects/{project_id}/traces/{trace_id}")
    def get_tenant_trace(
        organization_id: str, project_id: str, trace_id: str, user: User
    ) -> dict:
        org_id, proj_id = authorize_tenant_project(user, organization_id, project_id)
        trace = app.state.tenant_telemetry.get_trace(org_id, proj_id, trace_id)
        if trace is None:
            raise HTTPException(status_code=404, detail="Trace not found")
        return trace

    @app.get("/api/v1/organizations/{organization_id}/projects/{project_id}/stats")
    def get_tenant_stats(
        organization_id: str, project_id: str, user: User
    ) -> dict:
        org_id, proj_id = authorize_tenant_project(user, organization_id, project_id)
        return app.state.tenant_telemetry.stats(org_id, proj_id)

    @app.post(
        "/api/v1/organizations/{organization_id}/projects/{project_id}/keys",
        status_code=status.HTTP_201_CREATED,
    )
    def create_tenant_project_key(
        organization_id: str,
        project_id: str,
        payload: ProjectKeyPayload,
        user: User,
        response: Response,
    ) -> dict:
        authorize_tenant_project(
            user, organization_id, project_id, permission="keys:manage"
        )
        try:
            record, raw_key = app.state.project_keys.issue(
                organization_id,
                project_id,
                scopes=payload.scopes,
                expires_at=payload.expires_at,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        app.state.tenant_audit.record(
            organization_id, "project_key.created", "project_key",
            actor_user_id=user["id"], project_id=project_id,
            resource_id=record["id"], metadata={"scopes": record["scopes"]},
        )
        response.headers["Cache-Control"] = "no-store"
        return {
            "id": record["id"],
            "key_prefix": record["key_prefix"],
            "scopes": record["scopes"],
            "expires_at": record["expires_at"],
            "secret": raw_key,
        }

    @app.get("/api/v1/organizations/{organization_id}/projects/{project_id}/keys")
    def list_tenant_project_keys(
        organization_id: str,
        project_id: str,
        user: User,
        response: Response,
    ) -> list[dict]:
        authorize_tenant_project(
            user, organization_id, project_id, permission="keys:manage"
        )
        response.headers["Cache-Control"] = "no-store"
        return list_project_keys(
            app.state.tenant_repository, organization_id, project_id
        )

    @app.delete(
        "/api/v1/organizations/{organization_id}/projects/{project_id}/keys/{key_id}"
    )
    def revoke_tenant_project_key(
        organization_id: str, project_id: str, key_id: str, user: User
    ) -> dict[str, bool]:
        authorize_tenant_project(
            user, organization_id, project_id, permission="keys:manage"
        )
        revoked = app.state.project_keys.revoke(
            organization_id, project_id, key_id
        )
        if not revoked:
            raise HTTPException(status_code=404, detail="Project key not found")
        app.state.tenant_audit.record(
            organization_id, "project_key.revoked", "project_key",
            actor_user_id=user["id"], project_id=project_id, resource_id=key_id,
        )
        return {"revoked": True}

    @app.post("/api/v1/tenant/traces", status_code=status.HTTP_201_CREATED)
    def ingest_tenant_trace(
        trace: TracePayload,
        authorization: Annotated[str | None, Header()] = None,
    ) -> dict[str, str]:
        scheme, separator, raw_key = (authorization or "").partition(" ")
        if not separator or scheme.lower() != "bearer":
            raise HTTPException(status_code=401, detail="Valid project key required")
        try:
            scope = app.state.project_keys.authenticate(raw_key)
        except ProjectKeyError as exc:
            raise HTTPException(status_code=401, detail="Invalid project key") from exc
        sanitized_trace = app.state.redactor.redact(trace.model_dump())
        app.state.tenant_telemetry.save_trace(
            scope["organization_id"], scope["project_id"], sanitized_trace
        )
        app.state.tenant_audit.record(
            scope["organization_id"], "tenant_trace.ingested", "trace",
            project_id=scope["project_id"], resource_id=trace.trace_id,
            metadata={"status": trace.status},
        )
        return {"trace_id": trace.trace_id, "status": "stored"}

    @app.post("/api/v1/traces", status_code=status.HTTP_201_CREATED)
    def ingest_trace(trace: TracePayload, project: Project) -> dict[str, str]:
        try:
            sanitized_trace = app.state.redactor.redact(trace.model_dump())
            app.state.store.save_trace(sanitized_trace, project)
        except PermissionError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return {"trace_id": trace.trace_id, "status": "stored"}

    @app.get("/api/v1/traces")
    def list_traces(
        project: Project,
        limit: Annotated[int, Query(ge=1, le=200)] = 50,
        trace_status: Annotated[str | None, Query(alias="status")] = None,
    ) -> list[dict]:
        return app.state.store.list_traces(
            limit=limit,
            status=trace_status,
            project=project,
        )

    @app.get("/api/v1/traces/{trace_id}")
    def trace_detail(trace_id: str, project: Project) -> dict:
        trace = app.state.store.get_trace(trace_id, project)
        if trace is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Trace not found",
            )
        return trace

    @app.get("/api/v1/stats")
    def stats(project: Project) -> dict:
        return app.state.store.stats(project)

    @app.get("/api/v1/diagnostics")
    def diagnostics(
        project: Project,
        limit: Annotated[int, Query(ge=1, le=200)] = 50,
    ) -> dict:
        summaries = app.state.store.list_traces(limit=limit, project=project)
        payloads = []
        for summary in summaries:
            payload = app.state.store.get_trace(summary["trace_id"], project)
            if payload is not None:
                payloads.append(payload)
        return diagnostic_report(payloads)

    return app


app = create_app()
