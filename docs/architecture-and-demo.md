# AgentTrace architecture and reproducible demo

AgentTrace is a **self-hosted observability MVP** for instrumented Python applications. It collects application-provided telemetry; it does **not** capture hidden chain-of-thought or automatically instrument external LLMs.

## Data flow

The reproducible monitoring demo uses the legacy local ingestion path:

```mermaid
flowchart LR
  A[Python application] -->|SDK spans and events| B[HTTP POST /api/v1/traces]
  B --> C[FastAPI validation]
  C --> D[(SQLite)]
  D --> E[GET traces and stats]
  E --> F[Legacy Next.js dashboard]
```

### Component responsibilities

| Component | Responsibility |
| --- | --- |
| `agenttrace/sdk.py` | Decorator, span context, error capture and optional HTTP export |
| `agenttrace/models.py` | Trace, span and event representation |
| `agenttrace/api.py` | Legacy and tenant HTTP ingestion/query routes, authentication dependencies and API validation |
| `agenttrace/storage.py` | Legacy SQLite trace persistence and aggregate statistics |
| `agenttrace/tenant_telemetry.py` | Organization/project-scoped trace persistence and queries |
| `web/pages/index.tsx` | Legacy local dashboard, filtering, refresh and trace inspection |
| `web/pages/workspace.tsx` | User-session tenant dashboard with organization/project selection and tenant trace reads |

**Data boundaries:** The application decides which event messages and attributes are logged. Do not log credentials, personal data or sensitive prompts. The example below uses fixed, non-sensitive strings.

## Two dashboard access paths

AgentTrace currently has two separate dashboard paths:

- **Legacy local demo:** the root page (`/`) uses the configured shared dashboard password and a process-local session. It reads the legacy telemetry store through the legacy API-key path. The five-minute demo below documents this path.
- **Tenant workspace:** `/login` establishes an individual backend user session. The authenticated `/workspace` page selects an active organization/project and reads tenant-scoped traces and stats after API-side membership and role checks. Related pages provide account, onboarding, project-key, and invitation workflows.

These sessions and data paths are separate. A legacy dashboard login is not a tenant user identity; a user session is not a project ingestion key. See the [user authentication guide](user-auth-foundation.md) and [tenant workspace guide](tenant-dashboard-workspace.md).

## Five-minute local demo

Copy `.env.example` to `.env` and configure the API key, legacy dashboard password and session secret using the [security guide](deployment-security.md). Start the API and dashboard with Docker Compose from the repository root:

```bash
docker compose up --build
```

In another terminal, export `AGENTTRACE_API_KEY` with the same value as `.env`, install the Python SDK and run the demonstration:

```bash
python -m pip install -e .
python -m agenttrace.examples.monitoring_demo --export --runs 3
```

Open `http://localhost:3000`, sign in with the configured legacy dashboard password and click **Refresh data**. You should see
`Document Research Agent` executions with nested `retrieve_documents`,
`rank_results` and `prepare_summary` spans. The third run intentionally
raises an exception to show how failures are represented.

To generate telemetry **without sending it anywhere**:

```bash
python -m agenttrace.examples.monitoring_demo --runs 3
```

To point the SDK to another ingestion endpoint:

```bash
python -m agenttrace.examples.monitoring_demo --export \
  --endpoint http://localhost:8000/api/v1/traces
```

Compose requires `AGENTTRACE_API_KEY`; set the same key in the SDK environment. **Do not commit secrets.** The Next.js server authenticates legacy dashboard sessions and proxies approved read-only requests with the API key. The browser never receives this key.

### What is real vs. simulated?

- **Real:** Python SDK instrumentation, span nesting, event and metric capture,
  error propagation, HTTP ingestion, SQLite storage and dashboard queries.
- **Simulated:** The demo's document retrieval, ranking and failure condition.
  It uses a deterministic local fixture; no model inference, paid API, external
  search engine or provider-specific integration is involved.

## Quality checks

```bash
ruff check .
pytest -q --cov=agenttrace --cov-report=term-missing
cd web
npm ci
npm test
npm run typecheck
npm run build
```

The repository CI also builds the API and dashboard Docker images.

## Design trade-offs and next steps

- **SQLite** is simple for local evaluation; concurrent production workloads
  may need a server database, retention policies and migrations.
- **HTTP export** is easy to integrate but is not a durable delivery queue.
  The SDK intentionally does not crash applications when export fails.
- **Legacy dashboard sessions** are shared-password and process-local. Keep
  that route to a single dashboard process until its session store is shared.
  The newer tenant workspace uses individual backend sessions and API-side
  membership/role checks; this does not make the MVP production-ready.
- **Manual refresh** is not streaming or real-time push monitoring.
- Before public hosting, the project still needs an operated deployment,
  stronger ingress controls, comprehensive security review, operational
  backups/retention, and product-level work such as billing and usage limits.
  Public self-signup and email delivery are not enabled.
- Future engineering improvements include OpenTelemetry adapters,
  deployment automation, and broader cross-tenant/browser integration tests.

For the full repository overview, see [README](../README.md).
