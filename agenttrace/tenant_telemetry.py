"""Tenant-owned telemetry persistence.

This repository is deliberately separate from the legacy project-name trace store.
Every operation requires both organization_id and project_id; the composite foreign
key and primary key make cross-organization/project access structurally explicit.
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from typing import Any, Iterator
from uuid import UUID

from .storage import TraceStore


class TenantTelemetryRepository:
    """Persist and query telemetry under an explicit organization/project scope."""

    def __init__(self, store: TraceStore | Any) -> None:
        self.store = store
        self._postgres = hasattr(store, "pool")
        if self._postgres:
            try:
                from psycopg.types.json import Jsonb
            except ImportError as exc:  # pragma: no cover - depends on optional extra
                raise RuntimeError("PostgreSQL support requires agenttrace[postgres]") from exc
            self._jsonb = Jsonb
        else:
            self._jsonb = None

    @contextmanager
    def _connection(self) -> Iterator[Any]:
        if self._postgres:
            with self.store.pool.connection() as connection:
                yield connection
            return
        connection = self.store._connect()
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def _id(self, value: str) -> str | UUID:
        if not self._postgres:
            return value
        try:
            return UUID(str(value))
        except (TypeError, ValueError, AttributeError) as exc:
            raise ValueError("PostgreSQL tenant IDs must be valid UUIDs") from exc

    @property
    def _placeholder(self) -> str:
        return "%s" if self._postgres else "?"

    def save_trace(self, organization_id: str, project_id: str, trace: dict[str, Any]) -> None:
        """Insert/update one trace; project ownership is enforced by a composite FK."""
        p = self._placeholder
        payload = self._jsonb(trace) if self._postgres else json.dumps(
            trace, separators=(",", ":"), sort_keys=True
        )
        with self._connection() as connection:
            connection.execute(
                f"""
                INSERT INTO tenant_traces (
                    organization_id, project_id, trace_id, name, start_time,
                    end_time, duration, status, error, span_count, payload_json
                )
                VALUES ({p}, {p}, {p}, {p}, {p}, {p}, {p}, {p}, {p}, {p}, {p})
                ON CONFLICT (organization_id, project_id, trace_id) DO UPDATE SET
                    name = excluded.name,
                    start_time = excluded.start_time,
                    end_time = excluded.end_time,
                    duration = excluded.duration,
                    status = excluded.status,
                    error = excluded.error,
                    span_count = excluded.span_count,
                    payload_json = excluded.payload_json
                """,
                (
                    self._id(organization_id),
                    self._id(project_id),
                    trace["trace_id"],
                    trace["name"],
                    trace["start_time"],
                    trace.get("end_time"),
                    trace.get("duration"),
                    trace["status"],
                    trace.get("error"),
                    len(trace.get("spans", [])),
                    payload,
                ),
            )

    def list_traces(
        self,
        organization_id: str,
        project_id: str,
        *,
        limit: int = 50,
        status: str | None = None,
    ) -> list[dict[str, Any]]:
        if not 1 <= limit <= 200:
            raise ValueError("limit must be between 1 and 200")
        p = self._placeholder
        query = f"""
            SELECT trace_id, name, start_time, end_time, duration,
                   status, error, span_count, created_at
            FROM tenant_traces
            WHERE organization_id = {p} AND project_id = {p}
        """
        params: list[Any] = [self._id(organization_id), self._id(project_id)]
        if status:
            query += f" AND status = {p}"
            params.append(status)
        query += " ORDER BY created_at DESC, trace_id DESC LIMIT " + p
        params.append(limit)
        with self._connection() as connection:
            rows = connection.execute(query, params).fetchall()
        return [dict(row) for row in rows]

    def get_trace(
        self, organization_id: str, project_id: str, trace_id: str
    ) -> dict[str, Any] | None:
        p = self._placeholder
        with self._connection() as connection:
            row = connection.execute(
                f"""
                SELECT payload_json FROM tenant_traces
                WHERE organization_id = {p} AND project_id = {p} AND trace_id = {p}
                """,
                (self._id(organization_id), self._id(project_id), trace_id),
            ).fetchone()
        if row is None:
            return None
        payload = row["payload_json"]
        return payload if isinstance(payload, dict) else json.loads(payload)

    def stats(self, organization_id: str, project_id: str) -> dict[str, Any]:
        p = self._placeholder
        with self._connection() as connection:
            row = connection.execute(
                f"""
                SELECT COUNT(*) AS trace_count,
                       SUM(CASE WHEN status = 'error' THEN 1 ELSE 0 END) AS error_count,
                       COALESCE(AVG(duration), 0) AS avg_duration,
                       COALESCE(SUM(span_count), 0) AS span_count
                FROM tenant_traces
                WHERE organization_id = {p} AND project_id = {p}
                """,
                (self._id(organization_id), self._id(project_id)),
            ).fetchone()
        trace_count = int(row["trace_count"])
        error_count = int(row["error_count"] or 0)
        return {
            "trace_count": trace_count,
            "error_count": error_count,
            "error_rate": round(error_count / trace_count, 4) if trace_count else 0.0,
            "avg_duration": round(float(row["avg_duration"] or 0.0), 6),
            "span_count": int(row["span_count"] or 0),
        }
