# User authentication and RBAC foundation

## Status

This is an internal implementation foundation, not an enabled customer login or hosted SaaS release. It intentionally adds no public signup, email-verification flow, password-reset flow, browser session cookie, or dashboard account-management endpoint.

## Included in this slice

- Versioned `user_sessions` table in SQLite and PostgreSQL.
- High-entropy opaque session tokens; only SHA-256 token digests are persisted.
- Eight-hour session expiry and server-side revocation.
- Password hashing with salted PBKDF2-HMAC-SHA256 (600,000 iterations).
- Authentication rejects users unless their account status is `active`.
- A server-side role policy for `owner`, `admin`, `member`, and `viewer`.
- Tenant repository lookups for normalized email, organization membership, and session identity.

## Deliberate boundaries

- Account activation remains an operator-controlled prerequisite until email verification and recovery are implemented.
- Existing Next.js dashboard login still uses the legacy shared-password configuration and its current session implementation. It is not yet backed by these user sessions.
- Existing ingestion API keys remain separate and unchanged.
- The policy helper does not itself authorize an HTTP request. Every future route must resolve a session, load the membership for the selected organization, check the action with `has_permission`, and then use tenant-scoped repository methods.
- No public onboarding should be enabled until CSRF protection, secure cookie handling, rate limiting appropriate to multi-instance deployment, audit events, invitation lifecycle, and cross-tenant endpoint tests are complete.

## Session contract

A successful login returns a random URL-safe token once. Store it in an HttpOnly, Secure, SameSite cookie at the web boundary. Never return or log the token hash, and never persist the raw token. Logout revokes the digest server-side. Expired, revoked, or disabled-user sessions must fail resolution.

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

SQLite unit tests cover password verification, pending-account rejection, session hashing, expiry, revocation, and role decisions. PostgreSQL lifecycle coverage is optional and runs when `AGENTTRACE_TEST_POSTGRES_URL` is configured.
