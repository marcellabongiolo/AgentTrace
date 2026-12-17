# Tenant audit events

The tenant audit trail records selected security-relevant actions in an append-only
table. The initial increment captures:

- project ingestion key creation and revocation;
- successful tenant trace ingestion;
- successful login, failed login attempts for known active organization members, and logout;
- organization membership role and status changes.

Each event is scoped to an organization and may include project, actor, resource,
a small structured metadata object and creation time. Raw project secrets,
session tokens, trace payloads, prompts and provider responses are not copied
into audit metadata. Login-failure events contain only a generic reason and target account ID; unknown email addresses do not create organization events.

## API

`GET /api/v1/organizations/{organization_id}/audit-events?limit=50&before_id=123`

Requires an active user session and an active organization membership with
`organization:manage` (currently owner/admin). Results are organization-scoped,
ordered newest first and paginated using the last returned numeric event ID as
`before_id`. The maximum page size is 200 and responses are `Cache-Control: no-store`.

## Membership updates

`PATCH /api/v1/organizations/{organization_id}/members/{user_id}` accepts a complete `{ "role": "...", "status": "..." }` update. Active owners and admins may manage memberships; only owners may change owner/admin roles. A user cannot change their own membership through this endpoint. Successful changes record before/after role and status values without copying email addresses or credentials.

## Storage and limitations

SQLite and PostgreSQL use separate schema version markers and an index on
organization plus event time/ID. The repository exposes insert and list
operations only; there is no update/delete API. This is application-level
append-only behavior, not tamper-proof or WORM storage: database administrators
can still modify rows. Membership role/status changes are emitted through the owner/admin membership update endpoint. Events are not yet emitted for organization changes or key authentication failures. Login attempts for unknown email addresses cannot be attributed to an organization and are intentionally not recorded in this tenant-scoped trail.
Retention/export, alerting, and stronger tamper-evidence remain future work.
