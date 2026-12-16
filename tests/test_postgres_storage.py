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
                ],),
            ).fetchall()
        assert [row["version"] for row in versions] >= [1, 2]
        assert {row["table_name"] for row in tenant_tables} == {
            "organizations",
            "users",
            "organization_memberships",
            "projects",
            "project_keys",
        }
    finally:
        store.close()
