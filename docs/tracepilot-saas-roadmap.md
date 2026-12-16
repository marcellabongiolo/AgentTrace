# TracePilot — SaaS product and engineering roadmap

> TracePilot is the provisional commercial name for the AgentTrace codebase. Keep the Python package and existing API backward-compatible during the transition; do not rename public interfaces until a versioned migration plan exists.

## Product objective

Turn the current self-hosted observability MVP into a hosted, multi-tenant product for teams building applications with LLMs and AI agents. The core customer outcome is to understand execution quality, latency, token consumption and model spend across projects.

The product records application-provided telemetry. It must not collect or expose hidden model chain-of-thought.

## Baseline verified in the repository

The current main branch contains a Python tracing SDK, FastAPI ingestion/query API, SQLite persistence, a Next.js dashboard, dashboard password/session protection, Docker Compose and automated CI. The README describes the project as a local/self-hosted MVP, not a production multi-tenant SaaS.

The following are not yet established as production capabilities: hosted multi-tenant accounts, organization/team membership, PostgreSQL, subscription billing, production LLM-provider integrations, per-customer dashboard views, and operational deployment.

## Target architecture

- **Web app:** Next.js dashboard with account, organization, project and usage views.
- **Application API:** FastAPI with authenticated user sessions, organization/project authorization and a separate ingestion credential flow for SDKs.
- **Identity and authorization:** users belong to organizations; organizations own projects; roles are enforced server-side on every request.
- **Telemetry ingestion:** project-scoped, revocable write keys. Store only the key hash; show the secret once at creation. Support key rotation and revocation.
- **Data:** PostgreSQL with explicit organization and project foreign keys, indexed query paths, migrations and tenant-scoped constraints.
- **Async work:** durable queue/outbox for export, aggregation and retention jobs. Delivery must be observable and retries idempotent.
- **Billing:** Stripe customer and subscription records mapped to organizations; verified webhooks; server-side entitlement checks and usage limits.
- **Providers:** opt-in SDK adapters for OpenAI and Anthropic, with explicit support matrices for sync, async and streaming. Never require customers to share provider keys with TracePilot.

## Delivery phases and acceptance criteria

### Phase 0 — Safe foundation

- Review the existing SDK, API, storage, dashboard authentication and Docker deployment.
- Preserve existing local demo behavior while adding regression tests.
- Define trace, span, token, cost and project ownership contracts.
- Add threat-model notes for tenant isolation, ingestion abuse, secret handling, retention and data deletion.
- Do not describe the service as production-ready until security and load tests pass.

### Phase 1 — Reliable telemetry and LLM usage

- Add supported provider adapters with explicit SDK-version compatibility.
- Capture model, input tokens, output tokens, cached/reasoning tokens when exposed, latency, status and provider-reported usage.
- Calculate estimated cost from a versioned price catalog; distinguish estimates from provider-billed amounts.
- Support streaming only where usage can be captured reliably; otherwise mark usage as unavailable rather than inventing it.
- Redact secrets and sensitive data before persistence, with configurable policies and tests.
- Use bounded, durable ingestion/export with retry, backpressure, shutdown flush and delivery metrics.

**Acceptance:** provider fixture tests, sync/async/concurrency tests, streaming tests where supported, redaction tests, queue failure tests and end-to-end Docker tests pass.

### Phase 2 — Tenant-safe application

- Introduce PostgreSQL and schema migrations.
- Add user registration/login, verified email and secure session lifecycle.
- Add organizations, invitations, memberships, roles and projects.
- Scope every read/write query by the authenticated organization and project; test cross-tenant access denial.
- Add project ingestion keys with hash-at-rest, rotation, revocation and last-used metadata.
- Add audit events for security-sensitive account and project actions.

**Acceptance:** automated authorization matrix, cross-tenant IDOR tests, migration/restore tests, backup policy and documented incident response.

### Phase 3 — Commercial dashboard

- Show request volume, error rate, latency, input/output tokens and estimated cost.
- Filter by organization, project, environment, model, provider and time range.
- Show per-trace and per-model breakdowns; support export and retention controls.
- Make usage definitions, cost-estimation assumptions and data freshness visible.

**Acceptance:** metrics reconcile against known fixtures; all dashboard endpoints enforce organization/project authorization.

### Phase 4 — Billing and plans

- Integrate Stripe Checkout and Billing Portal.
- Verify webhook signatures and make webhook processing idempotent.
- Enforce plan entitlements and usage limits on the server, not only in the UI.
- Define overage behavior, grace periods, cancellation and failed-payment handling.
- Provide usage visibility and invoice links.

**Acceptance:** test-mode lifecycle covers signup, upgrade, downgrade, cancellation, payment failure, duplicate/out-of-order webhooks and limit enforcement.

### Phase 5 — Launch readiness and brand

- Finalize name, visual identity, domain and legal/trademark review before public launch.
- Publish landing page, docs, onboarding and support/contact process.
- Deploy with HTTPS, managed secrets, rate limits, observability, backups, restore drills and alerts.
- Complete privacy policy, terms, data-processing terms and deletion/export workflows.

**Acceptance:** production checklist signed off; restore and incident drills completed; no unresolved critical/high security findings.

## Initial data model

- `users`: identity and account status.
- `organizations`: billing owner and tenant boundary.
- `memberships`: user, organization, role and invitation state.
- `projects`: organization-owned workspace and environment metadata.
- `project_keys`: hashed ingestion credentials, scopes, revocation and rotation metadata.
- `traces` / `spans`: telemetry with required organization and project ownership.
- `usage_records`: normalized provider/model token and cost records with price-catalog version.
- `subscriptions` / `billing_events`: Stripe references and idempotent webhook processing.
- `audit_events`: security-sensitive changes.

All tenant-owned rows must carry an organization boundary, and project-owned telemetry must also carry a project boundary. Enforce these relationships in database constraints where possible, not only in application code.

## Product and security principles

1. Tenant isolation is a release blocker, not a later enhancement.
2. Browser sessions and SDK ingestion keys are different credentials with different scopes.
3. Never store raw provider API keys or plaintext project secrets.
4. Cost is an estimate unless the provider supplies an authoritative billed amount.
5. Redaction is defense in depth, not a guarantee that arbitrary sensitive content is removed.
6. Do not log hidden model reasoning; capture only explicit application telemetry.
7. Usage limits and billing entitlements are enforced server-side.
8. Preserve data portability, deletion and retention controls from the beginning.

## First implementation sequence

1. Review and harden the proposed SDK/API changes before merging them.
2. Add provider adapter contracts and token/cost fixtures.
3. Add PostgreSQL migrations and tenant-aware repository interfaces.
4. Implement organizations, users and project authorization.
5. Replace the single-project dashboard with authorized project selection and usage views.
6. Add billing only after usage metering is reliable and testable.
