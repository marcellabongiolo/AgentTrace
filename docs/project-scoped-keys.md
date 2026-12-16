# Project-scoped ingestion keys (preview)

TracePilot can route telemetry to separate logical projects using different ingestion credentials. This is an early isolation boundary for SDK ingestion and API reads; it is not yet organization/user authentication or a complete hosted multi-tenant system.

## Configure

Keep the legacy key for the default dashboard/project:

- \`AGENTTRACE_API_KEY\`: credential for the default project and the existing dashboard server.

Optionally add keys for additional projects:

- \`AGENTTRACE_PROJECT_KEYS\`: comma-separated \`project-name:secret\` pairs.

Example using generated, URL-safe secrets:

\`\`\`dotenv
AGENTTRACE_API_KEY=replace-with-a-long-random-default-secret
AGENTTRACE_PROJECT_KEYS=customer-a:replace-with-random-secret-a,customer-b:replace-with-random-secret-b
AGENTTRACE_ALLOW_ANONYMOUS=
\`\`\`

Generate secrets locally, for example:

\`\`\`bash
python -c "import secrets; print(secrets.token_urlsafe(32))"
\`\`\`

Do not commit real credentials, put them in browser-visible variables, or paste them into source code. Restart the API after changing credentials.

## Use from an SDK

Pass the corresponding project's key to the SDK:

\`\`\`python
from agenttrace import AgentTrace

tracer = AgentTrace(
    api_key="customer-a-secret-from-your-secret-manager",
    endpoint="https://your-private-api.example/api/v1/traces",
)
\`\`\`

The API uses the bearer credential to determine the project. List, detail, statistics and diagnostics endpoints are scoped to that same project. A credential for one project cannot read another project's traces.

## Current limitations

- Keys are supplied through environment configuration. There is no UI to create, hash, rotate or revoke them yet.
- The dashboard still uses the default project key and does not yet offer a project switcher.
- Project names are logical labels, not organization membership or billing accounts.
- The SQLite schema uses globally unique trace IDs. Reusing an existing trace ID in another project is rejected with HTTP 409.
- This feature does not replace HTTPS, private network boundaries, rate limiting, backups or a production secrets manager.
- Anonymous mode is only for isolated local tests. Do not enable it on a shared or hosted service.

Before selling hosted access, move to PostgreSQL with organization/project foreign keys, store only hashes of ingestion secrets, add key rotation/revocation and enforce tenant authorization in every data-access path.
