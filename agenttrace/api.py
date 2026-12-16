import hmac
import json
import os
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException, Query, status
from fastapi.middleware.cors import CORSMiddleware

from .diagnostic_report import diagnostic_report
from .redaction import TelemetryRedactor
from .schemas import TracePayload
from .storage import TraceStore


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
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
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

    Project = Annotated[str, Depends(require_project)]

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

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
