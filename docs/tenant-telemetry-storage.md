# Tenant-owned telemetry storage

## Status

This change adds the first tenant-owned telemetry persistence boundary. It is a separate storage path from the existing legacy `traces` table and does not yet expose telemetry to browser user sessions or change SDK ingestion.

## Storage contract

- SQLite migration 3 and PostgreSQL migration 4 create `tenant_traces`.
- Every row requires `organization_id` and `project_id`.
- A composite foreign key requires the project to belong to the supplied organization.
- The composite primary key is `(organization_id, project_id, trace_id)`, so identical trace IDs can exist in different projects without collision.
- `TenantTelemetryRepository` requires organization and project IDs for save, list, detail, and stats operations. There is no unscoped read method.
- List limits are constrained to 1–200. Detail lookups include all three identity columns.

## Compatibility boundary

The existing `traces` table and `TraceStore` remain unchanged for legacy SDK ingestion and project-name API keys. Existing data is not silently assigned to an organization or project. No backfill is performed: an operator must explicitly establish ownership before legacy data can be exposed through a future tenant-aware route.

The new table is not yet wired into ingestion endpoints, project-key issuance, dashboard proxy routes, or user-session authorization. Do not enable tenant telemetry UI or public customer onboarding based on this storage layer alone.

## Validation

SQLite tests cover tenant/project scoping, same trace IDs in separate organizations, project ownership FK rejection, project-local upserts, stats, and list limits. PostgreSQL has an optional integration test using `AGENTTRACE_TEST_POSTGRES_URL` for the same-identifier cross-organization isolation path. The optional test is skipped when that environment variable is absent.
