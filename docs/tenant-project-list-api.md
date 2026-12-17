# Tenant project listing API

Authenticated users can list active projects inside an organization where they
have an active membership with the `traces:read` permission:

`GET /api/v1/organizations/{organization_id}/projects`

The endpoint requires the `X-AgentTrace-Session` user-session header. It returns
only active projects belonging to the requested organization and sets
`Cache-Control: no-store`. Missing or inactive organizations return 404;
users without an active membership and the required permission receive 403.

This endpoint does not create projects, change project status, or grant access
to telemetry. Trace reads continue to require the organization and project IDs
on the tenant-scoped trace endpoints. The legacy dashboard remains separate
until its project selector and tenant-session proxy are implemented.
