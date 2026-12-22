# Tenant project listing API

Authenticated users can list active projects inside an organization where they have an active membership with the `traces:read` permission:

`GET /api/v1/organizations/{organization_id}/projects`

The endpoint requires the `X-AgentTrace-Session` user-session header. It returns only active projects belonging to the requested organization and sets `Cache-Control: no-store`. Missing or inactive organizations return 404; users without an active membership and the required permission receive 403.

This endpoint only lists projects: it does not create projects, change project status, or grant organization membership. After selecting a project, an authorized member can use the separate tenant-scoped trace list, trace detail, and stats endpoints. Those routes independently check the user's session, membership, role permission, and organization/project ownership on every request.

The Next.js `/workspace` page uses this endpoint to populate its project selector through the server-side tenant proxy. The original root dashboard remains separate and continues to use the legacy shared-password session and legacy telemetry path.
