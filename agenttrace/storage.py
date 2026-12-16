from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from .tenant_schema import apply_sqlite_tenant_schema


class TraceStore:
    """SQLite persistence for TracePilot telemetry."""

    def __init__(self, path: str | Path = "data/agenttrace.db") -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    def _initialize(self) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS traces (
                    trace_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    start_time REAL NOT NULL,
                    end_time REAL,
                    duration REAL,
                    status TEXT NOT NULL,
                    error TEXT,
                    span_count INTEGER NOT NULL,
                    payload_json TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            columns = {
                row["name"] for row in connection.execute("PRAGMA table_info(traces)")
            }
            if "project" not in columns:
                connection.execute(
                    "ALTER TABLE traces ADD COLUMN project TEXT NOT NULL DEFAULT 'default'"
                )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_traces_status ON traces(status)"
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_traces_created_at ON traces(created_at)"
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_traces_project_created "
                "ON traces(project, created_at)"
            )
            apply_sqlite_tenant_schema(connection)

    def save_trace(self, trace: dict[str, Any], project: str = "default") -> None:
        payload = json.dumps(trace, separators=(",", ":"), sort_keys=True)
        span_count = len(trace.get("spans", []))

        with self._connect() as connection:
            cursor = connection.execute(
                """
                INSERT INTO traces (
                    trace_id, name, start_time, end_time, duration,
                    status, error, span_count, payload_json, project
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(trace_id) DO UPDATE SET
                    name = excluded.name,
                    start_time = excluded.start_time,
                    end_time = excluded.end_time,
                    duration = excluded.duration,
                    status = excluded.status,
                    error = excluded.error,
                    span_count = excluded.span_count,
                    payload_json = excluded.payload_json
                WHERE traces.project = excluded.project
                """,
                (
                    trace["trace_id"],
                    trace["name"],
                    trace["start_time"],
                    trace.get("end_time"),
                    trace.get("duration"),
                    trace["status"],
                    trace.get("error"),
                    span_count,
                    payload,
                    project,
                ),
            )
            if cursor.rowcount == 0:
                raise PermissionError("trace_id belongs to another project")

    def list_traces(
        self,
        limit: int = 50,
        status: str | None = None,
        project: str = "default",
    ) -> list[dict[str, Any]]:
        sql = """
            SELECT
                trace_id, name, start_time, end_time, duration,
                status, error, span_count, created_at
            FROM traces
            WHERE project = ?
        """
        params: list[Any] = [project]

        if status:
            sql += " AND status = ?"
            params.append(status)

        sql += " ORDER BY created_at DESC, rowid DESC LIMIT ?"
        params.append(limit)

        with self._connect() as connection:
            rows = connection.execute(sql, params).fetchall()
        return [dict(row) for row in rows]

    def get_trace(self, trace_id: str, project: str = "default") -> dict[str, Any] | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT payload_json FROM traces WHERE trace_id = ? AND project = ?",
                (trace_id, project),
            ).fetchone()

        if row is None:
            return None
        return json.loads(row["payload_json"])

    def stats(self, project: str = "default") -> dict[str, Any]:
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT
                    COUNT(*) AS trace_count,
                    SUM(CASE WHEN status = 'error' THEN 1 ELSE 0 END) AS error_count,
                    COALESCE(AVG(duration), 0) AS avg_duration,
                    COALESCE(SUM(span_count), 0) AS span_count
                FROM traces
                WHERE project = ?
                """,
                (project,),
            ).fetchone()

        trace_count = int(row["trace_count"])
        error_count = int(row["error_count"] or 0)
        error_rate = (error_count / trace_count) if trace_count else 0.0

        return {
            "trace_count": trace_count,
            "error_count": error_count,
            "error_rate": round(error_rate, 4),
            "avg_duration": round(float(row["avg_duration"] or 0.0), 6),
            "span_count": int(row["span_count"] or 0),
        }
