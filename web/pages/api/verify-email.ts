import type { NextApiRequest, NextApiResponse } from "next";
import { allowAttempt } from "../../lib/session";
import {
  requestOriginMatches,
  userAuthConfiguration,
  verifyEmailAddress,
} from "../../lib/user-session";

export const config = { api: { bodyParser: { sizeLimit: "2kb" } } };

export default async function handler(req: NextApiRequest, res: NextApiResponse) {
  res.setHeader("Cache-Control", "no-store");
  if (req.method !== "POST") {
    res.setHeader("Allow", "POST");
    return res.status(405).json({ error: "Method not allowed" });
  }
  if (process.env.AGENTTRACE_PUBLIC_SIGNUP_ENABLED !== "1") {
    return res.status(404).json({ error: "Email verification is not enabled" });
  }
  if (!userAuthConfiguration()) return res.status(503).json({ error: "Email verification unavailable" });
  if (!requestOriginMatches(req.headers)) return res.status(403).json({ error: "Invalid origin" });
  if (!allowAttempt(req.socket.remoteAddress ?? "unknown")) {
    res.setHeader("Retry-After", "60");
    return res.status(429).json({ error: "Try again later" });
  }
  if (req.headers["content-type"]?.split(";")[0].trim() !== "application/json") {
    return res.status(415).json({ error: "JSON required" });
  }
  const token = req.body?.token;
  const password = req.body?.password;
  if (typeof token !== "string" || typeof password !== "string") {
    return res.status(400).json({ error: "Verification token and password are required" });
  }
  const result = await verifyEmailAddress(token, password);
  if (result.retryAfter) res.setHeader("Retry-After", result.retryAfter);
  if (result.status === 200) return res.status(200).json({ ok: true });
  if (result.status === 429) return res.status(429).json({ error: "Try again later" });
  if (result.status === 422) return res.status(422).json({ error: "Password must contain at least 12 characters" });
  if (result.status === 400) {
    return res.status(400).json({ error: "Verification link is invalid, expired, or already used" });
  }
  return res.status(502).json({ error: "Email verification service unavailable" });
}
