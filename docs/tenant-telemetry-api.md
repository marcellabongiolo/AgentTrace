# Tenant telemetry API authorization

## Endpoints

The tenant-scoped read API is exposed under an explicit organization and project path:

- `GET /api/v1/organizations/{organization_id}/projects/{project_id}/traces`
- `GET /api/v1/organizations/{organization_id}/projects/{project_id}/traces/{trace_id}`
- `GET /api/v1/organizations/{organization_id}/projects/{project_id}/stats`

Requests authenticate with the existing opaque user session in the `X-AgentTrace-Session` header. The session token is resolved by the persistent auth service; API keys and anonymous legacy mode do not grant access to these routes.

## Authorization on every request

The API checks all of the following before accessing tenant telemetry:

1. The user session is valid and the account is active.
2. The organization exists and is active.
3. The user has an active membership in that organization.
4. The membership role grants `traces:read`.
5. The requested project belongs to the requested organization and is active.

Membership or role failures return 403. A missing, suspended, or organization/project mismatch returns 404 for the project boundary. Every repository query then includes both organization and project IDs.

## Scope and limitations

This increment is read-only. It does not yet add tenant-scoped ingestion, project-key issuance/verification, organization/project creation routes, invitations, or dashboard project selection. Legacy API-key and anonymous development routes remain unchanged and continue to address the legacy trace store.

Do not expose these endpoints to a public signup flow until invitation/activation, key management, rate limiting, audit logging, and end-to-end tenant ingestion are complete.
