"""Tenant-scoped persistence operations for organizations and projects.

These repositories enforce organization scope in every project read. They are
persistence primitives, not an authorization layer: callers must authenticate
the actor and verify membership/role before invoking write operations.
"""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from typing import Any, Iterator
from uuid import UUID, uuid4

from .storage import TraceStore


class _TenantRepository:
    placeholder = "?"

    @contextmanager
    def _connection(self) -> Iterator[Any]:
        raise NotImplementedError

    def _db_id(self, value: str) -> Any:
        return value

    @staticmethod
    def _row_dict(row: Any) -> dict[str, Any]:
        result = dict(row)
        return {
            key: str(value) if isinstance(value, UUID) else value
            for key, value in result.items()
        }

    def create_organization(
        self, name: str, slug: str, *, organization_id: str | None = None
    ) -> dict[str, Any]:
        if not name.strip() or not slug.strip():
            raise ValueError("Organization name and slug are required")
        organization_id = organization_id or str(uuid4())
        p = self.placeholder
        with self._connection() as connection:
            row = connection.execute(
                f"""
                INSERT INTO organizations (id, name, slug)
                VALUES ({p}, {p}, {p})
                RETURNING id, name, slug, status, created_at, updated_at
                """,
                (self._db_id(organization_id), name.strip(), slug.strip().lower()),
            ).fetchone()
        return self._row_dict(row)

    def create_user(
        self,
        email: str,
        *,
        password_hash: str | None = None,
        user_id: str | None = None,
    ) -> dict[str, Any]:
        normalized_email = email.strip().lower()
        if not normalized_email or "@" not in normalized_email:
            raise ValueError("A valid email is required")
        user_id = user_id or str(uuid4())
        p = self.placeholder
        with self._connection() as connection:
            row = connection.execute(
                f"""
                INSERT INTO users (id, email_normalized, password_hash)
                VALUES ({p}, {p}, {p})
                RETURNING id, email_normalized, status, created_at, updated_at
                """,
                (self._db_id(user_id), normalized_email, password_hash),
            ).fetchone()
        return self._row_dict(row)

    def add_member(
        self,
        organization_id: str,
        user_id: str,
        *,
        role: str = "member",
        status: str = "active",
    ) -> dict[str, Any]:
        p = self.placeholder
        with self._connection() as connection:
            row = connection.execute(
                f"""
                INSERT INTO organization_memberships
                    (organization_id, user_id, role, status)
                VALUES ({p}, {p}, {p}, {p})
                RETURNING organization_id, user_id, role, status, created_at, updated_at
                """,
                (self._db_id(organization_id), self._db_id(user_id), role, status),
            ).fetchone()
        return self._row_dict(row)

    def list_members(self, organization_id: str) -> list[dict[str, Any]]:
        p = self.placeholder
        with self._connection() as connection:
            rows = connection.execute(
                f"""
                SELECT m.organization_id, m.user_id, u.email_normalized,
                       m.role, m.status, m.created_at, m.updated_at
                FROM organization_memberships AS m
                JOIN users AS u ON u.id = m.user_id
                WHERE m.organization_id = {p}
                ORDER BY u.email_normalized
                """,
                (self._db_id(organization_id),),
            ).fetchall()
        return [self._row_dict(row) for row in rows]

    def create_project(
        self,
        organization_id: str,
        name: str,
        slug: str,
        *,
        environment: str = "production",
        project_id: str | None = None,
    ) -> dict[str, Any]:
        if not name.strip() or not slug.strip():
            raise ValueError("Project name and slug are required")
        project_id = project_id or str(uuid4())
        p = self.placeholder
        with self._connection() as connection:
            row = connection.execute(
                f"""
                INSERT INTO projects (id, organization_id, name, slug, environment)
                VALUES ({p}, {p}, {p}, {p}, {p})
                RETURNING id, organization_id, name, slug, environment,
                          status, created_at, updated_at
                """,
                (
                    self._db_id(project_id),
                    self._db_id(organization_id),
                    name.strip(),
                    slug.strip().lower(),
                    environment.strip().lower(),
                ),
            ).fetchone()
        return self._row_dict(row)

    def get_organization(self, organization_id: str) -> dict[str, Any] | None:
        p = self.placeholder
        with self._connection() as connection:
            row = connection.execute(
                f"SELECT id, name, slug, status FROM organizations WHERE id = {p}",
                (self._db_id(organization_id),),
            ).fetchone()
        return self._row_dict(row) if row else None

    def get_project(
        self, organization_id: str, project_id: str
    ) -> dict[str, Any] | None:
        p = self.placeholder
        with self._connection() as connection:
            row = connection.execute(
                f"""
                SELECT id, organization_id, name, slug, environment,
                       status, created_at, updated_at
                FROM projects
                WHERE organization_id = {p} AND id = {p}
                """,
                (self._db_id(organization_id), self._db_id(project_id)),
            ).fetchone()
        return self._row_dict(row) if row else None

    def list_projects(self, organization_id: str) -> list[dict[str, Any]]:
        p = self.placeholder
        with self._connection() as connection:
            rows = connection.execute(
                f"""
                SELECT id, organization_id, name, slug, environment,
                       status, created_at, updated_at
                FROM projects
                WHERE organization_id = {p}
                ORDER BY name, id
                """,
                (self._db_id(organization_id),),
            ).fetchall()
        return [self._row_dict(row) for row in rows]

    def get_user_by_email(self, email: str) -> dict[str, Any] | None:
        p = self.placeholder
        with self._connection() as connection:
            row = connection.execute(
                f"SELECT id, email_normalized, password_hash, status "
                f"FROM users WHERE email_normalized = {p}",
                (email.strip().lower(),),
            ).fetchone()
        return self._row_dict(row) if row else None

    def get_membership(
        self, organization_id: str, user_id: str
    ) -> dict[str, Any] | None:
        p = self.placeholder
        with self._connection() as connection:
            row = connection.execute(
                f"""
                SELECT organization_id, user_id, role, status
                FROM organization_memberships
                WHERE organization_id = {p} AND user_id = {p}
                """,
                (self._db_id(organization_id), self._db_id(user_id)),
            ).fetchone()
        return self._row_dict(row) if row else None

    def list_user_organizations(self, user_id: str) -> list[dict[str, Any]]:
        """List only active organizations where the user has an active membership."""
        p = self.placeholder
        with self._connection() as connection:
            rows = connection.execute(
                f"""
                SELECT o.id, o.name, o.slug, m.role
                FROM organization_memberships AS m
                JOIN organizations AS o ON o.id = m.organization_id
                WHERE m.user_id = {p}
                  AND m.status = 'active'
                  AND o.status = 'active'
                ORDER BY o.name, o.id
                """,
                (self._db_id(user_id),),
            ).fetchall()
        return [self._row_dict(row) for row in rows]

    def create_session(
        self,
        user_id: str,
        token_hash: str,
        expires_at: Any,
        *,
        session_id: str | None = None,
    ) -> None:
        session_id = session_id or str(uuid4())
        p = self.placeholder
        with self._connection() as connection:
            connection.execute(
                f"""
                INSERT INTO user_sessions (id, user_id, token_hash, expires_at)
                VALUES ({p}, {p}, {p}, {p})
                """,
                (
                    self._db_id(session_id),
                    self._db_id(user_id),
                    token_hash,
                    self._db_timestamp(expires_at),
                ),
            )

    def get_session_user(
        self, token_hash: str, now: Any
    ) -> dict[str, Any] | None:
        p = self.placeholder
        with self._connection() as connection:
            row = connection.execute(
                f"""
                SELECT u.id, u.email_normalized, u.status,
                       s.expires_at, s.created_at
                FROM user_sessions AS s
                JOIN users AS u ON u.id = s.user_id
                WHERE s.token_hash = {p}
                  AND s.revoked_at IS NULL
                  AND s.expires_at > {p}
                """,
                (token_hash, self._db_timestamp(now)),
            ).fetchone()
        return self._row_dict(row) if row else None

    def revoke_session(self, token_hash: str, now: Any) -> None:
        p = self.placeholder
        with self._connection() as connection:
            connection.execute(
                f"""
                UPDATE user_sessions SET revoked_at = {p}
                WHERE token_hash = {p} AND revoked_at IS NULL
                """,
                (self._db_timestamp(now), token_hash),
            )

    def _db_timestamp(self, value: Any) -> Any:
        return value.isoformat() if hasattr(value, "isoformat") else value


class SQLiteTenantRepository(_TenantRepository):
    """Tenant repository backed by the application's SQLite TraceStore."""

    def __init__(self, store: TraceStore) -> None:
        self.store = store

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        connection = self.store._connect()
        try:
            with connection:
                yield connection
        finally:
            connection.close()


class PostgresTenantRepository(_TenantRepository):
    """Tenant repository backed by the application's pooled PostgreSQL store."""

    placeholder = "%s"

    def _db_timestamp(self, value: Any) -> Any:
        return value

    def _db_id(self, value: str) -> UUID:
        try:
            return UUID(str(value))
        except (TypeError, ValueError, AttributeError) as exc:
            raise ValueError("PostgreSQL tenant IDs must be valid UUIDs") from exc

    def __init__(self, store: Any) -> None:
        if not hasattr(store, "pool"):
            raise TypeError("PostgresTenantRepository requires a PostgresTraceStore")
        self.store = store

    @contextmanager
    def _connection(self) -> Iterator[Any]:
        with self.store.pool.connection() as connection:
            yield connection
