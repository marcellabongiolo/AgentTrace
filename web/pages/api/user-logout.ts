import type { NextApiRequest, NextApiResponse } from "next";
import { COOKIE, cookie, revokeSession } from "../../lib/session";
import { requestOriginMatches, revokeUserSession, USER_COOKIE, userSessionCookie } from "../../lib/user-session";

export default async function handler(req: NextApiRequest, res: NextApiResponse) {
  res.setHeader("Cache-Control", "no-store");
  if (req.method !== "POST") {
    res.setHeader("Allow", "POST");
    return res.status(405).json({ error: "Method not allowed" });
  }
  if (!requestOriginMatches(req.headers)) return res.status(403).json({ error: "Invalid origin" });
  await revokeUserSession(req.cookies?.[USER_COOKIE]);
  revokeSession(req.cookies?.[COOKIE]);
  res.setHeader("Set-Cookie", [cookie("", true), userSessionCookie("", true)]);
  return res.status(200).json({ ok: true });
}
