# Tenant dashboard workspace

The authenticated `/workspace` page is the tenant-aware dashboard entry point.
It lets a signed-in user select one of their active organization memberships
and an active project, then reads that project's traces and aggregate stats.

All browser requests go through the Next.js server route
`/api/tenant/organizations/{organization_id}/projects/...`. The proxy resolves
the HttpOnly user-session cookie, forwards the opaque session token to the API
as `X-AgentTrace-Session`, and allows only project listing, trace list/detail,
and stats GET routes. It never exposes the session token to browser JavaScript
or forwards the legacy global API key.

The FastAPI authorization layer remains authoritative for membership, role,
organization, project status, and tenant boundaries. The proxy is not an
authorization substitute. Responses are marked no-store.

The existing legacy dashboard route remains unchanged for backwards
compatibility. This first workspace iteration does not yet provide project-key
creation/revocation UI, organization/project creation, invitations, billing,
or end-to-end browser automation.
