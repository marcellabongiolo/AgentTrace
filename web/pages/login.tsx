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
  return { props: {
    userLoginUnavailable: !userAuthConfiguration(),
    legacyLoginAvailable: !!configuration(),
    publicSignupEnabled: process.env.AGENTTRACE_PUBLIC_SIGNUP_ENABLED === "1",
  } };
};

export default function LoginPage({
  userLoginUnavailable = false,
  legacyLoginAvailable = false,
  publicSignupEnabled = false,
}: {
  userLoginUnavailable?: boolean;
  legacyLoginAvailable?: boolean;
  publicSignupEnabled?: boolean;
}) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [legacyPassword, setLegacyPassword] = useState("");
  const [error, setError] = useState("");
  const [legacyError, setLegacyError] = useState("");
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

  async function legacyLogin(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setLegacyError("");
    try {
      const response = await fetch("/api/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ password: legacyPassword }),
      });
      if (!response.ok) {
        setLegacyError(response.status === 401 ? "Invalid dashboard password." : "Legacy login unavailable.");
      } else {
        window.location.assign("/");
      }
    } catch {
      setLegacyError("Unable to connect");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main style={{ minHeight: "100vh", display: "grid", placeItems: "center", background: "#070b14", color: "#f8fafc", fontFamily: "system-ui" }}>
      <section style={{ padding: 32, border: "1px solid #334155", borderRadius: 12, width: "min(380px, 90vw)" }}>
        <h1>TracePilot</h1>
        <p>Sign in with your organization account</p>
        <form onSubmit={(event) => void login(event)}>
        {userLoginUnavailable && <p role="alert">User sign-in is not configured. Contact the administrator.</p>}
        <label htmlFor="email">Email</label>
        <input id="email" type="email" maxLength={320} required autoComplete="username" value={email} onChange={(event) => setEmail(event.target.value)} style={{ display: "block", width: "100%", boxSizing: "border-box", padding: 12, margin: "8px 0 16px", borderRadius: 6 }} />
        <label htmlFor="password">Password</label>
        <input id="password" type="password" maxLength={1024} required autoComplete="current-password" value={password} onChange={(event) => setPassword(event.target.value)} style={{ display: "block", width: "100%", boxSizing: "border-box", padding: 12, margin: "8px 0 16px", borderRadius: 6 }} />
        {error && <p role="alert" style={{ color: "#fca5a5" }}>{error}</p>}
        <button type="submit" disabled={busy || userLoginUnavailable} style={{ padding: "10px 18px" }}>{busy ? "Signing in..." : "Sign in"}</button>
        </form>
        {publicSignupEnabled && (
          <p style={{ marginTop: 16 }}>
            New to TracePilot? <a href="/signup" style={{ color: "#93c5fd" }}>Create an account</a>
          </p>
        )}
        {legacyLoginAvailable && (
          <section style={{ borderTop: "1px solid #334155", marginTop: 24, paddingTop: 16 }}>
            <h2 style={{ fontSize: 16 }}>Local administrator login</h2>
            <p style={{ color: "#94a3b8", fontSize: 12 }}>Compatibility login for the original single-operator dashboard.</p>
            <form onSubmit={(event) => void legacyLogin(event)}>
              <label htmlFor="legacy-password">Dashboard password</label>
              <input id="legacy-password" type="password" maxLength={256} required autoComplete="current-password" value={legacyPassword} onChange={(event) => setLegacyPassword(event.target.value)} style={{ display: "block", width: "100%", boxSizing: "border-box", padding: 12, margin: "8px 0 12px", borderRadius: 6 }} />
              {legacyError && <p role="alert" style={{ color: "#fca5a5" }}>{legacyError}</p>}
              <button type="submit" disabled={busy} style={{ padding: "10px 18px" }}>Sign in with local password</button>
            </form>
          </section>
        )}
      </section>
    </main>
  );
}
