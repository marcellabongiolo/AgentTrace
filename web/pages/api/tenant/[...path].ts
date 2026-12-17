import type { NextApiRequest, NextApiResponse } from "next";
import { resolveUserSession, USER_COOKIE, userAuthConfiguration } from "../../../lib/user-session";

const DEFAULT_UPSTREAM = "http://api:8000";

export function resolveTenantApiPath(parts: string[] | string | undefined): string | null {
  if (!Array.isArray(parts) || parts.length < 3 || parts[0] !== "organizations") return null;
  const [_, organizationId, ...tail] = parts;
  const id = /^[A-Za-z0-9_-]{1,128}$/;
  if (!id.test(organizationId)) return null;
  if (tail.length === 1 && tail[0] === "projects") {
    return `/api/v1/organizations/${organizationId}/projects`;
  }
  if (tail.length === 3 && tail[0] === "projects" && id.test(tail[1]) && tail[2] === "traces") {
    return `/api/v1/organizations/${organizationId}/projects/${tail[1]}/traces`;
  }
  if (tail.length === 4 && tail[0] === "projects" && id.test(tail[1]) && tail[2] === "traces" && id.test(tail[3])) {
    return `/api/v1/organizations/${organizationId}/projects/${tail[1]}/traces/${tail[3]}`;
  }
  if (tail.length === 3 && tail[0] === "projects" && id.test(tail[1]) && tail[2] === "stats") {
    return `/api/v1/organizations/${organizationId}/projects/${tail[1]}/stats`;
  }
  return null;
}

export default async function handler(req: NextApiRequest, res: NextApiResponse) {
  res.setHeader("Cache-Control", "no-store");
  if (req.method !== "GET") {
    res.setHeader("Allow", "GET");
    return res.status(405).json({ error: "Method not allowed" });
  }
  const path = resolveTenantApiPath(req.query.path);
  if (!path) return res.status(404).json({ error: "Not found" });
  const token = req.cookies?.[USER_COOKIE];
  const session = await resolveUserSession(token);
  if (!session || !token) return res.status(401).json({ error: "Sign in required" });
  const config = userAuthConfiguration();
  if (!config) return res.status(503).json({ error: "Tenant API unavailable" });
  const query = new URLSearchParams();
  if (typeof req.query.limit === "string" && /^[1-9]\d{0,2}$/.test(req.query.limit)) query.set("limit", req.query.limit);
  if (typeof req.query.status === "string" && ["ok", "error", "running", "success"].includes(req.query.status)) query.set("status", req.query.status);
  const url = new URL(path, config.apiBase);
  url.search = query.toString();
  try {
    const upstream = await fetch(url, {
      headers: { "X-AgentTrace-Session": token },
      cache: "no-store",
      redirect: "error",
      signal: AbortSignal.timeout(5000),
    });
    const body = await upstream.json().catch(() => ({ error: "Invalid upstream response" }));
    if (!upstream.ok) {
      const status = [401, 403, 404, 422].includes(upstream.status) ? upstream.status : 502;
      return res.status(status).json({ error: body?.detail ?? "Tenant API request failed" });
    }
    return res.status(200).json(body);
  } catch {
    return res.status(502).json({ error: "Unable to reach tenant API" });
  }
}
