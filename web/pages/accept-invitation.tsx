import type { GetServerSideProps } from "next";
import React, { useEffect, useState } from "react";
import { resolveUserSession, USER_COOKIE, userSessionCookie, type UserSession } from "../lib/user-session";

type Props = { session: UserSession };
export const getServerSideProps: GetServerSideProps<Props> = async ({ req, res }) => {
  res.setHeader("Cache-Control", "no-store");
  const session = await resolveUserSession(req.cookies[USER_COOKIE]);
  if (!session) {
    res.setHeader("Set-Cookie", userSessionCookie("", true));
    return { redirect: { destination: "/login", permanent: false } };
  }
  return { props: { session } };
};

export default function AcceptInvitationPage({ session }: Props) {
  const [token, setToken] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  useEffect(() => {
    const value = new URLSearchParams(window.location.hash.slice(1)).get("token") ?? "";
    if (/^[A-Za-z0-9_-]{32,128}$/.test(value)) setToken(value);
    else setError("Invitation link is missing or malformed.");
    window.history.replaceState(null, "", window.location.pathname);
  }, []);

  const accept = async () => {
    if (!token || busy) return;
    setBusy(true); setError(""); setNotice("");
    try {
      const response = await fetch("/api/tenant/invitations/accept", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ token }), cache: "no-store" });
      const body = await response.json();
      if (!response.ok) throw new Error(body.error ?? "Unable to accept invitation");
      setToken("");
      setNotice(`Invitation accepted. Your organization role is ${body.role}.`);
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Unable to accept invitation"); }
    finally { setBusy(false); }
  };

  return <main style={{ minHeight: "100vh", display: "grid", placeItems: "center", background: "#070b14", color: "#f8fafc", fontFamily: "system-ui", padding: 24 }}>
    <section style={{ maxWidth: 520, width: "100%", border: "1px solid #273244", borderRadius: 12, padding: 24, background: "#111827" }}>
      <h1>Accept organization invitation</h1>
      <p>Signed in as <strong>{session.user.email}</strong></p>
      <p>The invitation must be addressed to this account's email. It can only be accepted once and before it expires.</p>
      {error && <p role="alert" style={{ color: "#fca5a5" }}>{error}</p>}
      {notice && <p role="status">{notice}</p>}
      {!notice && <button disabled={!token || busy} onClick={() => void accept()} style={{ padding: 12 }}>{busy ? "Accepting…" : "Accept invitation"}</button>}
      {notice && <p><a href="/account" style={{ color: "#93c5fd" }}>View your account and organizations</a></p>}
    </section>
  </main>;
}
