import React, { useEffect, useState } from "react";
import type { GetServerSideProps } from "next";

export const getServerSideProps: GetServerSideProps = async ({ res }) => {
  res.setHeader("Cache-Control", "no-store");
  return { props: { enabled: process.env.AGENTTRACE_PUBLIC_SIGNUP_ENABLED === "1" } };
};

export default function VerifyEmailPage({ enabled }: { enabled: boolean }) {
  const [token, setToken] = useState("");
  const [password, setPassword] = useState("");
  const [confirmation, setConfirmation] = useState("");
  const [busy, setBusy] = useState(false);
  const [verified, setVerified] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!enabled) return;
    const hash = window.location.hash.startsWith("#")
      ? window.location.hash.slice(1)
      : window.location.hash;
    const suppliedToken = new URLSearchParams(hash).get("token") ?? "";
    window.history.replaceState({}, document.title, window.location.pathname);
    if (/^[A-Za-z0-9_-]{32,128}$/.test(suppliedToken)) {
      setToken(suppliedToken);
    } else {
      setError("The verification link is missing or malformed.");
    }
  }, [enabled]);

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    if (password.length < 12) {
      setError("Choose a password with at least 12 characters.");
      return;
    }
    if (password !== confirmation) {
      setError("The passwords do not match.");
      return;
    }
    setBusy(true);
    try {
      const response = await fetch("/api/verify-email", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ token, password }),
      });
      if (response.ok) {
        setVerified(true);
        setPassword("");
        setConfirmation("");
        setToken("");
      } else if (response.status === 400) {
        setError("This verification link is invalid, expired, or has already been used. Request a new one.");
      } else if (response.status === 429) {
        setError("Too many attempts. Please try again later.");
      } else {
        setError("Email verification is currently unavailable. Please try again later.");
      }
    } catch {
      setError("Unable to connect. Please try again.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main style={{ minHeight: "100vh", display: "grid", placeItems: "center", background: "#070b14", color: "#f8fafc", fontFamily: "system-ui" }}>
      <section style={{ padding: 32, border: "1px solid #334155", borderRadius: 12, width: "min(420px, 90vw)" }}>
        <h1>TracePilot</h1>
        <h2>Verify your email</h2>
        {!enabled ? (
          <p role="status">Email verification is currently disabled.</p>
        ) : verified ? (
          <div role="status">
            <p>Your email is verified and your account is active.</p>
            <a href="/login" style={{ color: "#93c5fd" }}>Continue to sign in</a>
          </div>
        ) : (
          <>
            <p>Choose a password to finish activating your account.</p>
            <form onSubmit={(event) => void submit(event)}>
              <label htmlFor="new-password">Password (at least 12 characters)</label>
              <input id="new-password" type="password" minLength={12} maxLength={1024} required autoComplete="new-password" value={password} onChange={(event) => setPassword(event.target.value)} style={{ display: "block", width: "100%", boxSizing: "border-box", padding: 12, margin: "8px 0 16px", borderRadius: 6 }} />
              <label htmlFor="confirm-password">Confirm password</label>
              <input id="confirm-password" type="password" minLength={12} maxLength={1024} required autoComplete="new-password" value={confirmation} onChange={(event) => setConfirmation(event.target.value)} style={{ display: "block", width: "100%", boxSizing: "border-box", padding: 12, margin: "8px 0 16px", borderRadius: 6 }} />
              {error && <p role="alert" style={{ color: "#fca5a5" }}>{error}</p>}
              <button type="submit" disabled={busy || !token} style={{ padding: "10px 18px" }}>{busy ? "Verifying..." : "Verify email and activate account"}</button>
            </form>
          </>
        )}
        <p style={{ marginTop: 24 }}><a href="/login" style={{ color: "#93c5fd" }}>Back to sign in</a></p>
      </section>
    </main>
  );
}
