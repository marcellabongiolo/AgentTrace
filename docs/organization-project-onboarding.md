# Organization and project onboarding API

## Scope

This increment lets an already authenticated, active user bootstrap a tenant workspace. It does not create user accounts, verify email addresses, send invitations, or issue project ingestion keys. Public signup remains disabled until email verification delivery and distributed abuse controls are available.

## Endpoints

| Method | Endpoint | Purpose |
| --- | --- | --- |
| POST | `/api/v1/organizations` | Create an organization and atomically make the authenticated user its first active owner |
| POST | `/api/v1/organizations/{organization_id}/projects` | Create a project inside an organization where the user has `projects:create` |

Both endpoints require the persistent user session in `X-AgentTrace-Session` and return `Cache-Control: no-store`.

Organization payload:

```json
{
  "name": "Acme Inc.",
  "slug": "acme"
}
```

Project payload:

```json
{
  "name": "Payments API",
  "slug": "payments-api",
  "environment": "production"
}
```

Slugs are lowercase URL-safe identifiers containing letters, digits and hyphens. They must be unique within the organization namespace (organization slugs are globally unique). Project creation is limited to active owners and admins through the existing `projects:create` role permission. Members and viewers cannot create projects.

## Consistency and audit

Organization creation inserts the organization and its initial owner membership in one database transaction; a failure cannot leave an orphaned organization. Project creation is organization-scoped and checks the actor's active membership before persistence. Successful operations emit `organization.created` and `project.created` audit events. Project audit metadata contains only the environment.

## Current limitations

- The caller must already have an active account and session. Account signup and email verification are not part of this increment.
- The API does not automatically create a project or issue an ingestion key. Owners can create projects through this endpoint and manage keys through the existing key-management workflow.
- No dashboard onboarding wizard, billing, quotas, distributed rate limiting, or production deployment is included.
