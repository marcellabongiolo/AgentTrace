# User authentication and RBAC foundation

## Status

This is an internal implementation foundation, not an enabled customer login or hosted SaaS release. It includes backend authentication endpoints, but the Next.js dashboard still uses the legacy shared-password session and is not yet connected to user accounts.

## Included

- Versioned `user_sessions` table in SQLite and PostgreSQL.
- High-entropy opaque session tokens; only SHA-256 token digests are persisted.
- Eight-hour session expiry and server-side revocation.
- Password hashing with salted PBKDF2-HMAC-SHA256 (600,000 iterations).
- Authentication rejects users unless their account status is `active`.
- Backend endpoints for login, current-user/organization lookup, and logout.
- Organization lookup returns only active memberships in active organizations.
- A server-side role policy for `owner`, `admin`, `member`, and `viewer`.

## Backend API contract

| Method | Endpoint | Purpose |
| --- | --- | --- |
| POST | `/api/v1/auth/login` | Verify an active account and issue a session token |
| GET | `/api/v1/auth/me` | Resolve the session and list active organization memberships |
| POST | `/api/v1/auth/logout` | Revoke the supplied session |

The login response contains the raw session token exactly once. Send it to the other endpoints in the `X-AgentTrace-Session` header. Auth responses use `Cache-Control: no-store`. A future browser integration must call these endpoints from the Next.js server, put the token in an HttpOnly, Secure, SameSite cookie, and never expose it to browser JavaScript, local storage, or client-side API responses.

The API must remain on a private upstream network behind the dashboard/server boundary or an appropriately configured gateway. The login endpoint does not yet provide distributed rate limiting. Do not expose it as a public customer login surface.

## Deliberate boundaries

- Account activation remains an operator-controlled prerequisite until verified invitations, email verification, and account recovery are implemented.
- There is no public signup, password-reset flow, invitation lifecycle, audit trail, or dashboard account-management UI.
- Existing Next.js dashboard login still uses the legacy shared-password configuration and in-memory session implementation. It is not yet backed by these persistent user sessions.
- Existing ingestion API keys remain separate and unchanged.
- The role helper is a policy primitive, not a complete authorization layer for telemetry. Before tenant data is exposed, every route must resolve a session, load the membership for the selected organization, check the requested action with `has_permission`, and use tenant-scoped repository methods. The current telemetry query routes remain protected by the existing project API-key model.

No public onboarding should be enabled until secure cookie handling, CSRF protection, distributed rate limiting, audit events, invitation lifecycle, tenant-aware telemetry ownership, and cross-tenant endpoint tests are complete.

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

SQLite tests cover login, pending-account rejection, session hashing, expiry, revocation, and active organization membership listing. PostgreSQL storage uses the same repository contract; integration coverage remains conditional on `AGENTTRACE_TEST_POSTGRES_URL`.
