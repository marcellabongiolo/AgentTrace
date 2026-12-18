from __future__ import annotations

from typing import Any

from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool


_MIGRATIONS: tuple[tuple[int, tuple[str, ...]], ...] = (
    (1, (
        """
        CREATE TABLE IF NOT EXISTS traces (
            trace_id TEXT NOT NULL,
            project TEXT NOT NULL DEFAULT 'default',
            name TEXT NOT NULL,
            start_time DOUBLE PRECISION NOT NULL,
            end_time DOUBLE PRECISION,
            duration DOUBLE PRECISION,
            status TEXT NOT NULL,
            error TEXT,
            span_count INTEGER NOT NULL,
            payload_json JSONB NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (project, trace_id)
        );
        """,
        "CREATE INDEX IF NOT EXISTS idx_traces_status ON traces(status)",
        "CREATE INDEX IF NOT EXISTS idx_traces_project_created "
        "ON traces(project, created_at DESC)",
    )),
    (2, (
        """
        CREATE TABLE IF NOT EXISTS organizations (
            id UUID PRIMARY KEY,
            name TEXT NOT NULL,
            slug TEXT NOT NULL UNIQUE,
            status TEXT NOT NULL DEFAULT 'active'
                CHECK (status IN ('active', 'suspended')),
            created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS users (
            id UUID PRIMARY KEY,
            email_normalized TEXT NOT NULL UNIQUE,
            password_hash TEXT,
            status TEXT NOT NULL DEFAULT 'pending_verification'
                CHECK (status IN ('pending_verification', 'active', 'disabled')),
            email_verified_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS organization_memberships (
            organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
            user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            role TEXT NOT NULL CHECK (role IN ('owner', 'admin', 'member', 'viewer')),
            status TEXT NOT NULL DEFAULT 'invited'
                CHECK (status IN ('invited', 'active', 'suspended')),
            created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (organization_id, user_id)
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS projects (
            id UUID PRIMARY KEY,
            organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE RESTRICT,
            name TEXT NOT NULL,
            slug TEXT NOT NULL,
            environment TEXT NOT NULL DEFAULT 'production',
            status TEXT NOT NULL DEFAULT 'active'
                CHECK (status IN ('active', 'suspended', 'archived')),
            created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE (organization_id, slug),
            UNIQUE (organization_id, id)
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS project_keys (
            id UUID PRIMARY KEY,
            organization_id UUID NOT NULL,
            project_id UUID NOT NULL,
            key_prefix TEXT NOT NULL,
            secret_hash TEXT NOT NULL UNIQUE,
            scopes TEXT[] NOT NULL DEFAULT ARRAY['traces:write']::TEXT[],
            created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
            expires_at TIMESTAMPTZ,
            revoked_at TIMESTAMPTZ,
            last_used_at TIMESTAMPTZ,
            FOREIGN KEY (organization_id, project_id)
                REFERENCES projects(organization_id, id) ON DELETE CASCADE
        )
        """,
        "CREATE INDEX IF NOT EXISTS idx_memberships_user "
        "ON organization_memberships(user_id, status)",
        "CREATE INDEX IF NOT EXISTS idx_projects_org_status "
        "ON projects(organization_id, status)",
        "CREATE INDEX IF NOT EXISTS idx_project_keys_project "
        "ON project_keys(organization_id, project_id)",
    )),
    (3, (
        """
        CREATE TABLE IF NOT EXISTS user_sessions (
            id UUID PRIMARY KEY,
            user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            token_hash TEXT NOT NULL UNIQUE,
            expires_at TIMESTAMPTZ NOT NULL,
            revoked_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
            last_used_at TIMESTAMPTZ
        )
        """,
        "CREATE INDEX IF NOT EXISTS idx_user_sessions_user_expiry "
        "ON user_sessions(user_id, expires_at)",
    )),
    (4, (
        """
        CREATE TABLE IF NOT EXISTS tenant_traces (
            organization_id UUID NOT NULL,
            project_id UUID NOT NULL,
            trace_id TEXT NOT NULL,
            name TEXT NOT NULL,
            start_time DOUBLE PRECISION NOT NULL,
            end_time DOUBLE PRECISION,
            duration DOUBLE PRECISION,
            status TEXT NOT NULL,
            error TEXT,
            span_count INTEGER NOT NULL,
            payload_json JSONB NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (organization_id, project_id, trace_id),
            FOREIGN KEY (organization_id, project_id)
                REFERENCES projects(organization_id, id) ON DELETE CASCADE
        )
        """,
        "CREATE INDEX IF NOT EXISTS idx_tenant_traces_project_created "
        "ON tenant_traces(organization_id, project_id, created_at DESC)",
    )),
    (5, (
        """
        CREATE TABLE IF NOT EXISTS audit_events (
            id BIGSERIAL PRIMARY KEY,
            organization_id UUID NOT NULL,
            project_id UUID,
            actor_user_id UUID,
            event_type TEXT NOT NULL,
            resource_type TEXT NOT NULL,
            resource_id TEXT,
            metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
            created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """,
        "CREATE INDEX IF NOT EXISTS idx_audit_events_org_created "
        "ON audit_events(organization_id, created_at DESC, id DESC)",
    )),
    (6, (
        """
        CREATE TABLE IF NOT EXISTS organization_invitations (
            id UUID PRIMARY KEY,
            organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
            email_normalized TEXT NOT NULL,
            role TEXT NOT NULL CHECK (role IN ('admin', 'member', 'viewer')),
            token_hash TEXT NOT NULL UNIQUE,
            expires_at TIMESTAMPTZ NOT NULL,
            accepted_at TIMESTAMPTZ,
            revoked_at TIMESTAMPTZ,
            created_by UUID REFERENCES users(id) ON DELETE SET NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """,
        "CREATE INDEX IF NOT EXISTS idx_org_invitations_org_created "
        "ON organization_invitations(organization_id, created_at DESC)",
        "CREATE INDEX IF NOT EXISTS idx_org_invitations_email "
        "ON organization_invitations(email_normalized, expires_at)",
    )),
    (7, (
        """
        CREATE TABLE IF NOT EXISTS auth_rate_limit_buckets (
            bucket_key TEXT PRIMARY KEY,
            window_started_at BIGINT NOT NULL,
            attempt_count INTEGER NOT NULL CHECK (attempt_count > 0),
            updated_at BIGINT NOT NULL
        )
        """,
        "CREATE INDEX IF NOT EXISTS idx_auth_rate_limit_updated "
        "ON auth_rate_limit_buckets(updated_at)",
    )),
    (8, (
        """
        CREATE TABLE IF NOT EXISTS email_verification_tokens (
            id UUID PRIMARY KEY,
            user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            token_hash TEXT NOT NULL UNIQUE,
            expires_at TIMESTAMPTZ NOT NULL,
            used_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """,
        "CREATE INDEX IF NOT EXISTS idx_email_verification_user_expiry "
        "ON email_verification_tokens(user_id, expires_at)",
    )),
    (9, (
        """
        CREATE TABLE IF NOT EXISTS password_reset_tokens (
            id UUID PRIMARY KEY,
            user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            token_hash TEXT NOT NULL UNIQUE,
            expires_at TIMESTAMPTZ NOT NULL,
            used_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """,
        "CREATE INDEX IF NOT EXISTS idx_password_reset_user_expiry "
        "ON password_reset_tokens(user_id, expires_at)",
    )),
    (10, (
        "ALTER TABLE email_verification_tokens ADD COLUMN IF NOT EXISTS "
        "organization_name TEXT NOT NULL DEFAULT 'My Organization'",
    )),
)


