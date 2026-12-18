# User authentication and RBAC foundation

## Status

This is an internal implementation foundation, not a hosted SaaS release. The Next.js login page supports persistent individual user authentication through the backend API and sets an HttpOnly browser cookie. An opt-in email verification flow can create pending accounts; signup remains disabled by default. The account page displays the signed-in identity and active organization memberships. The legacy shared-password login remains available for the original local telemetry dashboard.

## Included

- Versioned `user_sessions` table in SQLite and PostgreSQL.
- High-entropy opaque session tokens; only SHA-256 token digests are persisted.
- Eight-hour session expiry and server-side revocation.
- Password hashing with salted PBKDF2-HMAC-SHA256 (600,000 iterations).
- Authentication rejects users unless their account status is `active`.
- Opt-in signup creates `pending_verification` users without a password; an email token must be consumed before the user chooses a password and the account becomes active.
- Backend endpoints for login, current-user/organization lookup, and logout.
- Organization lookup returns only active memberships in active organizations.
- Next.js server-side login exchanges credentials with the backend and stores the returned opaque token in an HttpOnly, SameSite=Lax cookie (Secure on HTTPS).
- `/account` resolves the backend session on the server and displays active organization memberships; logout revokes the backend session.
- A server-side role policy for `owner`, `admin`, `member`, and `viewer`.

## Backend API contract

| Method | Endpoint | Purpose |
| --- | --- | --- |
| POST | `/api/v1/auth/signup` | Create a pending account and send a verification link (opt-in) |\n| POST | `/api/v1/auth/verify-email` | Consume the verification token and set the account password |\n| POST | `/api/v1/auth/login` | Verify an active account and issue a session token |
| GET | `/api/v1/auth/me` | Resolve the session and list active organization memberships |
| POST | `/api/v1/auth/logout` | Revoke the supplied session |

The login response contains the raw session token exactly once. Send it to the other endpoints in the `X-AgentTrace-Session` header. Auth responses use `Cache-Control: no-store`. The Next.js server calls these endpoints and stores the token in the `agenttrace_user_session` HttpOnly cookie. It never exposes the token to browser JavaScript, local storage, or client-side API responses. The cookie is SameSite=Lax and Secure when the configured dashboard origin uses HTTPS.

The API must remain on a private upstream network behind the dashboard/server boundary or an appropriately configured gateway. Login and signup now have database-backed per-identifier throttling. Set the same `AGENTTRACE_RATE_LIMIT_SECRET` on every API instance to share the HMAC fingerprints and attempt budgets; the configured API key is used as a fallback. This does not replace distributed per-IP limits at the ingress, and the auth surface is not yet ready for public customer traffic.

## Deliberate boundaries

- Account activation remains an operator-controlled prerequisite until verified invitations, email verification, and account recovery are implemented.
- There is no public signup, password-reset flow, invitation lifecycle, audit trail, or user-management UI.
- The new individual user session currently grants access only to the account/membership page. Telemetry reads are deliberately not enabled for user sessions until trace ownership, organization/project selection, and per-request RBAC are implemented.
- The legacy shared-password login remains available for the existing single-operator telemetry dashboard and continues to use its in-memory session implementation.
- Existing ingestion API keys remain separate and unchanged.
- The role helper is a policy primitive, not a complete authorization layer for telemetry. Before tenant data is exposed, every route must resolve a session, load the membership for the selected organization, check the requested action with `has_permission`, and use tenant-scoped repository methods. The current telemetry query routes remain protected by the existing project API-key model.

No public onboarding should be enabled until distributed per-IP throttling at the ingress, account recovery, audit coverage, tenant-aware telemetry ownership, organization/project selection, per-request RBAC, and cross-tenant endpoint tests are complete. Database-backed per-account login/signup throttling and opt-in email verification are implemented; see the [rate-limit guide](distributed-auth-rate-limiting.md) and [verified signup guide](email-verification-signup.md). The browser login/logout routes validate the exact configured Origin; the account cookie is HttpOnly and SameSite=Lax.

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

SQLite tests cover login, pending-account rejection, session hashing, expiry, revocation, and active organization membership listing. Dashboard tests cover cookie flags, server-side credential exchange, session resolution/revocation, and a production HTTP smoke flow for both user and legacy login. PostgreSQL storage uses the same repository contract; integration coverage remains conditional on `AGENTTRACE_TEST_POSTGRES_URL`.
