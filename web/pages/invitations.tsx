import type { GetServerSideProps } from "next";
import React, { useState } from "react";
import { resolveUserSession, USER_COOKIE, userSessionCookie, type UserSession } from "../lib/user-session";

type Props = { session: UserSession };
type Invitation = { id: string; email: string; role: string; expires_at: string; token: string };

export const getServerSideProps: GetServerSideProps<Props> = async ({ req, res }) => {
  res.setHeader("Cache-Control", "no-store");
  const session = await resolveUserSession(req.cookies[USER_COOKIE]);
  if (!session) {
    res.setHeader("Set-Cookie", userSessionCookie("", true));
    return { redirect: { destination: "/login", permanent: false } };
  }
  return { props: { session } };
};

export default function InvitationsPage({ session }: Props) {
  const [organizationId, setOrganizationId] = useState(session.organizations[0]?.id ?? "");
  const role = session.organizations.find(org => org.id === organizationId)?.role;
  const canManage = role === "owner" || role === "admin";
  const [email, setEmail] = useState("");
  const [inviteRole, setInviteRole] = useState("member");
  const [expires, setExpires] = useState("168");
  const [invitation, setInvitation] = useState<Invitation | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const style: React.CSSProperties = { display: "block", width: "100%", boxSizing: "border-box", background: "#111827", border: "1px solid #334155", color: "#f8fafc", borderRadius: 8, padding: 10, marginTop: 6 };
  const root = organizationId ? `/api/tenant/organizations/${encodeURIComponent(organizationId)}/invitations` : "";

  const create = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!root || !canManage || busy) return;
    setBusy(true); setError(""); setNotice(""); setInvitation(null);
    try {
      const response = await fetch(root, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ email, role: inviteRole, expires_in_hours: Number(expires) }), cache: "no-store" });
      const body = await response.json();
      if (!response.ok) throw new Error(body.error ?? "Unable to create invitation");
      setInvitation(body as Invitation);
      setNotice("Invitation created. Share the link with the recipient using a trusted channel.");
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Unable to create invitation"); }
    finally { setBusy(false); }
  };

  const revoke = async () => {
    if (!root || !invitation || busy || !window.confirm("Revoke this invitation? Its link will stop working.")) return;
    setBusy(true); setError(""); setNotice("");
    try {
      const response = await fetch(`${root}/${encodeURIComponent(invitation.id)}`, { method: "DELETE", cache: "no-store" });
      const body = await response.json();
      if (!response.ok) throw new Error(body.error ?? "Unable to revoke invitation");
      setInvitation(null); setNotice("Invitation revoked.");
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Unable to revoke invitation"); }
    finally { setBusy(false); }
  };

  const invitationUrl = invitation && typeof window !== "undefined"
    ? `${window.location.origin}/accept-invitation#token=${encodeURIComponent(invitation.token)}`
    : "";

  const copy = async () => {
    try { await navigator.clipboard.writeText(invitationUrl); setNotice("Invitation link copied."); }
    catch { setError("Clipboard unavailable. Copy the link manually."); }
  };

  return <main style={{ minHeight: "100vh", background: "#070b14", color: "#f8fafc", fontFamily: "system-ui", padding: 28 }}>
    <div style={{ maxWidth: 760, margin: "0 auto" }}>
      <header style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
        <div><h1 style={{ marginBottom: 4 }}>Organization invitations</h1><p style={{ color: "#94a3b8", marginTop: 0 }}>Signed in as {session.user.email}</p></div>
        <a href="/account" style={{ color: "#93c5fd" }}>Account</a>
      </header>
      <label style={{ display: "block", marginTop: 20 }}>Organization<select aria-label="Organization" value={organizationId} onChange={e => { setOrganizationId(e.target.value); setInvitation(null); }} style={style}>
        {session.organizations.map(org => <option key={org.id} value={org.id}>{org.name} · {org.role}</option>)}
      </select></label>
      {error && <p role="alert" style={{ color: "#fca5a5", border: "1px solid #7f1d1d", borderRadius: 8, padding: 12 }}>{error}</p>}
      {notice && <p role="status" style={{ color: "#86efac", border: "1px solid #166534", borderRadius: 8, padding: 12 }}>{notice}</p>}
      {!canManage ? <section role="status" style={{ border: "1px solid #273244", borderRadius: 12, padding: 20, marginTop: 20 }}><h2>Invitations unavailable</h2><p>Only organization owners and admins can create or revoke invitations.</p></section> :
        <section style={{ border: "1px solid #273244", borderRadius: 12, padding: 20, marginTop: 20 }}>
          <h2 style={{ marginTop: 0 }}>Invite an existing user</h2>
          <p style={{ color: "#94a3b8" }}>The recipient must already have an active account and sign in with the invited email address. Invitations are not emailed automatically.</p>
          <form onSubmit={create}>
            <label>Email address<input type="email" required maxLength={320} value={email} onChange={e => setEmail(e.target.value)} style={style} /></label>
            <label style={{ display: "block", marginTop: 12 }}>Role<select value={inviteRole} onChange={e => setInviteRole(e.target.value)} style={style}>
              <option value="member">Member</option><option value="viewer">Viewer</option>{role === "owner" && <option value="admin">Admin</option>}
            </select></label>
            <label style={{ display: "block", marginTop: 12 }}>Expires after<select value={expires} onChange={e => setExpires(e.target.value)} style={style}>
              <option value="24">24 hours</option><option value="72">3 days</option><option value="168">7 days</option><option value="336">14 days</option><option value="720">30 days</option>
            </select></label>
            <button disabled={busy || !organizationId} style={{ ...style, width: "auto", cursor: busy || !organizationId ? "not-allowed" : "pointer", background: "#1d4ed8", marginTop: 16 }}>{busy ? "Creating…" : "Create invitation"}</button>
          </form>
        </section>}
      {invitation && <section aria-label="Created invitation" style={{ border: "1px solid #b45309", borderRadius: 12, padding: 20, marginTop: 20 }}>
        <h2 style={{ marginTop: 0 }}>Invitation link — share once</h2>
        <p>{invitation.email} · {invitation.role} · expires {new Date(invitation.expires_at).toLocaleString()}</p>
        <p style={{ color: "#fbbf24" }}>The link contains a one-time secret in the URL fragment. Share it privately. The raw token is not stored by this page after it is closed.</p>
        <button onClick={() => void copy()} style={style}>Copy invitation link</button>
        <button disabled={busy} onClick={() => void revoke()} style={{ ...style, width: "auto", marginTop: 10 }}>Revoke invitation</button>
      </section>}
    </div>
  </main>;
}
