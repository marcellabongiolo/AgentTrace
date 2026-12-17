# Dashboard onboarding wizard

The authenticated `/onboarding` page guides an existing active user through creating an organization, its first project, and a project ingestion key.

## Flow

1. Create an organization. The API atomically creates the organization and the current user as its first active owner.
2. Create a project in that organization. The API enforces the existing `projects:create` permission.
3. Generate a `traces:write` ingestion key through the existing project-key endpoint. The raw secret is shown once in the page's transient React state and is not written to local storage, cookies, or server-side session state.

The page uses the same server-side session proxy as the workspace and key-management page. Mutating proxy requests require an exact configured Origin match. The proxy only forwards the explicit organization, project, and key paths and methods.

## SDK secret handling

Copy the key into a deployment secret manager or environment variable such as `AGENTTRACE_PROJECT_KEY`. Never commit it to source control or paste it into logs. The page intentionally uses a generic placeholder in its SDK setup snippet; it does not embed the generated secret in the snippet.

## Scope and limitations

- Requires an existing active user account and authenticated session.
- Does not implement public signup, email verification, invitation delivery, billing, or production deployment.
- The generated key is displayed once; navigating away or refreshing loses the plaintext value. Create a replacement key if it was not saved securely, and revoke any key that may have been exposed.
