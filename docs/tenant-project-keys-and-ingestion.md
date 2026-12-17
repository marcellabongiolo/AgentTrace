# Tenant project keys and trace ingestion

## Issue and revoke keys

An authenticated organization owner or admin can issue a project ingestion key:

`POST /api/v1/organizations/{organization_id}/projects/{project_id}/keys`

The optional JSON body accepts an expiration timestamp and scopes:

```json
{
  "scopes": ["traces:write"],
  "expires_at": "2027-01-01T00:00:00Z"
}
```

The response contains the raw secret exactly once and sets `Cache-Control: no-store`.
Only a SHA-256 digest, public key prefix, scope, timestamps and project ownership
are persisted. Store the returned secret in a secret manager; it cannot be
retrieved later. The current release supports only the `traces:write` scope.

An owner or admin can revoke a key:

`DELETE /api/v1/organizations/{organization_id}/projects/{project_id}/keys/{key_id}`

Revocation is immediate for subsequent ingestion requests.

## Ingest telemetry

Send the normal TracePayload schema to:

`POST /api/v1/tenant/traces`

Authenticate with:

`Authorization: Bearer <project-key>`

The server resolves organization and project ownership from the credential.
The request body cannot select or override a tenant. The server checks the
credential digest, active organization/project, revocation, expiration and
`traces:write` scope before redacting and storing the trace in
`tenant_traces`. Tenant reads remain behind user sessions and organization
membership authorization.

The legacy `POST /api/v1/traces` endpoint and environment-configured
`AGENTTRACE_API_KEY` / `AGENTTRACE_PROJECT_KEYS` behavior remain unchanged
and continue to write only to the legacy trace store.

## Security boundaries and remaining work

- Raw project secrets are returned only at creation; the database stores hashes.
- Owners/admins manage keys; members/viewers cannot issue or revoke them.
- Project keys are scoped to one project and the `traces:write` capability.
- Revoked, expired, inactive, malformed and wrong-scope credentials are rejected.
- Redaction runs before tenant telemetry persistence.
- The project key hash uses SHA-256 and is compared with constant-time
  `hmac.compare_digest` after locating the key record by its embedded UUID.
- The authenticated dashboard provides project key listing, creation and revocation at `/keys`; raw secrets appear only in the creation response and are shown once in the UI. The list endpoint deliberately selects metadata only and never reads or returns `secret_hash`.
- Dashboard write requests are same-origin checked by the Next.js proxy before forwarding. FastAPI still performs the authoritative session, membership, project and role checks.
- Automated key rotation, rate limits, audit events, quotas, retention, signup/invitations and billing are not implemented.
- SQLite and PostgreSQL paths share the repository interface; PostgreSQL
  integration coverage requires `AGENTTRACE_TEST_POSTGRES_URL`.

Do not expose public customer onboarding or claim production readiness until
rate limiting, audit logging, key lifecycle UX, operational backups, monitoring,
and end-to-end security review are complete.
