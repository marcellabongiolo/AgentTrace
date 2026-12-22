# Deployment security

AgentTrace is a single-instance, self-hosted portfolio MVP. Do not expose the API directly to the internet.

## Protected local setup

Copy `.env.example` to `.env` and configure:

- `AGENTTRACE_API_KEY`: a random API credential used by the SDK and legacy dashboard server.
- `AGENTTRACE_DASHBOARD_PASSWORD`: a unique password of 12–256 characters for the legacy root dashboard.
- `AGENTTRACE_SESSION_SECRET`: at least 32 random characters. Generate each secret independently, for example with `python -c "import secrets; print(secrets.token_urlsafe(32))"`.
- `AGENTTRACE_DASHBOARD_ORIGIN`: exactly `http://localhost:3000` locally, or the exact HTTPS origin when hosted. No trailing slash. Other HTTP origins fail closed.

Run `docker compose up --build`. Both Compose files bind API and dashboard ports to 127.0.0.1, require credentials and keep API credentials on the server. The root dashboard at http://localhost:3000 uses the legacy shared-password login. The SDK terminal must separately export the same API key; Python does not automatically load Compose's `.env`.

For development without Docker, configure dashboard variables in `web/.env.local`, plus `AGENTTRACE_INTERNAL_API_URL=http://localhost:8000` and the API key. Configure the API environment independently. Direct API execution still supports keyless trusted local use; always set the key before sharing a service.

## Two dashboard session paths

AgentTrace has two distinct authentication paths; do not treat them as interchangeable:

- **Legacy root dashboard (`/`):** uses `AGENTTRACE_DASHBOARD_PASSWORD`, a process-local session store, and the legacy telemetry API-key path. The session store is limited to 1,000 active sessions and supports one Node process only. Login permits five attempts per minute per socket address; it intentionally does not trust forwarded IP headers. A reverse proxy may make all visitors share one address.
- **Tenant user pages (`/login`, `/account`, `/workspace`, `/onboarding`, `/keys`, `/invitations`):** use individual active accounts and persistent backend user sessions. The Next.js server stores the opaque token in an HttpOnly, SameSite=Lax cookie (Secure on HTTPS); the backend stores only the token digest and supports expiry and revocation. Tenant trace reads enforce organization membership, role permission, and project ownership in FastAPI. Tenant ingestion uses a separate project-scoped bearer key.

The tenant user-session path does not replace the legacy root dashboard login. Public self-signup is disabled; accounts must already be active. Invitation recipients must already have active accounts, and invitation links are shared out of band because this feature does not send email.

## Request and session protections

Both paths require their respective server-side session before protected dashboard data is served. Missing configuration denies access. Login and logout accept POST only and validate the exact configured Origin. The legacy login accepts JSON with a 1 KiB body limit and a maximum 256-character password. Password comparisons use fixed-length hashes and constant-time comparison.

Legacy sessions use 32 random bytes. The process stores only hashes bound to the session secret, with an eight-hour lifetime. Cookies are HttpOnly, SameSite=Lax, host-only and scoped to /. HTTPS origins enable Secure cookies; loopback HTTP works for local Docker. Logout revokes the server-side legacy session, so a copied cookie no longer works. Restarting the dashboard server invalidates all legacy sessions. Never log passwords, API keys or cookies.

The tenant user API has database-backed account-level throttling: ten attempts per normalized account per 15-minute window. This does not replace distributed per-IP limits at the ingress. The Next.js login route also retains a process-local per-IP guard.

## Before public hosting

1. Serve the dashboard through HTTPS. Set its exact external origin, preserve the browser Origin header, and forward only to the private dashboard port.
2. Keep the upstream API private. Do not publicly map port 8000. Use a separate private ingestion path and protect its credentials; legacy API-key and project-key capabilities are distinct from browser-user sessions.
3. Apply gateway request-size, connection and distributed per-IP rate limits. CORS is not authentication. Keep the legacy dashboard to one process until its session store is shared.
4. Store credentials in the host secret manager; never use NEXT_PUBLIC variables for secrets. Back up SQLite, restrict volume access and define telemetry retention. Use synthetic demo traces.
5. Test both login paths, rejected unauthenticated reads, logout/replay rejection, tenant membership boundaries, and HTTPS cookie behavior at the actual hosted origin.

The legacy shared-password login does not provide individual identities, password recovery, MFA, or organization membership. A publicly shared demo password allows visitors to inspect the same legacy telemetry. The tenant user flow adds individual sessions and membership checks, but it remains part of a portfolio MVP and has not received a complete independent security review. Do not infer public-hosting readiness from the presence of these controls.

## Validation

CI runs Python tests, frontend unit and interaction tests, type checking, production build, dependency audit, Docker builds and both Compose configurations. The production HTTP smoke check starts the built Next.js application and verifies legacy login, SSR protection, authenticated proxy access, origin checks, logout and captured-cookie rejection. Additional tests cover user sessions and tenant route authorization. These checks do not replace real-browser or hosted HTTPS verification.

Session design reference: [OWASP Session Management Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html). This reference is guidance, not a security certification.
