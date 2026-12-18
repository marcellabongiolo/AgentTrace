import React, { useState } from "react";
import type { GetServerSideProps } from "next";

export const getServerSideProps: GetServerSideProps = async ({ res }) => {
  res.setHeader("Cache-Control", "no-store");
  return { props: { enabled: process.env.AGENTTRACE_PUBLIC_SIGNUP_ENABLED === "1" } };
};

export default function SignupPage({ enabled }: { enabled: boolean }) {
  const [email, setEmail] = useState("");
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState(false);
  const [error, setError] = useState("");

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const response = await fetch("/api/signup", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email }),
      });
      if (response.status === 202) {
        setSent(true);
      } else if (response.status === 429) {
        setError("Too many requests. Please try again later.");
      } else {
        setError("Signup is currently unavailable. Please try again later.");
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
        <h2>Create your account</h2>
        {!enabled ? (
          <p role="status">Public signup is currently disabled.</p>
        ) : sent ? (
          <div role="status">
            <p>If this address can be registered, a verification link will be sent.</p>
            <p>Open the link from your email to choose a password and activate your account.</p>
          </div>
        ) : (
          <>
            <p>Enter your email address. We will send a one-time verification link.</p>
            <form onSubmit={(event) => void submit(event)}>
              <label htmlFor="signup-email">Email address</label>
              <input id="signup-email" type="email" maxLength={320} required autoComplete="email" value={email} onChange={(event) => setEmail(event.target.value)} style={{ display: "block", width: "100%", boxSizing: "border-box", padding: 12, margin: "8px 0 16px", borderRadius: 6 }} />
              {error && <p role="alert" style={{ color: "#fca5a5" }}>{error}</p>}
              <button type="submit" disabled={busy} style={{ padding: "10px 18px" }}>{busy ? "Sending..." : "Send verification email"}</button>
            </form>
          </>
        )}
        <p style={{ marginTop: 24 }}><a href="/login" style={{ color: "#93c5fd" }}>Back to sign in</a></p>
      </section>
    </main>
  );
}
