import type { GetServerSideProps } from "next";
import React, { useEffect, useState } from "react";
import { resolveUserSession, USER_COOKIE, userSessionCookie, type UserSession } from "../lib/user-session";

type Project = { id: string; name: string; environment: string };
type ProjectKey = {
  id: string;
  key_prefix: string;
  scopes: string[];
  created_at: string;
  expires_at: string | null;
  revoked_at: string | null;
  last_used_at: string | null;
};
type Props = { session: UserSession };

export const getServerSideProps: GetServerSideProps<Props> = async ({ req, res }) => {
  res.setHeader("Cache-Control", "no-store");
  const session = await resolveUserSession(req.cookies[USER_COOKIE]);
  if (!session) {
    res.setHeader("Set-Cookie", userSessionCookie("", true));
    return { redirect: { destination: "/login", permanent: false } };
  }
  return { props: { session } };
};

export default function ProjectKeysPage({ session }: Props) {
  const [organizationId, setOrganizationId] = useState(session.organizations[0]?.id ?? "");
  const [projects, setProjects] = useState<Project[]>([]);
  const [projectId, setProjectId] = useState("");
  const [keys, setKeys] = useState<ProjectKey[]>([]);
  const [newSecret, setNewSecret] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const canManage = session.organizations.find(org => org.id === organizationId)?.role === "owner"
    || session.organizations.find(org => org.id === organizationId)?.role === "admin";

  const root = organizationId && projectId
    ? `/api/tenant/organizations/${encodeURIComponent(organizationId)}/projects/${encodeURIComponent(projectId)}`
    : "";

  const loadKeys = async (base: string) => {
    const response = await fetch(`${base}/keys`, { cache: "no-store" });
    if (!response.ok) throw new Error(`Key listing failed (${response.status})`);
    setKeys(await response.json() as ProjectKey[]);
  };

  useEffect(() => {
    let active = true;
    setProjects([]); setProjectId(""); setKeys([]); setNewSecret(""); setError("");
    if (!organizationId) return () => { active = false; };
    void fetch(`/api/tenant/organizations/${encodeURIComponent(organizationId)}/projects`, { cache: "no-store" })
      .then(async response => {
        if (!response.ok) throw new Error(`Project request failed (${response.status})`);
        return response.json() as Promise<Project[]>;
      })
      .then(items => { if (active) { setProjects(items); setProjectId(items[0]?.id ?? ""); } })
      .catch(reason => { if (active) setError(reason instanceof Error ? reason.message : "Unable to load projects"); });
    return () => { active = false; };
  }, [organizationId]);

  useEffect(() => {
    let active = true;
    setKeys([]); setNewSecret(""); setError("");
    if (!root || !canManage) return () => { active = false; };
    void loadKeys(root).catch(reason => {
      if (active) setError(reason instanceof Error ? reason.message : "Unable to load project keys");
    });
    return () => { active = false; };
  }, [root, canManage]);

  const createKey = async () => {
    if (!root || busy) return;
    setBusy(true); setError(""); setNotice(""); setNewSecret("");
    try {
      const response = await fetch(`${root}/keys`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ scopes: ["traces:write"] }),
      });
      const body = await response.json();
      if (!response.ok) throw new Error(body.error ?? "Unable to create project key");
      setNewSecret(body.secret);
      setNotice("Key created. Copy the secret now; it will not be shown again.");
      await loadKeys(root);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to create project key");
    } finally { setBusy(false); }
  };

  const revokeKey = async (keyId: string) => {
    if (!root || busy || !window.confirm("Revoke this project key? Ingestion using it will stop.")) return;
    setBusy(true); setError(""); setNotice("");
    try {
      const response = await fetch(`${root}/keys/${encodeURIComponent(keyId)}`, { method: "DELETE" });
      const body = await response.json();
      if (!response.ok) throw new Error(body.error ?? "Unable to revoke project key");
      setNotice("Project key revoked.");
      await loadKeys(root);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to revoke project key");
    } finally { setBusy(false); }
  };

  const copySecret = async () => {
    try { await navigator.clipboard.writeText(newSecret); setNotice("Secret copied."); }
    catch { setError("Clipboard unavailable. Select and copy the secret manually."); }
  };

  const style = { background: "#111827", border: "1px solid #334155", color: "#f8fafc", borderRadius: 8, padding: 10 };
  return <main style={{ minHeight: "100vh", background: "#070b14", color: "#f8fafc", fontFamily: "system-ui", padding: 28 }}>
    <div style={{ maxWidth: 1000, margin: "0 auto" }}>
      <header style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 12 }}>
        <div><h1>Project ingestion keys</h1><p>Signed in as {session.user.email}</p></div>
        <a href="/workspace" style={{ color: "#93c5fd" }}>Back to workspace</a>
      </header>
      <section style={{ display: "flex", gap: 12, margin: "24px 0", flexWrap: "wrap" }}>
        <label>Organization<br/><select aria-label="Organization" style={style} value={organizationId} onChange={event => setOrganizationId(event.target.value)}>
          {session.organizations.map(org => <option key={org.id} value={org.id}>{org.name} · {org.role}</option>)}
        </select></label>
        <label>Project<br/><select aria-label="Project" style={style} value={projectId} onChange={event => setProjectId(event.target.value)} disabled={!projects.length}>
          {projects.map(project => <option key={project.id} value={project.id}>{project.name} · {project.environment}</option>)}
        </select></label>
      </section>
      {!canManage && <p role="status">Only organization owners and admins can manage ingestion keys.</p>}
      {error && <p role="alert" style={{ color: "#fca5a5" }}>{error}</p>}
      {notice && <p role="status">{notice}</p>}
      {newSecret && <section aria-label="New project key" style={{ border: "1px solid #b45309", borderRadius: 10, padding: 16, marginBottom: 20 }}>
        <strong>Copy this secret now — it is shown only once.</strong>
        <p><code style={{ overflowWrap: "anywhere" }}>{newSecret}</code></p>
        <button onClick={() => void copySecret()}>Copy secret</button>
      </section>}
      {canManage && <section>
        <button onClick={() => void createKey()} disabled={!root || busy} style={{ ...style, cursor: "pointer" }}>Create ingestion key</button>
        <h2>Existing keys</h2>
        {!keys.length ? <p>No keys for this project.</p> : keys.map(key => {
          const expired = !!key.expires_at && new Date(key.expires_at).getTime() <= Date.now();
          const state = key.revoked_at ? "Revoked" : expired ? "Expired" : "Active";
          return <article key={key.id} style={{ border: "1px solid #273244", borderRadius: 10, padding: 16, marginBottom: 10 }}>
            <div style={{ display: "flex", justifyContent: "space-between", gap: 12, flexWrap: "wrap" }}>
              <strong>{key.key_prefix} · {state}</strong>
              {!key.revoked_at && !expired && <button disabled={busy} onClick={() => void revokeKey(key.id)}>Revoke</button>}
            </div>
            <p>Scopes: {key.scopes.join(", ")}</p>
            <small>Created: {new Date(key.created_at).toLocaleString()} · Last used: {key.last_used_at ? new Date(key.last_used_at).toLocaleString() : "Never"} · Expires: {key.expires_at ? new Date(key.expires_at).toLocaleString() : "Never"}</small>
          </article>;
        })}
      </section>}
    </div>
  </main>;
}
