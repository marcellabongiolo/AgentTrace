# Password recovery

## Flow

- A visitor submits an email to `POST /api/v1/auth/request-password-reset`.
- The API always returns the same generic success message for existing and unknown addresses.
- For an active account, a cryptographically random token is generated. Only its SHA-256 digest is stored.
- The link is delivered through the configured SMTP service and expires after 30 minutes.
- `POST /api/v1/auth/reset-password` consumes the token once, validates the new password (12–1024 characters), updates its password hash and revokes every existing session for the account.

## SMTP

Password recovery reuses the SMTP variables documented in [email verification](email-verification.md). Configure `AGENTTRACE_DASHBOARD_ORIGIN` to the public HTTPS dashboard origin. Never commit credentials or log reset tokens or full reset URLs.

## Database

SQLite migration 8 and PostgreSQL migration 9 create `password_reset_tokens`. Token digests are unique and linked to the user with cascading deletion.

## Endpoints

| Method | Endpoint | Purpose |
| --- | --- | --- |
| POST | `/api/v1/auth/request-password-reset` | Request a reset email |
| POST | `/api/v1/auth/reset-password` | Consume token and change password |

The dashboard provides `/forgot-password` and `/reset-password`. Both same-origin API proxies validate the Origin header and disable caching.

Requests are rate-limited by normalized email. A successful reset revokes all active sessions, requiring sign-in again on every device.
