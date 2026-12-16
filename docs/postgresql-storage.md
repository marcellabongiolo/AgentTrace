# PostgreSQL storage

TracePilot can use PostgreSQL for hosted deployments while retaining SQLite as the zero-configuration local default.

## Configuration

Set `AGENTTRACE_DATABASE_URL` to a PostgreSQL connection URL:

```dotenv
AGENTTRACE_DATABASE_URL=postgresql://tracepilot:change-me@db:5432/tracepilot
```

Install the driver with the optional package extra:

```bash
pip install ".[postgres]"
```

The repository Docker image includes this extra. Docker Compose passes `AGENTTRACE_DATABASE_URL` through to the API. When it is unset or empty, the API continues to use `AGENTTRACE_DATABASE` (default: `data/agenttrace.db`) and SQLite.

The PostgreSQL backend uses a bounded connection pool (default minimum 1, maximum 10 connections) and closes it when the API shuts down. The pool limits can be tuned in code when constructing `PostgresTraceStore`.\n\nSchema changes are tracked in `schema_migrations`; unapplied migrations run transactionally at startup. Existing installations created by the first PostgreSQL backend are adopted as migration version 1 because the initial migration uses `CREATE TABLE/INDEX IF NOT EXISTS`. It uses a composite primary key of `(project, trace_id)`, allowing different projects to reuse trace IDs without crossing tenant boundaries. List, detail and statistics queries are scoped by project.

## Operational notes and limitations

- Use a managed PostgreSQL service or a private network; do not expose the database publicly.
- Supply credentials through your deployment secret manager, not committed environment files.
- Configure TLS according to your database provider's requirements.
- Backups, restore drills, migration rollback procedures, organization/user RBAC and production-grade secret rotation remain separate work.
- Existing SQLite files are not migrated automatically to PostgreSQL. Export/import tooling is a separate task.
- Pool sizing is currently configured through the `PostgresTraceStore` constructor; environment-based tuning and metrics for pool saturation are future improvements.
