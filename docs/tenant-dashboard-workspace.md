# Tenant dashboard workspace

The authenticated `/workspace` page is the tenant-aware dashboard entry point. It lets a signed-in user select one of their active organization memberships and an active project, then reads that project's traces, trace details, and aggregate stats.

## User-session flow

The user signs in through `/login`. The Next.js server exchanges credentials with the backend auth API and stores the opaque user-session token in the `agenttrace_user_session` HttpOnly cookie. Server-rendered pages resolve that session before rendering; missing or expired sessions are redirected to login.

The workspace initializes its organization selector from the active memberships returned by the user-session API. It then requests the active project list and tenant telemetry through the Next.js proxy:

- `GET /api/tenant/organizations/{organization_id}/projects`
- `GET /api/tenant/organizations/{organization_id}/projects/{project_id}/traces`
- `GET /api/tenant/organizations/{organization_id}/projects/{project_id}/traces/{trace_id}`
- `GET /api/tenant/organizations/{organization_id}/projects/{project_id}/stats`

All browser requests go through `/api/tenant/...`. The proxy resolves the HttpOnly user-session cookie, forwards the opaque session token to the API as `X-AgentTrace-Session`, and marks responses `no-store`. The session token is never exposed to browser JavaScript, and the proxy does not forward the legacy global API key.

The FastAPI authorization layer remains authoritative for active account status, organization membership, role permissions, project status, and tenant boundaries. The proxy is not an authorization substitute. Every tenant telemetry query is scoped to both organization and project.

## Related tenant pages

- `/account`: signed-in identity and active organization memberships.
- `/onboarding`: create an organization, its first project, and a project ingestion key.
- `/keys`: list, create, and revoke project ingestion keys for organizations where the user has the required role.
- `/invitations`: create and revoke invitations. The page does not list every pending invitation.
- `/accept-invitation`: accept a shared invitation while signed in to an existing active account.

The key and invitation pages use the same server-side user session and tenant proxy. Mutating proxy requests require an exact configured Origin match; FastAPI performs the authoritative membership and role checks.

## Separation from the legacy dashboard

The original root dashboard route (`/`) remains available for the local monitoring demo and backwards compatibility. It uses a separate legacy shared-password session and legacy telemetry API path. It is not the tenant workspace, and its legacy API-key flow should not be confused with user-session authorization or project ingestion keys.

## Current limitations

This is a local/self-hosted portfolio MVP, not a hosted SaaS. Public self-signup, invitation email delivery, account recovery, billing, quotas, and a full browser end-to-end test suite are not included. Invitation recipients must already have an active account, and invitation links are shared out of band. The tenant user-session flow and the legacy dashboard remain separate.
