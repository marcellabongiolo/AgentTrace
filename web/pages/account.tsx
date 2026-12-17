import type { GetServerSideProps } from "next";
import React from "react";
import { USER_COOKIE, resolveUserSession, userSessionCookie, type UserSession } from "../lib/user-session";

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

export default function AccountPage({ session }: Props) {
  return (
    <main style={{ minHeight: "100vh", background: "#070b14", color: "#f8fafc", fontFamily: "system-ui", padding: 28 }}>
      <section style={{ maxWidth: 760, margin: "40px auto", border: "1px solid #273244", borderRadius: 12, padding: 24, background: "#111827" }}>
        <h1>TracePilot account</h1>
        <p>Signed in as <strong>{session.user.email}</strong></p>
        <p><a href="/workspace" style={{ color: "#93c5fd" }}>Open tenant workspace</a></p>
        <p><a href="/keys" style={{ color: "#93c5fd" }}>Manage project ingestion keys</a></p>
        <p><a href="/invitations" style={{ color: "#93c5fd" }}>Manage organization invitations</a></p>
        <h2>Organizations</h2>
        {session.organizations.length === 0 ? (
          <p role="status">Your account is active, but it has no active organization membership yet. Ask an organization owner to add you.</p>
        ) : (
          <ul>
            {session.organizations.map((organization) => (
              <li key={organization.id}>
                <strong>{organization.name}</strong> — {organization.role}
              </li>
            ))}
          </ul>
        )}
        <p style={{ color: "#fbbf24" }}>
          Organization-scoped trace access is not enabled yet. This account page confirms identity and membership only; it does not expose telemetry from another project or organization.
        </p>
        <button type="button" onClick={async () => {
          const response = await fetch("/api/user-logout", { method: "POST" });
          if (response.ok) window.location.assign("/login");
        }}>Sign out</button>
      </section>
    </main>
  );
}
