import React, { useState } from "react";
import { useRouter } from "next/router";

export default function ResetPasswordPage() {
  const router = useRouter();
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const token = router.query.token;
    if (typeof token !== "string" || !/^[A-Za-z0-9_-]{43}$/.test(token)) {
      setError("This reset link is invalid or incomplete."); return;
    }
    setBusy(true); setError(""); setMessage("");
    try {
      const response = await fetch("/api/reset-password", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ token, password }),
      });
      const body = await response.json().catch(() => ({}));
      if (!response.ok) setError(body.detail ?? body.error ?? "This reset link is invalid or expired.");
      else setMessage(body.message ?? "Password updated. Please sign in.");
    } catch { setError("Unable to connect. Please try again."); }
    finally { setBusy(false); }
  }

  return (
    <main style={{ minHeight: "100vh", display: "grid", placeItems: "center", background: "#070b14", color: "#f8fafc", fontFamily: "system-ui" }}>
      <section style={{ width: "min(420px, 90vw)", padding: 32, border: "1px solid #334155", borderRadius: 12 }}>
        <h1>Choose a new password</h1>
        <form onSubmit={(event) => void submit(event)}>
          <label htmlFor="new-password">New password (at least 12 characters)</label>
          <input id="new-password" type="password" minLength={12} maxLength={1024} required autoComplete="new-password" value={password} onChange={(event) => setPassword(event.target.value)} style={{ display: "block", width: "100%", boxSizing: "border-box", padding: 12, margin: "8px 0 16px", borderRadius: 6 }} />
          {error && <p role="alert" style={{ color: "#fca5a5" }}>{error}</p>}
          {message && <p role="status" style={{ color: "#86efac" }}>{message}</p>}
          <button type="submit" disabled={busy || !!message}>{busy ? "Updating..." : "Update password"}</button>
        </form>
        {message && <p><a href="/login" style={{ color: "#a5b4fc" }}>Continue to sign in</a></p>}
      </section>
    </main>
  );
}
