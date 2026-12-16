from __future__ import annotations

from typing import Any

from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool


_MIGRATIONS: tuple[tuple[int, tuple[str, ...]], ...] = (
    (1, (
        """
        CREATE TABLE IF NOT EXISTS traces (
            trace_id TEXT NOT NULL,
            project TEXT NOT NULL DEFAULT 'default',
            name TEXT NOT NULL,
            start_time DOUBLE PRECISION NOT NULL,
            end_time DOUBLE PRECISION,
            duration DOUBLE PRECISION,
            status TEXT NOT NULL,
            error TEXT,
            span_count INTEGER NOT NULL,
            payload_json JSONB NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (project, trace_id)
        );
        """,
        "CREATE INDEX IF NOT EXISTS idx_traces_status ON traces(status)",
        "CREATE INDEX IF NOT EXISTS idx_traces_project_created "
        "ON traces(project, created_at DESC)",
    )),
)


class PostgresTraceStore:
    """Pooled PostgreSQL implementation of the TraceStore persistence contract."""

    def __init__(
        self, dsn: str, *, min_pool_size: int = 1, max_pool_size: int = 10
    ) -> None:
        if not dsn.startswith(("postgresql://", "postgres://")):
            raise ValueError("PostgreSQL DSN must use postgresql:// or postgres://")
        if min_pool_size < 0 or max_pool_size < 1 or min_pool_size > max_pool_size:
            raise ValueError("Invalid PostgreSQL connection pool size")
        self.dsn = dsn
        self.pool = ConnectionPool(
            conninfo=dsn,
            min_size=min_pool_size,
            max_size=max_pool_size,
            kwargs={"row_factory": dict_row},
            open=True,
        )
        try:
            self._initialize()
        except Exception:
            self.pool.close()
            raise

    def _initialize(self) -> None:
        with self.pool.connection() as connection:
            connection.execute("SELECT pg_advisory_xact_lock(731942681)")
            connection.execute("""
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    version INTEGER PRIMARY KEY,
                    applied_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
            """)
            applied = {
                row["version"]
                for row in connection.execute(
                    "SELECT version FROM schema_migrations"
                ).fetchall()
            }
            for version, sql in _MIGRATIONS:
                if version in applied:
                    continue
                for statement in sql:
                    connection.execute(statement)
                connection.execute(
                    "INSERT INTO schema_migrations (version) VALUES (%s)",
                    (version,),
                )

    def close(self) -> None:
        """Close the connection pool during application shutdown."""
        self.pool.close()

    def save_trace(self, trace: dict[str, Any], project: str = "default") -> None:
        with self.pool.connection() as connection:
            connection.execute("""
                INSERT INTO traces (
                    trace_id, project, name, start_time, end_time, duration,
                    status, error, span_count, payload_json
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (project, trace_id) DO UPDATE SET
                    name = EXCLUDED.name, start_time = EXCLUDED.start_time,
                    end_time = EXCLUDED.end_time, duration = EXCLUDED.duration,
                    status = EXCLUDED.status, error = EXCLUDED.error,
                    span_count = EXCLUDED.span_count, payload_json = EXCLUDED.payload_json
            """, (
                trace["trace_id"], project, trace["name"], trace["start_time"],
                trace.get("end_time"), trace.get("duration"), trace["status"],
                trace.get("error"), len(trace.get("spans", [])), Jsonb(trace),
            ))

    def list_traces(
        self, limit: int = 50, status: str | None = None, project: str = "default"
    ) -> list[dict[str, Any]]:
        query = """
            SELECT trace_id, name, start_time, end_time, duration,
                   status, error, span_count, created_at
            FROM traces WHERE project = %s
        """
        params: list[Any] = [project]
        if status:
            query += " AND status = %s"
            params.append(status)
        query += " ORDER BY created_at DESC, trace_id DESC LIMIT %s"
        params.append(limit)
        with self.pool.connection() as connection:
            return list(connection.execute(query, params).fetchall())

    def get_trace(self, trace_id: str, project: str = "default") -> dict[str, Any] | None:
        with self.pool.connection() as connection:
            row = connection.execute(
                "SELECT payload_json FROM traces WHERE trace_id = %s AND project = %s",
                (trace_id, project),
            ).fetchone()
        return row["payload_json"] if row else None

    def stats(self, project: str = "default") -> dict[str, Any]:
        with self.pool.connection() as connection:
            row = connection.execute("""
                SELECT COUNT(*) AS trace_count,
                       COUNT(*) FILTER (WHERE status = 'error') AS error_count,
                       COALESCE(AVG(duration), 0) AS avg_duration,
                       COALESCE(SUM(span_count), 0) AS span_count
                FROM traces WHERE project = %s
            """, (project,)).fetchone()
        trace_count = int(row["trace_count"])
        error_count = int(row["error_count"])
        return {
            "trace_count": trace_count,
            "error_count": error_count,
            "error_rate": round(error_count / trace_count, 4) if trace_count else 0.0,
            "avg_duration": round(float(row["avg_duration"] or 0.0), 6),
            "span_count": int(row["span_count"] or 0),
        }
