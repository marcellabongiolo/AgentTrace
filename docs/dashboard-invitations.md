# Dashboard invitation workflow

The authenticated dashboard exposes `/invitations` for organization owners and admins.

## Create and revoke

- Select an organization and invite an existing account by email.
- Choose member or viewer; only owners may invite admins, enforced by the API.
- Choose an expiry between 24 hours and 30 days.
- The API returns the invitation token once. The dashboard creates a link with the token in the URL fragment (`#token=...`), so it is not sent in the initial HTTP request or ordinary referrer headers.
- Share the link through a trusted channel. No email is sent by this feature.
- The creator can revoke the invitation while the page remains open. The API records the lifecycle event without storing the raw token in audit metadata.

## Accept

The recipient signs in to an existing active account and opens `/accept-invitation`. The page reads the token from the URL fragment, removes the fragment from browser history, and submits the token to the authenticated server-side proxy. The backend verifies the invitation hash, expiry, revocation state, and normalized account email, then creates an active membership. Acceptance is single-use.

## Security and limitations

- No public signup, email verification, password reset, email delivery, or account activation is implemented.
- Only an active user session can create or accept invitations.
- Invitation tokens are bearer secrets; share them privately and revoke them if exposed.
- The UI only retains the raw token in transient component state. It is not written to local storage or cookies.
- The invitation page does not list all pending invitations; it can revoke the invitation created in the current page session.
