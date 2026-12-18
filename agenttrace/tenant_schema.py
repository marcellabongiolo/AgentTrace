"""Versioned tenant-identity schema shared by the SQLite backend.

This migration creates the relational foundation only. It deliberately does not
create users or organizations from legacy API keys, nor does it change telemetry
ownership or expose account-management endpoints.
"""

from __future__ import annotations

import sqlite3


_SQLITE_MIGRATIONS: tuple[tuple[int, tuple[str, ...]], ...] = (
    (1, (
        """
        CREATE TABLE IF NOT EXISTS organizations (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            slug TEXT NOT NULL UNIQUE,
            status TEXT NOT NULL DEFAULT 'active'
                CHECK (status IN ('active', 'suspended')),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS users (
            id TEXT PRIMARY KEY,
            email_normalized TEXT NOT NULL UNIQUE,
            password_hash TEXT,
            status TEXT NOT NULL DEFAULT 'pending_verification'
                CHECK (status IN ('pending_verification', 'active', 'disabled')),
            email_verified_at TEXT,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS organization_memberships (
            organization_id TEXT NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
            user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            role TEXT NOT NULL CHECK (role IN ('owner', 'admin', 'member', 'viewer')),
            status TEXT NOT NULL DEFAULT 'invited'
                CHECK (status IN ('invited', 'active', 'suspended')),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (organization_id, user_id)
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS projects (
            id TEXT PRIMARY KEY,
            organization_id TEXT NOT NULL REFERENCES organizations(id) ON DELETE RESTRICT,
            name TEXT NOT NULL,
            slug TEXT NOT NULL,
            environment TEXT NOT NULL DEFAULT 'production',
            status TEXT NOT NULL DEFAULT 'active'
                CHECK (status IN ('active', 'suspended', 'archived')),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE (organization_id, slug),
            UNIQUE (organization_id, id)
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS project_keys (
            id TEXT PRIMARY KEY,
            organization_id TEXT NOT NULL,
            project_id TEXT NOT NULL,
            key_prefix TEXT NOT NULL,
            secret_hash TEXT NOT NULL UNIQUE,
            scopes_json TEXT NOT NULL DEFAULT '["traces:write"]',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            expires_at TEXT,
            revoked_at TEXT,
            last_used_at TEXT,
            FOREIGN KEY (organization_id, project_id)
                REFERENCES projects(organization_id, id) ON DELETE CASCADE
        )
        """,
        "CREATE INDEX IF NOT EXISTS idx_memberships_user ON organization_memberships(user_id, status)",
        "CREATE INDEX IF NOT EXISTS idx_projects_org_status ON projects(organization_id, status)",
        "CREATE INDEX IF NOT EXISTS idx_project_keys_project ON project_keys(organization_id, project_id)",
    )),
    (2, (
        """
        CREATE TABLE IF NOT EXISTS user_sessions (
            id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            token_hash TEXT NOT NULL UNIQUE,
            expires_at TEXT NOT NULL,
            revoked_at TEXT,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            last_used_at TEXT
        )
        """,
        "CREATE INDEX IF NOT EXISTS idx_user_sessions_user_expiry "
        "ON user_sessions(user_id, expires_at)",
    )),
    (3, (
        """
        CREATE TABLE IF NOT EXISTS tenant_traces (
            organization_id TEXT NOT NULL,
            project_id TEXT NOT NULL,
            trace_id TEXT NOT NULL,
            name TEXT NOT NULL,
            start_time REAL NOT NULL,
            end_time REAL,
            duration REAL,
            status TEXT NOT NULL,
            error TEXT,
            span_count INTEGER NOT NULL,
            payload_json TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (organization_id, project_id, trace_id),
            FOREIGN KEY (organization_id, project_id)
                REFERENCES projects(organization_id, id) ON DELETE CASCADE
        )
        """,
        "CREATE INDEX IF NOT EXISTS idx_tenant_traces_project_created "
        "ON tenant_traces(organization_id, project_id, created_at)",
    )),
    (4, (
        """
        CREATE TABLE IF NOT EXISTS audit_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            organization_id TEXT NOT NULL,
            project_id TEXT,
            actor_user_id TEXT,
            event_type TEXT NOT NULL,
            resource_type TEXT NOT NULL,
            resource_id TEXT,
            metadata_json TEXT NOT NULL DEFAULT '{}',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """,
        "CREATE INDEX IF NOT EXISTS idx_audit_events_org_created "
        "ON audit_events(organization_id, created_at DESC, id DESC)",
    )),
    (5, (
        """
        CREATE TABLE IF NOT EXISTS organization_invitations (
            id TEXT PRIMARY KEY,
            organization_id TEXT NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
            email_normalized TEXT NOT NULL,
            role TEXT NOT NULL CHECK (role IN ('admin', 'member', 'viewer')),
            token_hash TEXT NOT NULL UNIQUE,
            expires_at TEXT NOT NULL,
            accepted_at TEXT,
            revoked_at TEXT,
            created_by TEXT REFERENCES users(id) ON DELETE SET NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """,
        "CREATE INDEX IF NOT EXISTS idx_org_invitations_org_created "
        "ON organization_invitations(organization_id, created_at DESC)",
        "CREATE INDEX IF NOT EXISTS idx_org_invitations_email "
        "ON organization_invitations(email_normalized, expires_at)",
    )),
    (6, (
        """
        CREATE TABLE IF NOT EXISTS auth_rate_limit_buckets (
            bucket_key TEXT PRIMARY KEY,
            window_started_at INTEGER NOT NULL,
            attempt_count INTEGER NOT NULL CHECK (attempt_count > 0),
            updated_at INTEGER NOT NULL
        )
        """,
        "CREATE INDEX IF NOT EXISTS idx_auth_rate_limit_updated "
        "ON auth_rate_limit_buckets(updated_at)",
    )),
    (7, (
        """
        CREATE TABLE IF NOT EXISTS email_verification_tokens (
            id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            token_hash TEXT NOT NULL UNIQUE,
            expires_at TEXT NOT NULL,
            used_at TEXT,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """,
        "CREATE INDEX IF NOT EXISTS idx_email_verification_user_expiry "
        "ON email_verification_tokens(user_id, expires_at)",
    )),
    (8, (
        """
        CREATE TABLE IF NOT EXISTS password_reset_tokens (
            id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            token_hash TEXT NOT NULL UNIQUE,
            expires_at TEXT NOT NULL,
            used_at TEXT,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """,
        "CREATE INDEX IF NOT EXISTS idx_password_reset_user_expiry "
        "ON password_reset_tokens(user_id, expires_at)",
    )),
    (9, (
        "ALTER TABLE email_verification_tokens ADD COLUMN organization_name "
        "TEXT NOT NULL DEFAULT 'My Organization'",
    )),
)


def apply_sqlite_tenant_schema(connection: sqlite3.Connection) -> None:
    """Apply tenant schema migrations atomically and idempotently."""
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS tenant_schema_migrations (
            version INTEGER PRIMARY KEY,
            applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    applied = {
        row[0]
        for row in connection.execute(
            "SELECT version FROM tenant_schema_migrations"
        ).fetchall()
    }
    for version, statements in _SQLITE_MIGRATIONS:
        if version in applied:
            continue
        for statement in statements:
            connection.execute(statement)
        connection.execute(
            "INSERT INTO tenant_schema_migrations (version) VALUES (?)",
            (version,),
        )
