# AgentTrace

[![CI](https://github.com/marcellabongiolo/AgentTrace/actions/workflows/ci.yml/badge.svg)](https://github.com/marcellabongiolo/AgentTrace/actions/workflows/ci.yml)

**Python SDK · FastAPI · SQLite · Next.js · TypeScript · Docker · GitHub Actions**

> **Portfolio project:** An end-to-end, self-hosted observability MVP for inspecting instrumented AI-agent executions. Built to demonstrate API design, telemetry modeling, full-stack integration, automated testing, and deployment trade-offs.

AgentTrace is a portfolio-scale observability platform for AI-agent applications. It provides a Python tracing SDK, a FastAPI ingestion/query service, SQLite persistence and a Next.js dashboard for inspecting structured execution telemetry.

The project records **application-provided events, tool calls, metrics and errors**. It does not attempt to capture hidden model chain-of-thought.

**Portfolio status: completed local MVP.** The application, reproducible demo, automated checks, technical documentation and interview walkthrough are available in this repository. A public deployment and dashboard screenshots are optional future improvements, not prerequisites for reviewing the project.

## Portfolio highlights

| Engineering area | Demonstrated implementation |
| --- | --- |
| Instrumentation | Python decorators, nested spans, events, metrics and errors |
| Backend | FastAPI ingestion/query endpoints and SQLite persistence |
| Frontend | Next.js trace search, status filters, selection, refresh and span details |
| Reliability | Request-order guards and explicit retry/timeout diagnostics |
| Failure diagnostics | First divergence, tool/context evidence, baseline comparison and failure clustering |
| Security | Legacy local dashboard login, persistent individual user sessions, organization membership overview, server-side read-only telemetry proxy, and an evolving tenant identity/RBAC foundation |
| Quality | Python tests, React interaction tests, lint, typecheck and Docker CI |

**Suggested portfolio demo:** Start the local stack, generate three sample executions, search for an agent, filter by status, open a trace and inspect its nested spans. The demo uses synthetic telemetry and does not need an AI provider key.

## What is implemented

- Python SDK with `@trace_agent`, nested spans, sync/async functions and sync/async generators ([generator tracing guide](docs/generator-tracing.md)).
- Structured span events, metrics, durations and error capture.
- HTTP telemetry export that does not crash the instrumented application when the backend is unavailable.
- FastAPI ingestion and query API.
- SQLite persistence for trace payloads.
- Trace list, detail and aggregate statistics endpoints.
- Optional bearer API-key protection.
- Next.js + TypeScript dashboard connected to the live API.
- Individual user login through the backend session API, with an HttpOnly cookie and an account page listing active organization memberships. Authenticated users can create an organization with an atomic first-owner membership and create tenant-scoped projects ([onboarding API](docs/organization-project-onboarding.md)). The `/onboarding` dashboard wizard guides existing users through organization/project setup and one-time project-key generation ([dashboard onboarding guide](docs/dashboard-onboarding.md)).
- Tenant-owned telemetry storage with organization/project composite keys in SQLite and PostgreSQL ([storage boundary](docs/tenant-telemetry-storage.md)); authenticated, membership-checked tenant read endpoints ([API authorization](docs/tenant-telemetry-api.md)); hashed project ingestion keys and tenant-scoped writes ([key and ingestion guide](docs/tenant-project-keys-and-ingestion.md)). Authenticated members can list active organization projects ([project listing API](docs/tenant-project-list-api.md)). The authenticated dashboard workspace now selects organizations/projects and reads tenant-scoped traces through a server-side session proxy. Owners/admins can manage project ingestion keys from `/keys`; the UI displays each raw secret only once. The organization audit API records key creation/revocation, tenant trace ingestion, authentication and membership changes, and invitation lifecycle events ([audit guide](docs/tenant-audit-events.md)). Organization invitations can be created and revoked from `/invitations`; recipients accept them at `/accept-invitation` after signing in to an existing active account. The invitation link must be shared out of band; no email is sent. See the [tenant workspace guide](docs/tenant-dashboard-workspace.md) and [project key guide](docs/tenant-project-keys-and-ingestion.md).
- Trace/span tree with events, metrics, status and latency.
- Python unit, API, persistence and end-to-end integration tests.
- Vitest tests for dashboard filtering, request ordering and React interactions (search, selection, refresh and errors).
- Ruff linting, pytest coverage gate and GitHub Actions CI.
- Docker images for the API and dashboard plus Docker Compose for local development.

## Try the monitoring demo

You can explore the entire SDK → API → database → dashboard flow locally
**without an LLM provider key**. The example generates deterministic,
application-provided telemetry; it does not make external AI model calls.

Copy `.env.example` to `.env`, configure the three credentials described in the [security guide](docs/deployment-security.md), then start the stack:

```bash
docker compose up --build
```

Then, in a separate terminal:

```bash
python -m pip install -e .
python -m agenttrace.examples.monitoring_demo --export --runs 3
```

Export `AGENTTRACE_API_KEY` in the demo terminal using the same key as `.env` (Compose reads `.env`; Python does not load it automatically).

Open [the local dashboard](http://localhost:3000), sign in and click **Refresh data**.
The sample includes successful executions, nested spans, tool-call events,
metrics and an intentionally failed execution. Select the failed trace and click
**Analyze recent traces** to inspect diagnostic evidence and baseline comparison.
See the [failure diagnostics guide](docs/failure-diagnostics.md) for the event
contract, reproducible scenario and limitations.

For an offline, no-export run, omit `--export`. See the
[architecture and demo guide](docs/architecture-and-demo.md) for details,
security considerations and limitations.

## Architecture

```text
Instrumented Python agent
        |
        | HTTP telemetry
        v
+-----------------------+
| AgentTrace FastAPI    |
| ingestion/query API   |
+-----------+-----------+
            |
            v
+-----------------------+
| SQLite trace store    |
+-----------+-----------+
            |
            | REST API
            v
+-----------------------+
| Next.js dashboard     |
+-----------------------+
```

The SDK, storage layer, API and dashboard are kept separate so each layer can be replaced or scaled independently.

## Quick start with Docker

Requirements: Docker and Docker Compose.

```bash
git clone https://github.com/marcellabongiolo/AgentTrace.git
cd AgentTrace
cp .env.example .env
# Edit .env: configure API key, dashboard password and session secret.
docker compose up --build
```

Then open:

- Dashboard: `http://localhost:3000`
- API health: `http://localhost:8000/health`
- API docs: `http://localhost:8000/docs`

The Compose stack stores SQLite data in a named Docker volume and binds both ports to loopback. The dashboard requires a password of at least 12 characters and a random session secret of at least 32 characters. Both Compose files provide the same protected local setup.

## Local development

AgentTrace requires Python 3.10+.

### Backend and SDK

```bash
python -m venv .venv
source .venv/bin/activate  # macOS/Linux
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
uvicorn agenttrace.api:app --reload
```

### Dashboard

Configure `AGENTTRACE_DASHBOARD_PASSWORD`, `AGENTTRACE_SESSION_SECRET`, `AGENTTRACE_DASHBOARD_ORIGIN` and `AGENTTRACE_INTERNAL_API_URL` in `web/.env.local` (see the security guide). The individual user login uses the backend auth API; accounts must already be activated by an operator. In another terminal:

```bash
cd web
npm ci
npm run dev
```

The browser calls the Next.js same-origin read-only telemetry proxy. The Next.js server also calls the backend auth API to establish and validate persistent user sessions. For
local development outside Docker, configure the Next.js server with
`AGENTTRACE_INTERNAL_API_URL=http://localhost:8000`. Inside Docker it defaults to
`http://api:8000`. If the API requires a key, set
`AGENTTRACE_API_KEY` in the server environment (never `NEXT_PUBLIC_*`).

## Instrument an agent

```python
from agenttrace import AgentTrace

tracer = AgentTrace()

@tracer.trace_agent("research-agent")
def run_agent(query: str) -> str:
    with tracer.span("search") as span:
        span.log_event(
            "tool_call",
            "Fetched documents from the search tool",
            query=query,
            result_count=4,
        )
        span.set_metric("tokens_used", 128)

    with tracer.span("summarize") as span:
        span.log_event(
            "decision",
            "Application selected the highest-ranked documents for summarization",
        )

    return "complete"

run_agent("Swiss enterprise statistics")
```

By default, the SDK exports completed traces to
`http://localhost:8000/api/v1/traces`.

Useful environment variables are documented in `.env.example`.

## API

| Method | Endpoint | Purpose |
| --- | --- | --- |
| GET | `/health` | Service health check |
| POST | `/api/v1/traces` | Store or update a trace |
| GET | `/api/v1/traces` | List recent trace summaries |
| GET | `/api/v1/traces/{trace_id}` | Retrieve a full trace |
| GET | `/api/v1/stats` | Aggregate trace statistics |
| GET | `/api/v1/diagnostics` | Diagnostic report over recent traces (limit 1–200) |
| POST | `/api/v1/auth/login` | Issue a persistent user session for an active account |
| GET | `/api/v1/auth/me` | Resolve a user session and list active organization memberships |
| POST | `/api/v1/auth/logout` | Revoke a persistent user session |

If `AGENTTRACE_API_KEY` is set on the API, telemetry routes require:

```text
Authorization: Bearer <key>
```

The health endpoint remains public. The Next.js user-login route exchanges credentials with `/api/v1/auth/login` server-to-server and stores the opaque session token in an HttpOnly, SameSite=Lax cookie (Secure on HTTPS). The backend applies a database-backed limit of ten attempts per normalized account per 15-minute window; configure a stable `AGENTTRACE_RATE_LIMIT_SECRET` across API instances for shared buckets ([rate-limit guide](docs/distributed-auth-rate-limiting.md)). The token is never returned to browser JavaScript. `/account` resolves the session through `/api/v1/auth/me` and lists active memberships; logout revokes it through `/api/v1/auth/logout`. The individual session also supports the tenant-aware `/workspace` flow: project listing and trace/stat reads are scoped by organization and project, with membership and role checks in the API. The original root dashboard and legacy telemetry routes continue to use their separate shared-password/API-key path. Keep the API private; public self-signup remains disabled.

## OpenAI and Anthropic usage (preview)

The optional `wrap_llm_call` adapter records provider-reported input/output token counts for explicit sync or async SDK calls. Optional USD cost estimates use rates supplied by the application. It does not capture prompts or completions and does not monkey-patch provider SDKs. Streaming is not supported yet. See the [LLM usage instrumentation guide](docs/llm-usage-instrumentation.md).

## Telemetry redaction

The API recursively redacts common credentials from structured fields and free text before persisting ingested traces. Additional regular expressions can be configured with `AGENTTRACE_REDACTION_PATTERNS`. Redaction is defense in depth, not a guarantee that all sensitive data is detected; see the [data redaction guide](docs/data-redaction.md).

## Telemetry model

A **trace** represents one complete agent execution. A trace contains **spans**, and spans can contain:

- structured events such as `tool_call`, `decision` and `error`;
- arbitrary metrics such as token usage, latency or item counts;
- parent/child relationships for nested operations;
- status, duration and error information.

The SDK keeps a backward-compatible `log_thought()` method, but it is only an alias for an application-provided decision event. It should not be used to store hidden model reasoning.

## Tests and quality

Run the Python checks locally with:

```bash
ruff check .
pytest -q --cov=agenttrace --cov-report=term-missing
```

The repository enforces an 80% coverage threshold through the coverage configuration.

Validate the frontend with:

```bash
cd web
npm ci
npm test
npm run typecheck
npm run build
```

The frontend suite includes component interaction tests using React Testing Library and jsdom; these simulate DOM interactions but are not end-to-end tests in a real browser.

GitHub Actions runs the Python matrix on 3.10, 3.11 and 3.12, validates the Next.js build and builds both Docker images.

### Manual diagnostics validation

The project maintainer reported successful completion of all five manual checks:

- [x] Open the local dashboard and sign in.
- [x] Generate three demo traces.
- [x] Select the failed execution.
- [x] Run **Analyze recent traces**.
- [x] Verify divergence, context findings, retries, timeouts and failure clustering.

The planned failure-diagnostics MVP is complete. This validation uses synthetic
demo telemetry and does not establish production-scale performance or reliability.

## Security and deployment notes

This repository is designed as a strong local/self-hosted MVP, not a multi-tenant production observability service.

- API-key authentication is optional and intentionally simple.
- SQLite is appropriate for the local MVP; a production deployment would normally use a server database.
- The browser dashboard does not receive API secrets; its Next.js server proxies read-only telemetry requests. Individual user login uses persistent backend sessions. Tenant telemetry reads require an active session and organization membership; tenant ingestion uses hashed, project-scoped credentials. The dashboard includes tenant project selection and owner/admin project-key management UI. See the [user authentication foundation](docs/user-auth-foundation.md), [tenant read API](docs/tenant-telemetry-api.md) and [tenant ingestion guide](docs/tenant-project-keys-and-ingestion.md). Public hosting additionally requires HTTPS, distributed per-IP limits at the ingress, broader audit coverage and a private upstream API (see the [security guide](docs/deployment-security.md) and [database-backed auth throttling guide](docs/distributed-auth-rate-limiting.md)).
- OpenAI and Anthropic token-usage instrumentation is available as an explicit preview adapter; streaming and automatic framework instrumentation are not supported.
- Prompt replay, distributed tracing backends, retention policies and automated guardrails are future extensions rather than implemented features.

## Project structure

```text
agenttrace/
  api.py          FastAPI service
  models.py       Trace, span and event models
  schemas.py      API validation models
  sdk.py          Instrumentation SDK
  storage.py      SQLite persistence
  examples/
    basic_agent.py
    monitoring_demo.py

tests/
  test_sdk.py
  test_api.py
  test_storage.py
  test_end_to_end.py
  test_monitoring_demo.py

web/
  components/
  lib/
  pages/
  Dockerfile

.github/workflows/
  ci.yml

Dockerfile
docker-compose.yml
```

## Technical walkthrough

Read the [architecture and demo guide](docs/architecture-and-demo.md) for component responsibilities, data flow, a reproducible demonstration and trade-offs.

## Deployment security

Before hosting AgentTrace publicly, read the [deployment and security checklist](docs/deployment-security.md). The default local stack is not designed for internet exposure. Both Compose files provide loopback-only access, a mandatory API key and dashboard login. Public hosting still requires the deployment controls described in the guide.

## For recruiters and reviewers

The most useful files to inspect are [`agenttrace/sdk.py`](agenttrace/sdk.py) for instrumentation, [`agenttrace/api.py`](agenttrace/api.py) for the HTTP service, [`web/pages/index.tsx`](web/pages/index.tsx) for the dashboard, and [`web/tests/dashboard.test.tsx`](web/tests/dashboard.test.tsx) for UI interaction tests. The [architecture walkthrough](docs/architecture-and-demo.md) explains the complete data flow and design decisions.

**Project scope:** This is a portfolio MVP. It is not a hosted SaaS, does not claim production-grade multi-tenant security, and does not collect hidden model reasoning. No live hosted demo or screenshots are included here; run the local reproducible demo above to inspect the actual UI.

The [portfolio MVP release notes](docs/portfolio-release-notes.md) summarize the included features, review path and scope.

For a guided review, follow the [portfolio demo walkthrough](docs/portfolio-demo-guide.md) and use the [discussion questions](docs/portfolio-review-questions.md) to explore the engineering trade-offs.

## Portfolio review checklist

- [x] SDK, API, persistence and dashboard implemented
- [x] Reproducible local demo without an LLM provider key
- [x] Python and frontend automated tests in CI
- [x] Architecture, security limitations and setup documented
- [x] Reviewer entry points and code walkthrough documented
- [ ] Optional: add verified screenshots from a running local dashboard
- [ ] Optional: deploy behind authentication for a public live demo

## SaaS product direction

AgentTrace is currently a local/self-hosted MVP. The proposed path toward a hosted product, including customer validation, pilot milestones, packaging hypotheses and launch gates, is documented in the [SaaS product roadmap](docs/saas-product-roadmap.md). This is a plan, not a statement that a hosted service or paid plans are available.

## Roadmap

Possible next steps include OpenTelemetry adapters, retention controls, invitations, broader audit coverage, quotas, billing and optional framework integrations.

## License

Licensed under [Apache-2.0](LICENSE). Package-registry publishing and release automation are not configured.
