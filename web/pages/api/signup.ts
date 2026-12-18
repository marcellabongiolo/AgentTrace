import type { NextApiRequest, NextApiResponse } from "next";
import { allowAttempt } from "../../lib/session";
import {
  requestEmailVerification,
  requestOriginMatches,
  userAuthConfiguration,
} from "../../lib/user-session";

export const config = { api: { bodyParser: { sizeLimit: "2kb" } } };

export default async function handler(req: NextApiRequest, res: NextApiResponse) {
  res.setHeader("Cache-Control", "no-store");
  if (req.method !== "POST") {
    res.setHeader("Allow", "POST");
    return res.status(405).json({ error: "Method not allowed" });
  }
  if (process.env.AGENTTRACE_PUBLIC_SIGNUP_ENABLED !== "1") {
    return res.status(404).json({ error: "Signup is not enabled" });
  }
  if (!userAuthConfiguration()) return res.status(503).json({ error: "Signup unavailable" });
  if (!requestOriginMatches(req.headers)) return res.status(403).json({ error: "Invalid origin" });
  if (!allowAttempt(req.socket.remoteAddress ?? "unknown")) {
    res.setHeader("Retry-After", "60");
    return res.status(429).json({ error: "Try again later" });
  }
  if (req.headers["content-type"]?.split(";")[0].trim() !== "application/json") {
    return res.status(415).json({ error: "JSON required" });
  }
  const email = req.body?.email;
  if (typeof email !== "string" || email.trim().length < 3 || email.length > 320) {
    return res.status(400).json({ error: "A valid email address is required" });
  }
  const result = await requestEmailVerification(email);
  if (result.retryAfter) res.setHeader("Retry-After", result.retryAfter);
  if (result.status === 202) {
    return res.status(202).json({
      message: "If this address can be registered, a verification link will be sent.",
    });
  }
  if (result.status === 404) return res.status(404).json({ error: "Signup is not enabled" });
  if (result.status === 429) return res.status(429).json({ error: "Try again later" });
  if (result.status === 400 || result.status === 422) return res.status(400).json({ error: "A valid email address is required" });
  return res.status(502).json({ error: "Signup service unavailable" });
}
