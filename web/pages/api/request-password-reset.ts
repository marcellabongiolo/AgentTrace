import type { NextApiRequest, NextApiResponse } from "next";
import { requestOriginMatches, userAuthConfiguration } from "../../lib/user-session";

export const config = { api: { bodyParser: { sizeLimit: "2kb" } } };

export default async function handler(req: NextApiRequest, res: NextApiResponse) {
  res.setHeader("Cache-Control", "no-store");
  if (req.method !== "POST") {
    res.setHeader("Allow", "POST");
    return res.status(405).json({ error: "Method not allowed" });
  }
  const auth = userAuthConfiguration();
  if (!auth) return res.status(503).json({ error: "Password recovery is not configured" });
  if (!requestOriginMatches(req.headers)) return res.status(403).json({ error: "Invalid origin" });
  if (req.headers["content-type"]?.split(";")[0].trim() !== "application/json") {
    return res.status(415).json({ error: "JSON required" });
  }
  try {
    const upstream = await fetch(new URL("/api/v1/auth/request-password-reset", auth.apiBase), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(req.body),
      cache: "no-store",
      redirect: "error",
      signal: AbortSignal.timeout(10000),
    });
    const payload = await upstream.json().catch(() => ({ error: "Password recovery failed" }));
    return res.status(upstream.status).json(payload);
  } catch {
    return res.status(502).json({ error: "Unable to reach authentication service" });
  }
}
