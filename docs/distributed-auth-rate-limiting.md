# Database-backed authentication rate limiting

## Status

The authentication API now applies a persistent account-level limit to
`POST /api/v1/auth/login`. The counter is stored in the same database as
tenant identity and uses atomic upserts, so API workers sharing that database
also share the attempt budget.

## Current policy

- Ten login attempts per normalized account identifier in a fixed 15-minute
  window.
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

The rate limiter currently protects the backend user-login endpoint only. It
does not automatically protect public signup, email verification, password
recovery, invitation creation, or project ingestion. Those flows need
endpoint-specific budgets before public exposure.

Changing the rate-limit secret changes the HMAC fingerprints and effectively
starts new buckets. Do not rotate it casually while a window is active.

## Validation

Automated tests cover fixed-window expiry, case-insensitive identifier
normalization, non-storage of the raw email, API-level HTTP 429 behavior, and
shared limits across two API app instances using the same database and secret.
PostgreSQL migration/integration checks run when
`AGENTTRACE_TEST_POSTGRES_URL` is configured.
