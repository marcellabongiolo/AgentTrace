import type { NextApiRequest, NextApiResponse } from "next";
import { allowAttempt } from "../../lib/session";
import { authenticateUser, requestOriginMatches, userAuthConfiguration, userSessionCookie } from "../../lib/user-session";

export const config = { api: { bodyParser: { sizeLimit: "2kb" } } };

export default async function handler(req: NextApiRequest, res: NextApiResponse) {
  res.setHeader("Cache-Control", "no-store");
  if (req.method !== "POST") {
    res.setHeader("Allow", "POST");
    return res.status(405).json({ error: "Method not allowed" });
  }
  if (!userAuthConfiguration()) return res.status(503).json({ error: "User login unavailable" });
  if (!requestOriginMatches(req.headers)) return res.status(403).json({ error: "Invalid origin" });
  if (!allowAttempt(req.socket.remoteAddress ?? "unknown")) {
    res.setHeader("Retry-After", "60");
    return res.status(429).json({ error: "Try again later" });
  }
  if (req.headers["content-type"]?.split(";")[0].trim() !== "application/json") {
    return res.status(415).json({ error: "JSON required" });
  }
  const email = req.body?.email;
  const password = req.body?.password;
  if (typeof email !== "string" || typeof password !== "string") {
    return res.status(400).json({ error: "Email and password are required" });
  }
  try {
    const token = await authenticateUser(email, password);
    if (!token) return res.status(401).json({ error: "Invalid email or password, or account not active" });
    res.setHeader("Set-Cookie", userSessionCookie(token));
    return res.status(200).json({ ok: true });
  } catch {
    return res.status(502).json({ error: "Unable to reach authentication service" });
  }
}