class PostgresTraceStore:
    """Pooled PostgreSQL implementation of the TraceStore persistence contract."""

    def __init__(
        self, dsn: str, *, min_pool_size: int = 1, max_pool_size: int = 10
    ) -> None:
        if not dsn.startswith(("postgresql://", "postgres://")):
            raise ValueError("PostgreSQL DSN must use postgresql:// or postgres://")
        if min_pool_size < 0 or max_pool_size < 1 or min_pool_size > max_pool_size:
            raise ValueError("Invalid PostgreSQL connection pool size")
        self.dsn = dsn
        self.pool = ConnectionPool(
            conninfo=dsn,
            min_size=min_pool_size,
            max_size=max_pool_size,
            kwargs={"row_factory": dict_row},
            open=True,
        )
        try:
            self._initialize()
        except Exception:
            self.pool.close()
            raise

    def _initialize(self) -> None:
        with self.pool.connection() as connection:
            connection.execute("SELECT pg_advisory_xact_lock(731942681)")
            connection.execute("""
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    version INTEGER PRIMARY KEY,
                    applied_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
            """)
            applied = {
                row["version"]
                for row in connection.execute(
                    "SELECT version FROM schema_migrations"
                ).fetchall()
            }
            for version, sql in _MIGRATIONS:
                if version in applied:
                    continue
                for statement in sql:
                    connection.execute(statement)
                connection.execute(
                    "INSERT INTO schema_migrations (version) VALUES (%s)",
                    (version,),
                )

    def close(self) -> None:
        """Close the connection pool during application shutdown."""
        self.pool.close()

    def save_trace(self, trace: dict[str, Any], project: str = "default") -> None:
        with self.pool.connection() as connection:
            connection.execute("""
                INSERT INTO traces (
                    trace_id, project, name, start_time, end_time, duration,
                    status, error, span_count, payload_json
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (project, trace_id) DO UPDATE SET
                    name = EXCLUDED.name, start_time = EXCLUDED.start_time,
                    end_time = EXCLUDED.end_time, duration = EXCLUDED.duration,
                    status = EXCLUDED.status, error = EXCLUDED.error,
                    span_count = EXCLUDED.span_count, payload_json = EXCLUDED.payload_json
            """, (
                trace["trace_id"], project, trace["name"], trace["start_time"],
                trace.get("end_time"), trace.get("duration"), trace["status"],
                trace.get("error"), len(trace.get("spans", [])), Jsonb(trace),
            ))

    def list_traces(
        self, limit: int = 50, status: str | None = None, project: str = "default"
    ) -> list[dict[str, Any]]:
        query = """
            SELECT trace_id, name, start_time, end_time, duration,
                   status, error, span_count, created_at
            FROM traces WHERE project = %s
        """
        params: list[Any] = [project]
        if status:
            query += " AND status = %s"
            params.append(status)
        query += " ORDER BY created_at DESC, trace_id DESC LIMIT %s"
        params.append(limit)
        with self.pool.connection() as connection:
            return list(connection.execute(query, params).fetchall())

    def get_trace(self, trace_id: str, project: str = "default") -> dict[str, Any] | None:
        with self.pool.connection() as connection:
            row = connection.execute(
                "SELECT payload_json FROM traces WHERE trace_id = %s AND project = %s",
                (trace_id, project),
            ).fetchone()
        return row["payload_json"] if row else None

    def stats(self, project: str = "default") -> dict[str, Any]:
        with self.pool.connection() as connection:
            row = connection.execute("""
                SELECT COUNT(*) AS trace_count,
                       COUNT(*) FILTER (WHERE status = 'error') AS error_count,
                       COALESCE(AVG(duration), 0) AS avg_duration,
                       COALESCE(SUM(span_count), 0) AS span_count
                FROM traces WHERE project = %s
            """, (project,)).fetchone()
        trace_count = int(row["trace_count"])
        error_count = int(row["error_count"])
        return {
            "trace_count": trace_count,
            "error_count": error_count,
            "error_rate": round(error_count / trace_count, 4) if trace_count else 0.0,
            "avg_duration": round(float(row["avg_duration"] or 0.0), 6),
            "span_count": int(row["span_count"] or 0),
        }
