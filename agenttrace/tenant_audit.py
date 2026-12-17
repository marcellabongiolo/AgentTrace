"""Append-only tenant audit events for security-relevant actions."""

from __future__ import annotations

import json
from typing import Any


class TenantAuditRepository:
    """Persist and query audit events with mandatory organization scoping."""

    def __init__(self, repository: Any) -> None:
        self.repository = repository

    def record(
        self,
        organization_id: str,
        event_type: str,
        resource_type: str,
        *,
        actor_user_id: str | None = None,
        project_id: str | None = None,
        resource_id: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        if not organization_id or not event_type or not resource_type:
            raise ValueError("organization_id, event_type and resource_type are required")
        repository = self.repository
        p = repository.placeholder
        encoded = json.dumps(metadata or {}, separators=(",", ":"), sort_keys=True)
        with repository._connection() as connection:
            if p == "%s":
                from psycopg.types.json import Jsonb

                connection.execute(
                    f"""INSERT INTO audit_events
                    (organization_id, project_id, actor_user_id, event_type,
                     resource_type, resource_id, metadata)
                    VALUES ({p}, {p}, {p}, {p}, {p}, {p}, {p})""",
                    (
                        repository._db_id(organization_id),
                        repository._db_id(project_id) if project_id else None,
                        repository._db_id(actor_user_id) if actor_user_id else None,
                        event_type, resource_type, resource_id, Jsonb(metadata or {}),
                    ),
                )
            else:
                connection.execute(
                    f"""INSERT INTO audit_events
                    (organization_id, project_id, actor_user_id, event_type,
                     resource_type, resource_id, metadata_json)
                    VALUES ({p}, {p}, {p}, {p}, {p}, {p}, {p})""",
                    (
                        organization_id, project_id, actor_user_id, event_type,
                        resource_type, resource_id, encoded,
                    ),
                )

    def list_events(
        self, organization_id: str, *, limit: int = 50, before_id: int | None = None
    ) -> list[dict[str, Any]]:
        if not 1 <= limit <= 200:
            raise ValueError("limit must be between 1 and 200")
        repository = self.repository
        p = repository.placeholder
        where = f"organization_id = {p}"
        params: list[Any] = [repository._db_id(organization_id)]
        if before_id is not None:
            where += f" AND id < {p}"
            params.append(before_id)
        params.append(limit)
        metadata_column = "metadata" if p == "%s" else "metadata_json AS metadata"
        with repository._connection() as connection:
            rows = connection.execute(
                f"""SELECT id, organization_id, project_id, actor_user_id,
                    event_type, resource_type, resource_id, {metadata_column}, created_at
                    FROM audit_events WHERE {where}
                    ORDER BY id DESC LIMIT {p}""",
                params,
            ).fetchall()
        result = []
        for row in rows:
            item = dict(row)
            for key, value in item.items():
                if hasattr(value, "hex") and value.__class__.__name__ == "UUID":
                    item[key] = str(value)
                elif hasattr(value, "isoformat"):
                    item[key] = value.isoformat()
            if isinstance(item.get("metadata"), str):
                item["metadata"] = json.loads(item["metadata"])
            result.append(item)
        return result
