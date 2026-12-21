# Email verification and account registration

## Flow

1. A visitor submits an organization name, email address and a password of at least 12 characters to `POST /api/v1/auth/register`.
2. AgentTrace creates a `pending_verification` user and a random, URL-safe, 256-bit verification token, retaining the organization name until verification.
3. Only the SHA-256 digest of the token is stored. The raw token is sent by email and is never returned by the API.
4. The link expires after 24 hours and can be consumed once through `POST /api/v1/auth/verify-email`.
5. Successful verification atomically activates the user, creates their organization and grants them the active `owner` membership. The organization slug includes a random suffix to avoid collisions. Existing login logic rejects pending users.

Duplicate addresses receive the same generic registration response as new addresses to reduce account enumeration. Registration attempts are rate-limited by normalized email through the database-backed tenant limiter.

## SMTP configuration

Set these variables in the API service environment. Do not commit real credentials:

- `AGENTTRACE_SMTP_HOST`: SMTP hostname.
- `AGENTTRACE_SMTP_PORT`: port (587 for STARTTLS, commonly 465 for implicit TLS).
- `AGENTTRACE_SMTP_USERNAME` and `AGENTTRACE_SMTP_PASSWORD`: optional authentication credentials.
- `AGENTTRACE_SMTP_STARTTLS=1`: enable STARTTLS (default).
- `AGENTTRACE_SMTP_SSL=1`: use implicit TLS instead of STARTTLS.
- `AGENTTRACE_EMAIL_FROM`: verified sender address.
- `AGENTTRACE_DASHBOARD_ORIGIN`: public dashboard origin used to build verification links.

Keep SMTP credentials in the deployment secret manager. The API returns a generic error if delivery is not configured or fails; an undelivered pending account is removed so the visitor can retry.

## Database

SQLite migration 7 and PostgreSQL migration 8 create `email_verification_tokens`, with a unique token digest, user foreign key, expiry and single-use timestamp. SQLite migration 9 and PostgreSQL migration 10 add the organization name retained for onboarding. Existing users and sessions are not modified by the migrations.

## Routes

| Method | Endpoint | Purpose |
| --- | --- | --- |
| POST | `/api/v1/auth/register` | Create pending account and send verification email |
| POST | `/api/v1/auth/verify-email` | Consume a valid token and activate account |

The Next.js dashboard exposes `/register` and `/verify-email` pages and same-origin API proxies. These proxies require the configured Origin and keep the API upstream server-side.

## Operational notes

Configure SMTP before enabling registration. Use HTTPS in hosted environments. The confirmation token is a bearer credential: do not log full URLs, query strings, request bodies or tokens. This increment does not add password reset, resend-verification, MFA, or a customer-facing organization creation wizard.
