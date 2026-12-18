import React, { useState } from "react";

export default function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true); setError(""); setMessage("");
    try {
      const response = await fetch("/api/request-password-reset", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email }),
      });
      const body = await response.json().catch(() => ({}));
      if (!response.ok) setError(body.error ?? "Unable to process the request.");
      else setMessage(body.message ?? "If an active account exists, a reset link will be sent.");
    } catch { setError("Unable to connect. Please try again."); }
    finally { setBusy(false); }
  }

  return (
    <main style={{ minHeight: "100vh", display: "grid", placeItems: "center", background: "#070b14", color: "#f8fafc", fontFamily: "system-ui" }}>
      <section style={{ width: "min(420px, 90vw)", padding: 32, border: "1px solid #334155", borderRadius: 12 }}>
        <h1>Reset your password</h1>
        <p style={{ color: "#94a3b8" }}>Enter your account email. If it is registered, we will send a reset link.</p>
        <form onSubmit={(event) => void submit(event)}>
          <label htmlFor="reset-email">Email</label>
          <input id="reset-email" type="email" maxLength={320} required autoComplete="email" value={email} onChange={(event) => setEmail(event.target.value)} style={{ display: "block", width: "100%", boxSizing: "border-box", padding: 12, margin: "8px 0 16px", borderRadius: 6 }} />
          {error && <p role="alert" style={{ color: "#fca5a5" }}>{error}</p>}
          {message && <p role="status" style={{ color: "#86efac" }}>{message}</p>}
          <button type="submit" disabled={busy}>{busy ? "Sending..." : "Send reset link"}</button>
        </form>
        <p><a href="/login" style={{ color: "#a5b4fc" }}>Back to sign in</a></p>
      </section>
    </main>
  );
}
