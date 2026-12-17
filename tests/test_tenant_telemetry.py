from __future__ import annotations

import pytest
import sqlite3

from agenttrace.storage import TraceStore
from agenttrace.tenant_repository import SQLiteTenantRepository
from agenttrace.tenant_telemetry import TenantTelemetryRepository


def trace(trace_id: str = "shared-trace", status: str = "ok") -> dict:
    return {
        "trace_id": trace_id,
        "name": "agent",
        "start_time": 10.0,
        "end_time": 12.0,
        "duration": 2.0,
        "status": status,
        "error": "failed" if status == "error" else None,
        "spans": [{"span_id": "s1"}],
    }


def setup_tenant(repository: SQLiteTenantRepository, slug: str):
    organization = repository.create_organization(f"Org {slug}", slug)
    project = repository.create_project(
        organization["id"], f"Project {slug}", "production"
    )
    return organization, project


def test_tenant_telemetry_is_scoped_by_organization_and_project(tmp_path):
    store = TraceStore(tmp_path / "tenant-traces.db")
    tenants = SQLiteTenantRepository(store)
    telemetry = TenantTelemetryRepository(store)
    org_a, project_a = setup_tenant(tenants, "org-a")
    org_b, project_b = setup_tenant(tenants, "org-b")

    telemetry.save_trace(org_a["id"], project_a["id"], trace())
    telemetry.save_trace(org_b["id"], project_b["id"], trace())

    assert telemetry.get_trace(org_a["id"], project_a["id"], "shared-trace") == trace()
    assert telemetry.get_trace(org_b["id"], project_b["id"], "shared-trace") == trace()
    assert telemetry.get_trace(org_a["id"], project_b["id"], "shared-trace") is None
    assert telemetry.get_trace(org_b["id"], project_a["id"], "shared-trace") is None
    assert telemetry.list_traces(org_a["id"], project_a["id"])[0]["trace_id"] == "shared-trace"
    assert telemetry.stats(org_a["id"], project_a["id"])["trace_count"] == 1


def test_tenant_telemetry_upserts_only_inside_same_project(tmp_path):
    store = TraceStore(tmp_path / "tenant-upsert.db")
    tenants = SQLiteTenantRepository(store)
    telemetry = TenantTelemetryRepository(store)
    org_a, project_a = setup_tenant(tenants, "upsert-a")
    org_b, project_b = setup_tenant(tenants, "upsert-b")

    telemetry.save_trace(org_a["id"], project_a["id"], trace())
    changed = trace(status="error")
    telemetry.save_trace(org_a["id"], project_a["id"], changed)
    telemetry.save_trace(org_b["id"], project_b["id"], trace())

    assert telemetry.get_trace(org_a["id"], project_a["id"], "shared-trace")["status"] == "error"
    assert telemetry.get_trace(org_b["id"], project_b["id"], "shared-trace")["status"] == "ok"
    assert telemetry.stats(org_a["id"], project_a["id"])["error_count"] == 1


def test_tenant_telemetry_rejects_project_from_another_organization(tmp_path):
    store = TraceStore(tmp_path / "tenant-fk.db")
    tenants = SQLiteTenantRepository(store)
    telemetry = TenantTelemetryRepository(store)
    org_a, _ = setup_tenant(tenants, "fk-a")
    _, project_b = setup_tenant(tenants, "fk-b")

    with pytest.raises(sqlite3.IntegrityError):
        telemetry.save_trace(org_a["id"], project_b["id"], trace())


def test_tenant_telemetry_validates_list_limit(tmp_path):
    store = TraceStore(tmp_path / "tenant-limit.db")
    tenants = SQLiteTenantRepository(store)
    telemetry = TenantTelemetryRepository(store)
    organization, project = setup_tenant(tenants, "limit-a")

    with pytest.raises(ValueError):
        telemetry.list_traces(organization["id"], project["id"], limit=201)
