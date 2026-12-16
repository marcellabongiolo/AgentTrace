import React, { useState } from "react";
import type { GetServerSideProps } from "next";
import { COOKIE, configuration, verifySession } from "../lib/session";
import { USER_COOKIE, resolveUserSession, userAuthConfiguration } from "../lib/user-session";

export const getServerSideProps: GetServerSideProps = async ({ req, res }) => {
  res.setHeader("Cache-Control", "no-store");
  if (await resolveUserSession(req.cookies[USER_COOKIE])) {
    return { redirect: { destination: "/account", permanent: false } };
  }
  if (verifySession(req.cookies[COOKIE])) {
    return { redirect: { destination: "/", permanent: false } };
  }
  return { props: { userLoginUnavailable: !userAuthConfiguration(), legacyLoginAvailable: !!configuration() } };
};

export default function LoginPage({
  userLoginUnavailable = false,
  legacyLoginAvailable = false,
}: {
  userLoginUnavailable?: boolean;
  legacyLoginAvailable?: boolean;
}) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function login(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const response = await fetch("/api/user-login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, password }),
      });
      if (!response.ok) {
        setError(response.status === 401 ? "Invalid credentials or inactive account." : "User login unavailable. Please retry.");
      } else {
        window.location.assign("/account");
      }
    } catch {
      setError("Unable to connect");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main style={{ minHeight: "100vh", display: "grid", placeItems: "center", background: "#070b14", color: "#f8fafc", fontFamily: "system-ui" }}>
      <form onSubmit={(event) => void login(event)} style={{ padding: 32, border: "1px solid #334155", borderRadius: 12, width: "min(380px, 90vw)" }}>
        <h1>TracePilot</h1>
        <p>Sign in with your organization account</p>
        {userLoginUnavailable && <p role="alert">User sign-in is not configured. Contact the administrator.</p>}
        <label htmlFor="email">Email</label>
        <input id="email" type="email" maxLength={320} required autoComplete="username" value={email} onChange={(event) => setEmail(event.target.value)} style={{ display: "block", width: "100%", boxSizing: "border-box", padding: 12, margin: "8px 0 16px", borderRadius: 6 }} />
        <label htmlFor="password">Password</label>
        <input id="password" type="password" maxLength={1024} required autoComplete="current-password" value={password} onChange={(event) => setPassword(event.target.value)} style={{ display: "block", width: "100%", boxSizing: "border-box", padding: 12, margin: "8px 0 16px", borderRadius: 6 }} />
        {error && <p role="alert" style={{ color: "#fca5a5" }}>{error}</p>}
        <button type="submit" disabled={busy || userLoginUnavailable} style={{ padding: "10px 18px" }}>{busy ? "Signing in..." : "Sign in"}</button>
        {legacyLoginAvailable && <p style={{ color: "#94a3b8", fontSize: 12 }}>The legacy shared-password login endpoint remains enabled for local compatibility.</p>}
      </form>
    </main>
  );
}
