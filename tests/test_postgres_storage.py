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
                    "tenant_traces",
                    "audit_events",
                    "organization_invitations",
                    "auth_rate_limit_buckets",
                    "email_verification_tokens",
                ],),
            ).fetchall()
        assert [row["version"] for row in versions] >= [1, 2, 3, 4, 5, 6, 7, 8]
        assert {row["table_name"] for row in tenant_tables} == {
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
        }
    finally:
        store.close()


@pytest.mark.skipif(not POSTGRES_URL, reason="AGENTTRACE_TEST_POSTGRES_URL is not configured")
def test_postgres_rate_limit_bucket_is_atomic_and_expires():
    from uuid import uuid4

    from agenttrace.tenant_repository import PostgresTenantRepository

    store = PostgresTraceStore(POSTGRES_URL)
    repository = PostgresTenantRepository(store)
    bucket_key = f"rate-limit-test-{uuid4().hex}"
    try:
        assert repository.consume_rate_limit(bucket_key, 1_000, 60) == (1, 1_000)
        assert repository.consume_rate_limit(bucket_key, 1_010, 60) == (2, 1_000)
        assert repository.consume_rate_limit(bucket_key, 1_060, 60) == (1, 1_060)
    finally:
        with store.pool.connection() as connection:
            connection.execute(
                "DELETE FROM auth_rate_limit_buckets WHERE bucket_key = %s",
                (bucket_key,),
            )
        store.close()


@pytest.mark.skipif(not POSTGRES_URL, reason="AGENTTRACE_TEST_POSTGRES_URL is not configured")
def test_postgres_email_verification_is_single_use_and_activates_pending_account():
    import hashlib
    from datetime import datetime, timedelta, timezone
    from uuid import uuid4

    from agenttrace.tenant_auth import hash_password
    from agenttrace.tenant_repository import PostgresTenantRepository

    store = PostgresTraceStore(POSTGRES_URL)
    repository = PostgresTenantRepository(store)
    user_id = uuid4()
    email = f"verify-{uuid4().hex}@example.test"
    token = f"verify-token-{uuid4().hex}"
    token_hash = hashlib.sha256(token.encode("ascii")).hexdigest()
    now = datetime.now(timezone.utc)
    try:
        user = repository.get_or_create_pending_user(email)
        assert user["status"] == "pending_verification"
        repository.create_email_verification(
            user["id"], token_hash, now + timedelta(minutes=30)
        )
        verified = repository.consume_email_verification(
            token_hash, hash_password("postgres-verification-password"), now
        )
        assert verified is not None
        assert verified["status"] == "active"
        assert verified["email_verified_at"] is not None
        assert repository.consume_email_verification(
            token_hash, hash_password("another-postgres-password"), now
        ) is None
    finally:
        with store.pool.connection() as connection:
            connection.execute("DELETE FROM users WHERE id = %s", (user_id,))
            connection.execute("DELETE FROM users WHERE email_normalized = %s", (email,))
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


@pytest.mark.skipif(not POSTGRES_URL, reason="AGENTTRACE_TEST_POSTGRES_URL is not configured")
def test_postgres_tenant_telemetry_is_scoped_by_organization_and_project():
    from uuid import uuid4

    from agenttrace.tenant_repository import PostgresTenantRepository
    from agenttrace.tenant_telemetry import TenantTelemetryRepository

    store = PostgresTraceStore(POSTGRES_URL)
    tenants = PostgresTenantRepository(store)
    telemetry = TenantTelemetryRepository(store)
    org_a_id, org_b_id = uuid4(), uuid4()
    project_a_id, project_b_id = uuid4(), uuid4()
    try:
        org_a = tenants.create_organization(
            "Telemetry A", f"telemetry-a-{org_a_id.hex}", organization_id=str(org_a_id)
        )
        org_b = tenants.create_organization(
            "Telemetry B", f"telemetry-b-{org_b_id.hex}", organization_id=str(org_b_id)
        )
        project_a = tenants.create_project(
            org_a["id"], "Production", "production", project_id=str(project_a_id)
        )
        project_b = tenants.create_project(
            org_b["id"], "Production", "production", project_id=str(project_b_id)
        )
        payload = {
            "trace_id": "same-trace-id",
            "name": "tenant-agent",
            "start_time": 1.0,
            "end_time": 2.0,
            "duration": 1.0,
            "status": "ok",
            "error": None,
            "spans": [],
        }
        telemetry.save_trace(org_a["id"], project_a["id"], payload)
        telemetry.save_trace(org_b["id"], project_b["id"], payload)

        assert telemetry.get_trace(org_a["id"], project_a["id"], "same-trace-id") == payload
        assert telemetry.get_trace(org_b["id"], project_b["id"], "same-trace-id") == payload
        assert telemetry.get_trace(org_a["id"], project_b["id"], "same-trace-id") is None
        assert telemetry.stats(org_a["id"], project_a["id"])["trace_count"] == 1
    finally:
        with store.pool.connection() as connection:
            connection.execute("DELETE FROM organizations WHERE id = %s", (org_a_id,))
            connection.execute("DELETE FROM organizations WHERE id = %s", (org_b_id,))
        store.close()


@pytest.mark.skipif(not POSTGRES_URL, reason="AGENTTRACE_TEST_POSTGRES_URL is not configured")
def test_postgres_organization_invitation_is_hashed_single_use_and_scoped():
    import hashlib
    from datetime import datetime, timedelta, timezone
    from uuid import uuid4

    from agenttrace.tenant_repository import PostgresTenantRepository

    store = PostgresTraceStore(POSTGRES_URL)
    repository = PostgresTenantRepository(store)
    organization_id, owner_id, invitee_id = uuid4(), uuid4(), uuid4()
    slug = f"invitation-{uuid4().hex}"
    owner_email = f"owner-{uuid4().hex}@example.test"
    invitee_email = f"invitee-{uuid4().hex}@example.test"
    token = f"test-token-{uuid4().hex}"
    now = datetime.now(timezone.utc)
    try:
        organization = repository.create_organization(
            "Invitation test", slug, organization_id=str(organization_id)
        )
        owner = repository.create_user(owner_email, user_id=str(owner_id))
        invitee = repository.create_user(invitee_email, user_id=str(invitee_id))
        repository.add_member(organization["id"], owner["id"], role="owner", status="active")
        invitation = repository.create_invitation(
            organization["id"], invitee_email, "viewer",
            hashlib.sha256(token.encode("ascii")).hexdigest(),
            now + timedelta(days=1), owner["id"],
        )
        accepted = repository.accept_invitation(
            hashlib.sha256(token.encode("ascii")).hexdigest(),
            invitee["id"], invitee_email, now,
        )
        assert accepted is not None
        assert accepted["invitation_id"] == invitation["id"]
        assert repository.get_membership(organization["id"], invitee["id"])["role"] == "viewer"
        assert repository.accept_invitation(
            hashlib.sha256(token.encode("ascii")).hexdigest(),
            invitee["id"], invitee_email, now,
        ) is None
    finally:
        with store.pool.connection() as connection:
            connection.execute("DELETE FROM organizations WHERE id = %s", (organization_id,))
            connection.execute("DELETE FROM users WHERE id = %s", (owner_id,))
            connection.execute("DELETE FROM users WHERE id = %s", (invitee_id,))
        store.close()
