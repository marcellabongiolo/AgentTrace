import React, { useState } from "react";
import type { FormEvent } from "react";

export default function RegisterPage() {
  const [organizationName, setOrganizationName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const response = await fetch("/api/register", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, password, organization_name: organizationName }),
      });
      if (!response.ok) {
        const body = await response.json().catch(() => ({}));
        setError(body.error ?? "Registration is temporarily unavailable.");
      } else {
        setMessage("If this address can be registered, a verification email will arrive shortly. Check your inbox.");
      }
    } catch {
      setError("Unable to connect. Please try again.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main style={{ minHeight: "100vh", display: "grid", placeItems: "center", background: "#070b14", color: "#f8fafc", fontFamily: "system-ui" }}>
      <section style={{ width: "min(420px, 90vw)", padding: 32, border: "1px solid #334155", borderRadius: 12 }}>
        <h1>Create your AgentTrace account</h1>
        <p style={{ color: "#94a3b8" }}>Verify your email address before signing in.</p>
        <form onSubmit={(event) => void submit(event)}>
          <label htmlFor="organization-name">Organization name</label>
          <input id="organization-name" type="text" minLength={2} maxLength={120} required autoComplete="organization" value={organizationName} onChange={(event) => setOrganizationName(event.target.value)} style={{ display: "block", width: "100%", boxSizing: "border-box", padding: 12, margin: "8px 0 16px", borderRadius: 6 }} />
          <label htmlFor="register-email">Email</label>
          <input id="register-email" type="email" maxLength={320} required autoComplete="email" value={email} onChange={(event) => setEmail(event.target.value)} style={{ display: "block", width: "100%", boxSizing: "border-box", padding: 12, margin: "8px 0 16px", borderRadius: 6 }} />
          <label htmlFor="register-password">Password (at least 12 characters)</label>
          <input id="register-password" type="password" minLength={12} maxLength={1024} required autoComplete="new-password" value={password} onChange={(event) => setPassword(event.target.value)} style={{ display: "block", width: "100%", boxSizing: "border-box", padding: 12, margin: "8px 0 16px", borderRadius: 6 }} />
          {error && <p role="alert" style={{ color: "#fca5a5" }}>{error}</p>}
          {message && <p role="status" style={{ color: "#86efac" }}>{message}</p>}
          <button type="submit" disabled={busy} style={{ padding: "10px 18px" }}>{busy ? "Creating account..." : "Create account"}</button>
        </form>
        <p><a href="/login" style={{ color: "#a5b4fc" }}>Back to sign in</a></p>
      </section>
    </main>
  );
}
