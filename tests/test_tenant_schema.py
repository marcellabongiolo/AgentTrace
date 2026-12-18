import sqlite3

import pytest

from agenttrace.storage import TraceStore


def test_sqlite_tenant_schema_is_created_and_migration_is_idempotent(tmp_path):
    database = tmp_path / "tenant.db"
    TraceStore(database)
    TraceStore(database)

    with sqlite3.connect(database) as connection:
        versions = connection.execute(
            "SELECT version FROM tenant_schema_migrations ORDER BY version"
        ).fetchall()
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }

    assert versions == [(1,), (2,), (3,), (4,), (5,), (6,), (7,), (8,), (9,)]
    assert {
        "organizations",
        "users",
        "organization_memberships",
        "projects",
        "project_keys",
        "user_sessions",
        "tenant_traces",
        "audit_events",
        "organization_invitations",
        "auth_rate_limit_buckets",
        "email_verification_tokens",
        "password_reset_tokens",
    }.issubset(tables)


def test_sqlite_tenant_schema_enforces_membership_roles_and_project_ownership(tmp_path):
    database = tmp_path / "tenant-constraints.db"
    TraceStore(database)

    with sqlite3.connect(database) as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute(
            "INSERT INTO organizations (id, name, slug) VALUES (?, ?, ?)",
            ("org-a", "Organization A", "org-a"),
        )
        connection.execute(
            "INSERT INTO organizations (id, name, slug) VALUES (?, ?, ?)",
            ("org-b", "Organization B", "org-b"),
        )
        connection.execute(
            "INSERT INTO users (id, email_normalized, status) VALUES (?, ?, ?)",
            ("user-a", "user@example.com", "active"),
        )
        connection.execute(
            """
            INSERT INTO organization_memberships
                (organization_id, user_id, role, status)
            VALUES (?, ?, ?, ?)
            """,
            ("org-a", "user-a", "owner", "active"),
        )
        connection.execute(
            """
            INSERT INTO projects (id, organization_id, name, slug)
            VALUES (?, ?, ?, ?)
            """,
            ("project-a", "org-a", "Project A", "project-a"),
        )

        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(
                """
                INSERT INTO organization_memberships
                    (organization_id, user_id, role, status)
                VALUES (?, ?, ?, ?)
                """,
                ("org-b", "user-a", "superadmin", "active"),
            )

        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(
                """
                INSERT INTO project_keys
                    (id, organization_id, project_id, key_prefix, secret_hash)
                VALUES (?, ?, ?, ?, ?)
                """,
                ("key-a", "org-b", "project-a", "tp_", "hash-a"),
            )

        connection.execute(
            """
            INSERT INTO project_keys
                (id, organization_id, project_id, key_prefix, secret_hash)
            VALUES (?, ?, ?, ?, ?)
            """,
            ("key-valid", "org-a", "project-a", "tp_", "hash-valid"),
        )


def test_sqlite_foreign_keys_are_enabled_for_each_connection(tmp_path):
    store = TraceStore(tmp_path / "foreign-keys.db")
    with store._connect() as connection:
        assert connection.execute("PRAGMA foreign_keys").fetchone()[0] == 1
