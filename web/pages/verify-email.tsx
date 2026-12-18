import React, { useEffect, useState } from "react";
import { useRouter } from "next/router";

export default function VerifyEmailPage() {
  const router = useRouter();
  const [message, setMessage] = useState("Verifying your email...");
  const [error, setError] = useState("");

  useEffect(() => {
    if (!router.isReady) return;
    const token = router.query.token;
    if (typeof token !== "string" || !/^[A-Za-z0-9_-]{43}$/.test(token)) {
      setError("This verification link is invalid or incomplete.");
      setMessage("");
      return;
    }
    let cancelled = false;
    void fetch("/api/verify-email", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ token }),
    }).then(async (response) => {
      const body = await response.json().catch(() => ({}));
      if (cancelled) return;
      if (!response.ok) {
        setError(body.error ?? "This verification link is invalid or expired.");
        setMessage("");
      } else {
        setMessage("Email verified. Your account is ready.");
      }
    }).catch(() => {
      if (!cancelled) {
        setError("Unable to verify right now. Please try again.");
        setMessage("");
      }
    });
    return () => { cancelled = true; };
  }, [router.isReady, router.query.token]);

  return (
    <main style={{ minHeight: "100vh", display: "grid", placeItems: "center", background: "#070b14", color: "#f8fafc", fontFamily: "system-ui" }}>
      <section style={{ width: "min(420px, 90vw)", padding: 32, border: "1px solid #334155", borderRadius: 12 }}>
        <h1>Email verification</h1>
        {message && <p role="status">{message}</p>}
        {error && <p role="alert" style={{ color: "#fca5a5" }}>{error}</p>}
        {!error && message.startsWith("Email verified") && <a href="/login" style={{ color: "#a5b4fc" }}>Continue to sign in</a>}
      </section>
    </main>
  );
}
