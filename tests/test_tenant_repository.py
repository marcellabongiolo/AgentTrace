import sqlite3

import pytest

from agenttrace.storage import TraceStore
from agenttrace.tenant_repository import SQLiteTenantRepository


@pytest.fixture
def tenant_repository(tmp_path):
    store = TraceStore(tmp_path / "tenant-repository.db")
    return SQLiteTenantRepository(store)


def test_repository_creates_organizations_users_and_memberships(tenant_repository):
    organization = tenant_repository.create_organization("Acme Inc.", "Acme")
    user = tenant_repository.create_user("  OWNER@EXAMPLE.COM ")

    membership = tenant_repository.add_member(
        organization["id"], user["id"], role="owner"
    )

    assert organization["slug"] == "acme"
    assert user["email_normalized"] == "owner@example.com"
    assert membership["organization_id"] == organization["id"]
    assert membership["role"] == "owner"
    assert tenant_repository.list_members(organization["id"])[0][
        "email_normalized"
    ] == "owner@example.com"


def test_organization_owner_bootstrap_rolls_back_if_owner_is_missing(tenant_repository):
    with pytest.raises(sqlite3.IntegrityError):
        tenant_repository.create_organization_with_owner(
            "Orphan", "orphan", "missing-user-id"
        )
    assert tenant_repository.get_organization_by_slug("orphan") is None


def test_project_reads_and_lists_are_scoped_to_organization(tenant_repository):
    organization_a = tenant_repository.create_organization("Org A", "org-a")
    organization_b = tenant_repository.create_organization("Org B", "org-b")

    project_a = tenant_repository.create_project(
        organization_a["id"], "Payments", "payments"
    )
    project_b = tenant_repository.create_project(
        organization_b["id"], "Payments", "payments"
    )

    assert tenant_repository.get_project(
        organization_a["id"], project_a["id"]
    )["id"] == project_a["id"]
    assert tenant_repository.get_project(
        organization_b["id"], project_a["id"]
    ) is None
    assert [project["id"] for project in tenant_repository.list_projects(
        organization_a["id"]
    )] == [project_a["id"]]
    assert [project["id"] for project in tenant_repository.list_projects(
        organization_b["id"]
    )] == [project_b["id"]]


def test_project_slug_is_unique_per_organization(tenant_repository):
    organization_a = tenant_repository.create_organization("Org A", "org-a")
    organization_b = tenant_repository.create_organization("Org B", "org-b")

    tenant_repository.create_project(organization_a["id"], "API", "api")
    tenant_repository.create_project(organization_b["id"], "API", "api")

    with pytest.raises(sqlite3.IntegrityError):
        tenant_repository.create_project(organization_a["id"], "Another API", "api")


def test_project_creation_requires_a_real_organization(tenant_repository):
    with pytest.raises(sqlite3.IntegrityError):
        tenant_repository.create_project("missing-org", "API", "api")


def test_repository_validates_required_names_and_email(tenant_repository):
    with pytest.raises(ValueError):
        tenant_repository.create_organization(" ", "org")
    with pytest.raises(ValueError):
        tenant_repository.create_user("not-an-email")
    with pytest.raises(ValueError):
        tenant_repository.create_project("org-id", "API", " ")
