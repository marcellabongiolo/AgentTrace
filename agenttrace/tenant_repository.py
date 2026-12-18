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

    def create_organization_with_owner(
        self, name: str, slug: str, owner_user_id: str
    ) -> dict[str, Any]:
        """Create an organization and its first active owner in one transaction."""
        if not name.strip() or not slug.strip():
            raise ValueError("Organization name and slug are required")
        organization_id = str(uuid4())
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
            connection.execute(
                f"""
                INSERT INTO organization_memberships
                    (organization_id, user_id, role, status)
                VALUES ({p}, {p}, 'owner', 'active')
                """,
                (self._db_id(organization_id), self._db_id(owner_user_id)),
            )
        return self._row_dict(row)

    def get_organization_by_slug(self, slug: str) -> dict[str, Any] | None:
        p = self.placeholder
        with self._connection() as connection:
            row = connection.execute(
                f"SELECT id, name, slug, status FROM organizations WHERE slug = {p}",
                (slug.strip().lower(),),
            ).fetchone()
        return self._row_dict(row) if row else None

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

    def create_invitation(
        self, organization_id: str, email: str, role: str, token_hash: str,
        expires_at: Any, created_by: str,
    ) -> dict[str, Any]:
        if role not in {"admin", "member", "viewer"}:
            raise ValueError("Unsupported invitation role")
        email_normalized = email.strip().lower()
        if not email_normalized or "@" not in email_normalized:
            raise ValueError("A valid email is required")
        invitation_id = str(uuid4())
        p = self.placeholder
        with self._connection() as connection:
            row = connection.execute(
                f"""
                INSERT INTO organization_invitations
                    (id, organization_id, email_normalized, role, token_hash,
                     expires_at, created_by)
                VALUES ({p}, {p}, {p}, {p}, {p}, {p}, {p})
                RETURNING id, organization_id, email_normalized, role,
                          expires_at, created_at
                """,
                (self._db_id(invitation_id), self._db_id(organization_id),
                 email_normalized, role, token_hash, self._db_timestamp(expires_at),
                 self._db_id(created_by)),
            ).fetchone()
        return self._row_dict(row)

    def revoke_invitation(
        self, organization_id: str, invitation_id: str, now: Any
    ) -> bool:
        p = self.placeholder
        with self._connection() as connection:
            cursor = connection.execute(
                f"""UPDATE organization_invitations
                    SET revoked_at = {p}
                    WHERE organization_id = {p} AND id = {p}
                      AND accepted_at IS NULL AND revoked_at IS NULL""",
                (self._db_timestamp(now), self._db_id(organization_id),
                 self._db_id(invitation_id)),
            )
            return cursor.rowcount == 1

    def accept_invitation(
        self, token_hash: str, user_id: str, email: str, now: Any
    ) -> dict[str, Any] | None:
        p = self.placeholder
        email_normalized = email.strip().lower()
        with self._connection() as connection:
            invitation = connection.execute(
                f"""SELECT i.organization_id
                    FROM organization_invitations AS i
                    JOIN organizations AS o ON o.id = i.organization_id
                    WHERE i.token_hash = {p} AND i.email_normalized = {p}
                      AND i.accepted_at IS NULL AND i.revoked_at IS NULL
                      AND i.expires_at > {p} AND o.status = 'active'""",
                (token_hash, email_normalized, self._db_timestamp(now)),
            ).fetchone()
            if invitation is None:
                return None
            existing = connection.execute(
                f"""SELECT 1 FROM organization_memberships
                    WHERE organization_id = {p} AND user_id = {p}""",
                (invitation["organization_id"], self._db_id(user_id)),
            ).fetchone()
            if existing:
                raise ValueError("User is already a member of this organization")
            row = connection.execute(
                f"""UPDATE organization_invitations
                    SET accepted_at = {p}
                    WHERE token_hash = {p} AND email_normalized = {p}
                      AND accepted_at IS NULL AND revoked_at IS NULL
                      AND expires_at > {p}
                      AND EXISTS (
                          SELECT 1 FROM organizations AS o
                          WHERE o.id = organization_invitations.organization_id
                            AND o.status = 'active'
                      )
                    RETURNING id, organization_id, role""",
                (self._db_timestamp(now), token_hash, email_normalized,
                 self._db_timestamp(now)),
            ).fetchone()
            if row is None:
                return None
            connection.execute(
                f"""INSERT INTO organization_memberships
                    (organization_id, user_id, role, status)
                    VALUES ({p}, {p}, {p}, 'active')""",
                (row["organization_id"], self._db_id(user_id), row["role"]),
            )
            return {
                "invitation_id": str(row["id"]),
                "organization_id": str(row["organization_id"]),
                "role": row["role"],
                "user_id": user_id,
            }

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

    def update_membership(
        self, organization_id: str, user_id: str, *, role: str, status: str
    ) -> dict[str, Any] | None:
        if role not in {"owner", "admin", "member", "viewer"}:
            raise ValueError("Unsupported membership role")
        if status not in {"invited", "active", "suspended"}:
            raise ValueError("Unsupported membership status")
        p = self.placeholder
        with self._connection() as connection:
            row = connection.execute(
                f"""
                UPDATE organization_memberships
                SET role = {p}, status = {p}, updated_at = CURRENT_TIMESTAMP
                WHERE organization_id = {p} AND user_id = {p}
                RETURNING organization_id, user_id, role, status, created_at, updated_at
                """,
                (role, status, self._db_id(organization_id), self._db_id(user_id)),
            ).fetchone()
        return self._row_dict(row) if row else None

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

    def consume_rate_limit(
        self,
        bucket_key: str,
        now_epoch: int,
        window_seconds: int,
    ) -> tuple[int, int]:
        """Atomically increment a fixed-window bucket shared by all API workers."""
        p = self.placeholder
        with self._connection() as connection:
            connection.execute(
                f"DELETE FROM auth_rate_limit_buckets WHERE updated_at < {p}",
                (now_epoch - 86400,),
            )
            row = connection.execute(
                f"""
                INSERT INTO auth_rate_limit_buckets
                    (bucket_key, window_started_at, attempt_count, updated_at)
                VALUES ({p}, {p}, 1, {p})
                ON CONFLICT (bucket_key) DO UPDATE SET
                    attempt_count = CASE
                        WHEN auth_rate_limit_buckets.window_started_at + {p} <= {p}
                        THEN 1
                        ELSE auth_rate_limit_buckets.attempt_count + 1
                    END,
                    window_started_at = CASE
                        WHEN auth_rate_limit_buckets.window_started_at + {p} <= {p}
                        THEN excluded.window_started_at
                        ELSE auth_rate_limit_buckets.window_started_at
                    END,
                    updated_at = excluded.updated_at
                RETURNING attempt_count, window_started_at
                """,
                (
                    bucket_key,
                    now_epoch,
                    now_epoch,
                    window_seconds,
                    now_epoch,
                    window_seconds,
                    now_epoch,
                ),
            ).fetchone()
        result = self._row_dict(row)
        return int(result["attempt_count"]), int(result["window_started_at"])

    def get_or_create_pending_user(self, email: str) -> dict[str, Any]:
        """Create an unverified account without accepting a password before email proof."""
        normalized_email = email.strip().casefold()
        if not normalized_email or "@" not in normalized_email:
            raise ValueError("A valid email is required")
        user_id = str(uuid4())
        p = self.placeholder
        with self._connection() as connection:
            row = connection.execute(
                f"""
                INSERT INTO users (id, email_normalized, status)
                VALUES ({p}, {p}, 'pending_verification')
                ON CONFLICT (email_normalized) DO NOTHING
                RETURNING id, email_normalized, status
                """,
                (self._db_id(user_id), normalized_email),
            ).fetchone()
            if row is None:
                row = connection.execute(
                    f"""SELECT id, email_normalized, status FROM users
                        WHERE email_normalized = {p}""",
                    (normalized_email,),
                ).fetchone()
        return self._row_dict(row)

    def create_email_verification(
        self, user_id: str, token_hash: str, expires_at: Any
    ) -> dict[str, Any] | None:
        """Replace prior pending tokens and issue one token for an unverified account."""
        p = self.placeholder
        with self._connection() as connection:
            user = connection.execute(
                f"SELECT status FROM users WHERE id = {p}",
                (self._db_id(user_id),),
            ).fetchone()
            if user is None or user["status"] != "pending_verification":
                return None
            connection.execute(
                f"""DELETE FROM email_verification_tokens
                    WHERE user_id = {p} AND consumed_at IS NULL""",
                (self._db_id(user_id),),
            )
            row = connection.execute(
                f"""
                INSERT INTO email_verification_tokens
                    (id, user_id, token_hash, expires_at)
                VALUES ({p}, {p}, {p}, {p})
                RETURNING id, user_id, expires_at
                """,
                (self._db_id(str(uuid4())), self._db_id(user_id), token_hash,
                 self._db_timestamp(expires_at)),
            ).fetchone()
        return self._row_dict(row) if row else None

    def email_verification_token_is_valid(
        self, token_hash: str, now: Any
    ) -> bool:
        p = self.placeholder
        with self._connection() as connection:
            row = connection.execute(
                f"""SELECT 1 FROM email_verification_tokens
                    WHERE token_hash = {p} AND consumed_at IS NULL
                      AND expires_at > {p}""",
                (token_hash, self._db_timestamp(now)),
            ).fetchone()
        return row is not None

    def consume_email_verification(
        self, token_hash: str, password_hash: str, now: Any
    ) -> dict[str, Any] | None:
        """Atomically consume a live token and activate its pending account."""
        p = self.placeholder
        timestamp = self._db_timestamp(now)
        with self._connection() as connection:
            token = connection.execute(
                f"""
                UPDATE email_verification_tokens
                SET consumed_at = {p}
                WHERE token_hash = {p} AND consumed_at IS NULL
                  AND expires_at > {p}
                RETURNING user_id
                """,
                (timestamp, token_hash, timestamp),
            ).fetchone()
            if token is None:
                return None
            user = connection.execute(
                f"""
                UPDATE users
                SET password_hash = {p}, status = 'active',
                    email_verified_at = {p}, updated_at = {p}
                WHERE id = {p} AND status = 'pending_verification'
                RETURNING id, email_normalized, status, email_verified_at
                """,
                (password_hash, timestamp, timestamp, token["user_id"]),
            ).fetchone()
            if user is None:
                return None
            connection.execute(
                f"""DELETE FROM email_verification_tokens
                    WHERE user_id = {p} AND consumed_at IS NULL""",
                (token["user_id"],),
            )
        return self._row_dict(user)

    def revoke_email_verification(self, token_hash: str) -> None:
        p = self.placeholder
        with self._connection() as connection:
            connection.execute(
                f"DELETE FROM email_verification_tokens WHERE token_hash = {p}",
                (token_hash,),
            )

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


    def create_project_key(
        self,
        organization_id: str,
        project_id: str,
        key_id: str,
        key_prefix: str,
        secret_hash: str,
        scopes: list[str],
        expires_at: Any = None,
    ) -> dict[str, Any]:
        p = self.placeholder
        scopes_value = scopes if self.placeholder == "%s" else __import__("json").dumps(scopes)
        with self._connection() as connection:
            if self.placeholder == "%s":
                row = connection.execute(
                    f"""
                    INSERT INTO project_keys
                        (id, organization_id, project_id, key_prefix, secret_hash, scopes, expires_at)
                    VALUES ({p}, {p}, {p}, {p}, {p}, {p}, {p})
                    RETURNING id, organization_id, project_id, key_prefix, scopes,
                              created_at, expires_at, revoked_at, last_used_at
                    """,
                    (self._db_id(key_id), self._db_id(organization_id),
                     self._db_id(project_id), key_prefix, secret_hash,
                     scopes_value, self._db_timestamp(expires_at)),
                ).fetchone()
            else:
                row = connection.execute(
                    f"""
                    INSERT INTO project_keys
                        (id, organization_id, project_id, key_prefix, secret_hash, scopes_json, expires_at)
                    VALUES ({p}, {p}, {p}, {p}, {p}, {p}, {p})
                    RETURNING id, organization_id, project_id, key_prefix, scopes_json AS scopes,
                              created_at, expires_at, revoked_at, last_used_at
                    """,
                    (key_id, organization_id, project_id, key_prefix, secret_hash,
                     scopes_value, self._db_timestamp(expires_at)),
                ).fetchone()
        result = self._row_dict(row)
        if isinstance(result.get("scopes"), str):
            import json
            result["scopes"] = json.loads(result["scopes"])
        return result

    def get_project_key(self, key_id: str) -> dict[str, Any] | None:
        p = self.placeholder
        with self._connection() as connection:
            if self.placeholder == "%s":
                row = connection.execute(
                    f"""
                    SELECT k.id, k.organization_id, k.project_id, k.key_prefix,
                           k.secret_hash, k.scopes, k.expires_at, k.revoked_at, k.last_used_at,
                           o.status AS organization_status, p.status AS project_status
                    FROM project_keys AS k
                    JOIN organizations AS o ON o.id = k.organization_id
                    JOIN projects AS p ON p.id = k.project_id
                    WHERE k.id = {p}
                    """,
                    (self._db_id(key_id),),
                ).fetchone()
            else:
                row = connection.execute(
                    f"""
                    SELECT k.id, k.organization_id, k.project_id, k.key_prefix,
                           k.secret_hash, k.scopes_json AS scopes, k.expires_at, k.revoked_at, k.last_used_at,
                           o.status AS organization_status, p.status AS project_status
                    FROM project_keys AS k
                    JOIN organizations AS o ON o.id = k.organization_id
                    JOIN projects AS p ON p.id = k.project_id
                    WHERE k.id = {p}
                    """,
                    (key_id,),
                ).fetchone()
        if not row:
            return None
        result = self._row_dict(row)
        if isinstance(result.get("scopes"), str):
            import json
            result["scopes"] = json.loads(result["scopes"])
        return result

    def mark_project_key_used(self, key_id: str, now: Any) -> None:
        p = self.placeholder
        with self._connection() as connection:
            connection.execute(
                f"UPDATE project_keys SET last_used_at = {p} WHERE id = {p}",
                (self._db_timestamp(now), self._db_id(key_id)),
            )

    def revoke_project_key(
        self, organization_id: str, project_id: str, key_id: str, now: Any
    ) -> bool:
        p = self.placeholder
        with self._connection() as connection:
            cursor = connection.execute(
                f"""
                UPDATE project_keys SET revoked_at = {p}
                WHERE organization_id = {p} AND project_id = {p}
                  AND id = {p} AND revoked_at IS NULL
                """,
                (self._db_timestamp(now), self._db_id(organization_id),
                 self._db_id(project_id), self._db_id(key_id)),
            )
            return cursor.rowcount == 1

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
