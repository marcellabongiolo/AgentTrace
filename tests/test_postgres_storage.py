import os

import pytest

pytest.importorskip("psycopg")

from agenttrace.postgres_storage import PostgresTraceStore


POSTGRES_URL = os.getenv("AGENTTRACE_TEST_POSTGRES_URL")


@pytest.mark.skipif(not POSTGRES_URL, reason="AGENTTRACE_TEST_POSTGRES_URL is not configured")
def test_postgres_store_isolates_projects_and_persists_traces():
    store = PostgresTraceStore(POSTGRES_URL)
    try:
        trace = {
            "trace_id": "postgres-isolation-test",
            "name": "test-agent",
            "start_time": 1.0,
            "end_time": 2.0,
            "duration": 1.0,
            "status": "ok",
            "error": None,
            "spans": [],
        }
        store.save_trace(trace, "pytest-project-a")
        store.save_trace(trace, "pytest-project-b")

        assert store.get_trace(trace["trace_id"], "pytest-project-a") == trace
        assert store.get_trace(trace["trace_id"], "pytest-project-b") == trace
        assert store.get_trace(trace["trace_id"], "pytest-project-c") is None
        assert store.stats("pytest-project-a")["trace_count"] >= 1
        assert store.stats("pytest-project-b")["trace_count"] >= 1
    finally:
        store.close()


@pytest.mark.skipif(not POSTGRES_URL, reason="AGENTTRACE_TEST_POSTGRES_URL is not configured")
def test_postgres_schema_migrations_are_recorded():
    store = PostgresTraceStore(POSTGRES_URL)
    try:
        with store.pool.connection() as connection:
            versions = connection.execute(
                "SELECT version FROM schema_migrations ORDER BY version"
            ).fetchall()
            tenant_tables = connection.execute(
                """
                SELECT table_name FROM information_schema.tables
                WHERE table_schema = current_schema()
                  AND table_name = ANY(%s)
                """,
                ([
                    "organizations",
                    "users",
                    "organization_memberships",
                    "projects",
                    "project_keys",
                    "user_sessions",
                ],),
            ).fetchall()
        assert [row["version"] for row in versions] >= [1, 2, 3]
        assert {row["table_name"] for row in tenant_tables} == {
            "organizations",
            "users",
            "organization_memberships",
            "projects",
            "project_keys",
            "user_sessions",
        }
    finally:
        store.close()


@pytest.mark.skipif(not POSTGRES_URL, reason="AGENTTRACE_TEST_POSTGRES_URL is not configured")
def test_postgres_tenant_repository_scopes_project_listing():
    from uuid import uuid4

    from agenttrace.tenant_repository import PostgresTenantRepository

    store = PostgresTraceStore(POSTGRES_URL)
    repository = PostgresTenantRepository(store)
    organization_id = uuid4()
    user_id = uuid4()
    project_id = uuid4()
    slug = f"tenant-test-{uuid4().hex}"
    email = f"{uuid4().hex}@example.test"
    try:
        organization = repository.create_organization(
            "Tenant repository test", slug, organization_id=str(organization_id)
        )
        user = repository.create_user(email, user_id=str(user_id))
        repository.add_member(organization["id"], user["id"], role="owner")
        repository.create_project(
            organization["id"], "Tenant project", "project", project_id=str(project_id)
        )

        assert [item["id"] for item in repository.list_projects(str(organization_id))] == [
            str(project_id)
        ]
        assert repository.get_project(str(uuid4()), project_id) is None
    finally:
        with store.pool.connection() as connection:
            connection.execute("DELETE FROM projects WHERE id = %s", (project_id,))
            connection.execute(
                "DELETE FROM organization_memberships WHERE organization_id = %s",
                (organization_id,),
            )
            connection.execute("DELETE FROM organizations WHERE id = %s", (organization_id,))
            connection.execute("DELETE FROM users WHERE id = %s", (user_id,))
        store.close()


@pytest.mark.skipif(not POSTGRES_URL, reason="AGENTTRACE_TEST_POSTGRES_URL is not configured")
def test_postgres_user_sessions_are_hashed_expiring_and_revocable():
    from datetime import datetime, timedelta, timezone
    from uuid import uuid4

    from agenttrace.tenant_auth import TenantAuthService, hash_password
    from agenttrace.tenant_repository import PostgresTenantRepository

    store = PostgresTraceStore(POSTGRES_URL)
    repository = PostgresTenantRepository(store)
    user_id = uuid4()
    email = f"{uuid4().hex}@example.test"
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    try:
        user = repository.create_user(
            email,
            password_hash=hash_password("correct horse battery staple"),
            user_id=str(user_id),
        )
        with store.pool.connection() as connection:
            connection.execute(
                "UPDATE users SET status = 'active' WHERE id = %s", (user_id,)
            )
        service = TenantAuthService(repository)
        safe_user, token = service.authenticate(
            email, "correct horse battery staple", now=now
        )
        assert safe_user["id"] == user["id"]
        assert service.resolve_session(token, now=now + timedelta(minutes=1))
        with store.pool.connection() as connection:
            stored = connection.execute(
                "SELECT token_hash FROM user_sessions WHERE user_id = %s",
                (user_id,),
            ).fetchone()
        assert stored is not None
        assert stored["token_hash"] != token

        service.revoke_session(token, now=now + timedelta(minutes=2))
        assert service.resolve_session(token, now=now + timedelta(minutes=3)) is None
    finally:
        with store.pool.connection() as connection:
            connection.execute("DELETE FROM users WHERE id = %s", (user_id,))
        store.close()
