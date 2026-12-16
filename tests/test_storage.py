from agenttrace.storage import TraceStore


def sample_trace(trace_id: str = "trace-1", status: str = "ok") -> dict:
    return {
        "trace_id": trace_id,
        "name": "demo-agent",
        "start_time": 10.0,
        "end_time": 11.5,
        "duration": 1.5,
        "status": status,
        "error": "boom" if status == "error" else None,
        "metadata": {"environment": "test"},
        "spans": [
            {
                "span_id": "span-1",
                "trace_id": trace_id,
                "parent_id": None,
                "name": "search",
                "start_time": 10.1,
                "end_time": 10.4,
                "duration": 0.3,
                "status": "ok",
                "error": None,
                "events": [],
                "metrics": {"tokens_used": 12},
            }
        ],
    }


def test_save_list_and_get_trace(tmp_path):
    store = TraceStore(tmp_path / "traces.db")
    trace = sample_trace()
    store.save_trace(trace)
    summaries = store.list_traces()
    assert len(summaries) == 1
    assert summaries[0]["trace_id"] == "trace-1"
    assert summaries[0]["span_count"] == 1
    assert store.get_trace("trace-1") == trace


def test_store_upserts_same_trace_id_within_project(tmp_path):
    store = TraceStore(tmp_path / "traces.db")
    trace = sample_trace()
    store.save_trace(trace, "project-a")
    trace["status"] = "error"
    trace["error"] = "updated"
    store.save_trace(trace, "project-a")
    assert len(store.list_traces(project="project-a")) == 1
    stored = store.get_trace("trace-1", "project-a")
    assert stored["status"] == "error"
    assert stored["error"] == "updated"


def test_store_rejects_cross_project_trace_id_collision(tmp_path):
    store = TraceStore(tmp_path / "traces.db")
    store.save_trace(sample_trace(), "project-a")
    try:
        store.save_trace(sample_trace(), "project-b")
    except PermissionError as exc:
        assert "another project" in str(exc)
    else:
        raise AssertionError("cross-project trace ID collision must be rejected")


def test_stats_and_status_filter_are_project_scoped(tmp_path):
    store = TraceStore(tmp_path / "traces.db")
    store.save_trace(sample_trace("trace-ok"), "project-a")
    store.save_trace(sample_trace("trace-error", status="error"), "project-a")
    store.save_trace(sample_trace("trace-other"), "project-b")
    errors = store.list_traces(status="error", project="project-a")
    stats = store.stats("project-a")
    assert [item["trace_id"] for item in errors] == ["trace-error"]
    assert stats["trace_count"] == 2
    assert stats["error_count"] == 1
    assert stats["error_rate"] == 0.5
    assert stats["span_count"] == 2
    assert store.stats("project-b")["trace_count"] == 1


def test_existing_database_migrates_to_default_project(tmp_path):
    import sqlite3

    path = tmp_path / "legacy.db"
    with sqlite3.connect(path) as connection:
        connection.execute(
            """
            CREATE TABLE traces (
                trace_id TEXT PRIMARY KEY, name TEXT NOT NULL,
                start_time REAL NOT NULL, end_time REAL, duration REAL,
                status TEXT NOT NULL, error TEXT, span_count INTEGER NOT NULL,
                payload_json TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        connection.execute(
            "INSERT INTO traces (trace_id, name, start_time, status, span_count, payload_json) "
            "VALUES ('old-trace', 'legacy', 1, 'ok', 0, '{}')"
        )
    store = TraceStore(path)
    assert store.list_traces(project="default")[0]["trace_id"] == "old-trace"
