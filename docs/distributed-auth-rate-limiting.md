# Database-backed authentication rate limiting

## Status

The authentication API applies persistent identifier-level limits to
`POST /api/v1/auth/login`, `POST /api/v1/auth/signup`, and
`POST /api/v1/auth/verify-email`. Counters are stored in the same database as
tenant identity and use atomic upserts, so API workers sharing that database
also share the attempt budgets. Public signup remains disabled by default.

## Current policy

- Login: ten attempts per normalized account identifier in a fixed 15-minute
  window.
- Signup: three attempts per normalized email identifier in a one-hour window.
- Email verification: ten attempts per token fingerprint in a fixed 15-minute
  window. Invalid tokens are checked against storage before password hashing.
- The counter is incremented before credential verification, so both successful
  and unsuccessful attempts consume the budget.
- The API returns HTTP 429 and a `Retry-After` header after the budget is
  exhausted.
- Email identifiers are trimmed and case-folded before fingerprinting.
- The database stores an HMAC-SHA256 fingerprint, not the submitted email
  address or password.
- SQLite schema version 6 and PostgreSQL schema version 7 create the shared
  `auth_rate_limit_buckets` table.

The HMAC key is selected from `AGENTTRACE_RATE_LIMIT_SECRET` when set,
otherwise from `AGENTTRACE_API_KEY` or the first configured project API
key. For a multi-instance deployment, explicitly set the same randomly
generated `AGENTTRACE_RATE_LIMIT_SECRET` on every API instance and keep it
stable during rollouts. When no stable configured key exists, the application
falls back to a process-generated secret; that fallback does not share buckets
between separately started API processes and is intended only for local use.

## Deployment boundary

This is account-level throttling, not a complete distributed IP rate limiter.
The Next.js login route retains its existing process-local per-IP guard.
Production ingress should also enforce distributed per-IP and request-volume
limits, and the API should remain on a private network behind the dashboard or
an appropriately configured gateway.

These database-backed budgets protect login, opt-in signup, and email-token
verification. They do not provide a distributed IP/request-volume limit and do
not automatically protect password recovery, invitation creation, or project
ingestion. Each public flow still needs endpoint-specific budgets and ingress
controls before public exposure. Signup also uses a process-local per-IP limit
in the Next.js same-origin route; that local safeguard is not a substitute for
distributed limits at the reverse proxy or gateway.

Changing the rate-limit secret changes the HMAC fingerprints and effectively
starts new buckets. Do not rotate it casually while a window is active.

## Validation

Automated tests cover fixed-window expiry, case-insensitive identifier
normalization, non-storage of the raw email, API-level HTTP 429 behavior, and
shared limits across two API app instances using the same database and secret.
PostgreSQL migration/integration checks run when
`AGENTTRACE_TEST_POSTGRES_URL` is configured.
