from datetime import datetime, timedelta, timezone

import pytest

from agenttrace.storage import TraceStore
from agenttrace.tenant_keys import ProjectKeyError, TenantProjectKeyService
from agenttrace.tenant_repository import SQLiteTenantRepository


def _tenant(tmp_path):
    store = TraceStore(tmp_path / "project-keys.db")
    repository = SQLiteTenantRepository(store)
    organization = repository.create_organization("Acme", "acme")
    project = repository.create_project(organization["id"], "Production", "production")
    return repository, organization, project


def test_project_key_persists_only_hash_and_authenticates_scope(tmp_path):
    repository, organization, project = _tenant(tmp_path)
    service = TenantProjectKeyService(repository)
    record, secret = service.issue(organization["id"], project["id"])

    persisted = repository.get_project_key(record["id"])
    assert persisted["secret_hash"] != secret
    assert persisted["scopes"] == ["traces:write"]
    authenticated = service.authenticate(secret)
    assert authenticated["organization_id"] == organization["id"]
    assert authenticated["project_id"] == project["id"]
    assert repository.get_project_key(record["id"])["last_used_at"] is not None


def test_project_key_rejects_wrong_secret_and_unknown_scope(tmp_path):
    repository, organization, project = _tenant(tmp_path)
    service = TenantProjectKeyService(repository)
    _, secret = service.issue(organization["id"], project["id"])

    with pytest.raises(ProjectKeyError):
        service.authenticate(secret + "wrong")
    with pytest.raises(ValueError):
        service.issue(
            organization["id"], project["id"], scopes=["traces:read"]
        )
    with pytest.raises(ValueError):
        service.issue(organization["id"], project["id"], scopes=[])


def test_project_key_expiration_and_revocation_are_enforced(tmp_path):
    repository, organization, project = _tenant(tmp_path)
    service = TenantProjectKeyService(repository)
    now = datetime.now(timezone.utc)
    record, secret = service.issue(
        organization["id"],
        project["id"],
        expires_at=now + timedelta(minutes=5),
        now=now,
    )

    with pytest.raises(ProjectKeyError, match="expired"):
        service.authenticate(secret, now=now + timedelta(minutes=6))

    assert service.revoke(organization["id"], project["id"], record["id"], now=now)
    with pytest.raises(ProjectKeyError, match="revoked"):
        service.authenticate(secret, now=now)
    assert not service.revoke(organization["id"], project["id"], record["id"], now=now)
