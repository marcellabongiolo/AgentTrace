# User authentication and tenant workspace foundation

## Status

This is an internal implementation foundation, not a hosted SaaS release. The Next.js login supports persistent individual user authentication through the backend API and stores the session in an HttpOnly browser cookie. The account page displays the signed-in identity and active organization memberships.

The individual-user session now supports the tenant-aware dashboard flow: organization/project selection, tenant-scoped trace and stats reads, organization/project onboarding, project-key management, and the invitation UI. The original root dashboard remains available through a separate legacy shared-password session.

## Included

- Versioned `user_sessions` table in SQLite and PostgreSQL.
- High-entropy opaque session tokens; only SHA-256 token digests are persisted.
- Eight-hour session expiry and server-side revocation.
- Password hashing with salted PBKDF2-HMAC-SHA256 (600,000 iterations).
- Authentication rejects users unless their account status is `active`.
- Backend endpoints for login, current-user/organization lookup, and logout.
- Organization lookup returns only active memberships in active organizations.
- Next.js server-side login exchanges credentials with the backend and stores the returned opaque token in an HttpOnly, SameSite=Lax cookie (Secure on HTTPS).
- `/account` resolves the backend session on the server and displays active organization memberships; logout revokes the backend session.
- `/workspace` selects an active organization and project and displays tenant-scoped traces and aggregate stats.
- `/onboarding` guides an active user through organization creation, first-project creation, and one-time project-key generation.
- `/keys` provides owner/admin project-key listing, creation, and revocation. Raw secrets are shown only at creation.
- `/invitations` supports creating and revoking invitations; `/accept-invitation` accepts a shared invitation for an existing active account.
- Tenant telemetry routes resolve the user session and enforce active organization membership, role permission, and organization/project ownership on each request.
- Tenant audit events cover selected authentication, membership, key, ingestion, and invitation lifecycle actions.
- A server-side role policy for `owner`, `admin`, `member`, and `viewer`.

## Backend API contract

| Method | Endpoint | Purpose |
| --- | --- | --- |
| POST | `/api/v1/auth/login` | Verify an active account and issue a session token |
| GET | `/api/v1/auth/me` | Resolve the session and list active organization memberships |
| POST | `/api/v1/auth/logout` | Revoke the supplied session |
| POST | `/api/v1/organizations` | Create an organization and its first owner membership |
| POST | `/api/v1/organizations/{organization_id}/projects` | Create a project within an authorized organization |
| GET | `/api/v1/organizations/{organization_id}/projects` | List active projects visible to the current member |
| GET | `/api/v1/organizations/{organization_id}/projects/{project_id}/traces` | List tenant-scoped traces |
| GET | `/api/v1/organizations/{organization_id}/projects/{project_id}/traces/{trace_id}` | Read one tenant-scoped trace |
| GET | `/api/v1/organizations/{organization_id}/projects/{project_id}/stats` | Read tenant-scoped aggregate stats |

Project-key and invitation endpoints are documented in the [project key guide](tenant-project-keys-and-ingestion.md) and [invitation workflow](dashboard-invitations.md).

The login response contains the raw session token exactly once. Send it to backend endpoints in the `X-AgentTrace-Session` header. Auth responses use `Cache-Control: no-store`. The Next.js server stores the token in the `agenttrace_user_session` HttpOnly cookie; it is not exposed to browser JavaScript, local storage, or client-side API responses. The cookie is SameSite=Lax and Secure when the configured dashboard origin uses HTTPS.

The API must remain on a private upstream network behind the dashboard/server boundary or an appropriately configured gateway. The login endpoint has database-backed account-level throttling. Set the same `AGENTTRACE_RATE_LIMIT_SECRET` on every API instance to share the HMAC fingerprints and attempt budgets; the configured API key is used as a fallback. This does not replace distributed per-IP limits at the ingress, and the endpoint is not a public customer-login surface.

## Tenant authorization and data paths

The tenant dashboard's browser requests pass through the Next.js same-origin proxy. The proxy resolves the HttpOnly user-session cookie and forwards the opaque token to FastAPI as `X-AgentTrace-Session`. The API remains authoritative: it checks the active account, organization membership, requested role permission, and project ownership before querying tenant telemetry.

Tenant trace list, detail, and stats operations require both organization and project IDs. The repository also scopes every query by both IDs. Project ingestion uses a separate project-scoped bearer key with the `traces:write` capability; a browser-user session is not an ingestion credential.

The original local dashboard and legacy telemetry endpoints remain separate and continue to use the legacy shared-password/API-key flow. See the [tenant workspace guide](tenant-dashboard-workspace.md) for the separation between these paths.

## Deliberate boundaries

- Account activation remains operator-controlled. Public self-signup is disabled.
- Invitation recipients must already have an active account. Invitation links are shared out of band; the feature does not send email or activate accounts.
- Email verification delivery, public signup, password recovery, general user management, billing, quotas, and a hosted deployment are not part of the current local MVP.
- The invitation page can revoke invitations created in the current page session; it does not list every pending invitation.
- The legacy root dashboard still uses its separate shared-password, process-local session implementation.
- Individual user sessions and tenant RBAC do not constitute a production security certification. Keep the API private and complete an independent end-to-end review before any public deployment.
- The tenant foundation is a self-hosted portfolio implementation; it does not mean public customer onboarding or a hosted SaaS is available.

No public onboarding should be enabled until distributed per-IP throttling at the ingress, account activation and recovery workflows, complete operational controls, and an end-to-end security review are complete. Database-backed per-account login throttling is implemented; see the [rate-limit guide](distributed-auth-rate-limiting.md). The browser login/logout routes validate the exact configured Origin; the account cookie is HttpOnly and SameSite=Lax.

## Session contract

A successful login returns a random URL-safe token once. Persist only its SHA-256 digest. Logout revokes the digest server-side. Expired, revoked, or disabled-user sessions must fail resolution. Never log the raw token or token digest.

## Role policy

| Action | owner | admin | member | viewer |
| --- | --- | --- | --- | --- |
| Read traces | yes | yes | yes | yes |
| Create/update projects | yes | yes | no | no |
| Manage project keys | yes | yes | no | no |
| Manage members | yes | yes | no | no |
| Manage organization | yes | yes | no | no |
| Delete organization | yes | no | no | no |

Project ingestion remains a separate project-key capability, not a browser-user permission.

## Validation

SQLite tests cover login, pending-account rejection, session hashing, expiry, revocation, active organization memberships, tenant-scoped project and telemetry reads, onboarding, project-key behavior, and invitation lifecycle operations. Dashboard tests cover cookie flags, server-side credential exchange, session resolution/revocation, tenant proxy paths, and the production HTTP smoke flow. PostgreSQL storage uses the same repository contract; integration coverage remains conditional on `AGENTTRACE_TEST_POSTGRES_URL`.
