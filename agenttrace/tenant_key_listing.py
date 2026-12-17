"""Safe, tenant-scoped listing of project keys (never returns secret hashes)."""

from __future__ import annotations

import json
from typing import Any


def list_project_keys(repository: Any, organization_id: str, project_id: str) -> list[dict[str, Any]]:
    """List key metadata for one project without selecting secret_hash."""
    p = repository.placeholder
    if p == "%s":
        scopes_column = "scopes"
    else:
        scopes_column = "scopes_json AS scopes"
    with repository._connection() as connection:
        rows = connection.execute(
            f"""
            SELECT id, key_prefix, {scopes_column}, created_at,
                   expires_at, revoked_at, last_used_at
            FROM project_keys
            WHERE organization_id = {p} AND project_id = {p}
            ORDER BY created_at DESC, id
            """,
            (repository._db_id(organization_id), repository._db_id(project_id)),
        ).fetchall()
    result = []
    for row in rows:
        item = dict(row)
        for key, value in item.items():
            if hasattr(value, "hex") and value.__class__.__name__ == "UUID":
                item[key] = str(value)
            elif hasattr(value, "isoformat"):
                item[key] = value.isoformat()
        scopes = item.get("scopes")
        if isinstance(scopes, str):
            item["scopes"] = json.loads(scopes)
        result.append(item)
    return result
