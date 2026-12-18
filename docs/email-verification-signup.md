# Verified email signup

## Status

This is an opt-in account creation flow, not a public SaaS launch. Signup is
disabled by default and requires an explicitly configured TLS SMTP transport.
New users do not choose a password until they open the verification email.

## Flow

1. The user submits an email address at `/signup`.
2. The API creates or reuses a `pending_verification` account without a
   password hash and sends a one-time email verification link.
3. The recipient opens `/verify-email`, chooses a password of at least 12
   characters, and submits the token.
4. The API atomically consumes the token, stores a PBKDF2-HMAC-SHA256 password
   hash, marks the account active, and records `email_verified_at`.
5. The token cannot be reused. A new signup request for a pending account
   replaces any previous unconsumed token.

The verification token contains 256 bits of random entropy. Only its SHA-256
digest is persisted. The raw token is sent only in the email link's URL
fragment (`#token=...`); fragments are not sent in the HTTP request to the
dashboard server. The verification page removes the fragment from browser
history before submitting the token. Tokens expire after 30 minutes.

## Privacy and abuse controls

- Signup returns the same generic HTTP 202 response for new, existing, and
  already-active addresses, reducing account enumeration.
- Passwords are not accepted at signup time. The mailbox owner chooses the
  password only after receiving the verification token.
- Signup is limited to three requests per normalized email per hour.
- Verification attempts are limited to ten requests per token fingerprint per
  15-minute window. The opaque token is HMAC-fingerprinted for throttling.
- The existing Next.js BFF also applies a process-local per-IP request limit.
  This is not a distributed IP limiter and does not replace edge/gateway
  protection.
- Email delivery runs in an in-process background task after the generic HTTP
  response. Delivery failures revoke the newly issued token and do not expose
  SMTP details or account existence in the API response. The user can retry later.

## Configuration

Keep `AGENTTRACE_PUBLIC_SIGNUP_ENABLED=0` unless the deployment is prepared
for customer-facing traffic. To enable the feature, set
`AGENTTRACE_PUBLIC_SIGNUP_ENABLED=1` on both API and dashboard, configure the
same exact `AGENTTRACE_DASHBOARD_ORIGIN` used by the dashboard, and provide the
SMTP settings to the API:

| Variable | Purpose |
| --- | --- |
| `AGENTTRACE_EMAIL_HOST` | SMTP host |
| `AGENTTRACE_EMAIL_PORT` | SMTP port; defaults to 587 |
| `AGENTTRACE_EMAIL_FROM` | Sender address |
| `AGENTTRACE_EMAIL_USERNAME` | Optional SMTP username |
| `AGENTTRACE_EMAIL_PASSWORD` | Optional SMTP password; must be paired with username |
| `AGENTTRACE_EMAIL_USE_SSL` | Set to `1` for implicit TLS (typically port 465); otherwise STARTTLS is required |

The application refuses to start with signup enabled if SMTP settings are
missing or the dashboard origin is not a trusted HTTPS origin (plain HTTP is
accepted only for localhost development). Configure SMTP credentials through
the deployment's secret manager or environment injection. Do not commit them
to `.env.example`, source control, images, or logs.

## API

| Method | Endpoint | Purpose |
| --- | --- | --- |
| POST | `/api/v1/auth/signup` | Create a pending account and send a verification link |
| POST | `/api/v1/auth/verify-email` | Consume a valid token and set the user's password |

Both endpoints return `Cache-Control: no-store`. The signup response does not
return the token. The browser uses the same-origin Next.js routes
`/api/signup` and `/api/verify-email`; the backend API should remain private
behind that server boundary or a trusted gateway.

## Release gates and limitations

This implementation does not include password reset/recovery, resend-specific
UX, a durable email queue/retries, bounce handling, provider webhooks, CAPTCHA,
or distributed per-IP rate limiting. The background delivery task is not
durable and relies on SMTP availability; a process exit can interrupt an
in-flight send. The email verification table has SQLite migration version
7 and PostgreSQL migration version 8.

Keep public signup disabled until distributed per-IP/request-volume limits are
configured at the ingress, account recovery and security audit are complete,
and the deployment has been reviewed for tenant authorization and data
isolation. This branch does not make the SaaS production-ready.
