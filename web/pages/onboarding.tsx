import type { GetServerSideProps } from "next";
import React, { useState } from "react";
import { resolveUserSession, USER_COOKIE, userSessionCookie, type UserSession } from "../lib/user-session";

type Props = { session: UserSession };
type Organization = { id: string; name: string; slug: string; role: string };
type Project = { id: string; name: string; slug: string; environment: string };

export const getServerSideProps: GetServerSideProps<Props> = async ({ req, res }) => {
  res.setHeader("Cache-Control", "no-store");
  const session = await resolveUserSession(req.cookies[USER_COOKIE]);
  if (!session) {
    res.setHeader("Set-Cookie", userSessionCookie("", true));
    return { redirect: { destination: "/login", permanent: false } };
  }
  return { props: { session } };
};

export default function OnboardingPage({ session }: Props) {
  const [organizationName, setOrganizationName] = useState("");
  const [organizationSlug, setOrganizationSlug] = useState("");
  const [organization, setOrganization] = useState<Organization | null>(null);
  const [projectName, setProjectName] = useState("");
  const [projectSlug, setProjectSlug] = useState("");
  const [environment, setEnvironment] = useState("production");
  const [project, setProject] = useState<Project | null>(null);
  const [secret, setSecret] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const style: React.CSSProperties = { display: "block", width: "100%", boxSizing: "border-box", background: "#111827", border: "1px solid #334155", color: "#f8fafc", borderRadius: 8, padding: 11, marginTop: 6 };
  const buttonStyle: React.CSSProperties = { ...style, width: "auto", cursor: "pointer", fontWeight: 600, background: "#1d4ed8", borderColor: "#2563eb" };

  const request = async (path: string, body: Record<string, string | string[]>) => {
    const response = await fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body), cache: "no-store" });
    const payload = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(typeof payload.error === "string" ? payload.error : `Request failed (${response.status})`);
    return payload;
  };

  const createOrganization = async (event: React.FormEvent) => {
    event.preventDefault();
    if (busy) return;
    setBusy(true); setError(""); setNotice("");
    try {
      const result = await request("/api/tenant/organizations", { name: organizationName, slug: organizationSlug });
      setOrganization(result.organization as Organization);
      setNotice("Organization created. Now create its first project.");
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Unable to create organization"); }
    finally { setBusy(false); }
  };

  const createProject = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!organization || busy) return;
    setBusy(true); setError(""); setNotice("");
    try {
      const result = await request(`/api/tenant/organizations/${encodeURIComponent(organization.id)}/projects`, { name: projectName, slug: projectSlug, environment });
      setProject(result.project as Project);
      setNotice("Project created. Generate its ingestion key to connect the SDK.");
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Unable to create project"); }
    finally { setBusy(false); }
  };

  const createKey = async () => {
    if (!organization || !project || busy) return;
    setBusy(true); setError(""); setNotice("");
    try {
      const result = await request(`/api/tenant/organizations/${encodeURIComponent(organization.id)}/projects/${encodeURIComponent(project.id)}/keys`, { scopes: ["traces:write"] });
      if (typeof result.secret !== "string" || !result.secret) throw new Error("The API did not return a project secret");
      setSecret(result.secret);
      setNotice("Key generated. Copy it now; the secret will not be shown again.");
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Unable to create ingestion key"); }
    finally { setBusy(false); }
  };

  const copySecret = async () => {
    try { await navigator.clipboard.writeText(secret); setNotice("Secret copied to clipboard."); }
    catch { setError("Clipboard unavailable. Select and copy the secret manually."); }
  };

  return <main style={{ minHeight: "100vh", background: "#070b14", color: "#f8fafc", fontFamily: "system-ui", padding: 28 }}>
    <div style={{ maxWidth: 760, margin: "0 auto" }}>
      <header style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
        <div><h1>Set up your TracePilot workspace</h1><p>Signed in as {session.user.email}</p></div>
        <a href="/workspace" style={{ color: "#93c5fd" }}>Workspace</a>
      </header>
      <p style={{ color: "#94a3b8" }}>Create an organization, add a project, then generate a key for telemetry ingestion.</p>
      {error && <p role="alert" style={{ color: "#fca5a5" }}>{error}</p>}
      {notice && <p role="status" style={{ color: "#86efac" }}>{notice}</p>}
      <section style={{ border: "1px solid #273244", borderRadius: 12, padding: 20, marginTop: 22, opacity: organization ? 0.72 : 1 }}>
        <h2>1. Organization</h2>
        {organization ? <p><strong>{organization.name}</strong> · {organization.slug} · owner</p> :
          <form onSubmit={createOrganization}>
            <label>Organization name<input required minLength={2} maxLength={120} value={organizationName} onChange={e => setOrganizationName(e.target.value)} style={style} /></label>
            <label style={{ display: "block", marginTop: 14 }}>URL slug<input required pattern="[a-z0-9](?:[a-z0-9-]*[a-z0-9])?" minLength={1} maxLength={63} value={organizationSlug} onChange={e => setOrganizationSlug(e.target.value)} style={style} /><small style={{ color: "#94a3b8" }}>Lowercase letters, numbers and hyphens.</small></label>
            <button disabled={busy} style={buttonStyle}>{busy ? "Creating…" : "Create organization"}</button>
          </form>}
      </section>
      <section style={{ border: "1px solid #273244", borderRadius: 12, padding: 20, marginTop: 16, opacity: organization ? 1 : 0.55 }}>
        <h2>2. First project</h2>
        {project ? <p><strong>{project.name}</strong> · {project.slug} · {project.environment}</p> :
          <form onSubmit={createProject}>
            <label>Project name<input required minLength={2} maxLength={120} disabled={!organization} value={projectName} onChange={e => setProjectName(e.target.value)} style={style} /></label>
            <label style={{ display: "block", marginTop: 14 }}>Project slug<input required pattern="[a-z0-9](?:[a-z0-9-]*[a-z0-9])?" minLength={1} maxLength={63} disabled={!organization} value={projectSlug} onChange={e => setProjectSlug(e.target.value)} style={style} /></label>
            <label style={{ display: "block", marginTop: 14 }}>Environment<select disabled={!organization} value={environment} onChange={e => setEnvironment(e.target.value)} style={style}><option value="production">Production</option><option value="staging">Staging</option><option value="development">Development</option></select></label>
            <button disabled={!organization || busy} style={buttonStyle}>{busy ? "Creating…" : "Create project"}</button>
          </form>}
      </section>
      <section style={{ border: "1px solid #273244", borderRadius: 12, padding: 20, marginTop: 16, opacity: project ? 1 : 0.55 }}>
        <h2>3. Ingestion key</h2>
        {!secret ? <><p style={{ color: "#94a3b8" }}>A key with the <code>traces:write</code> scope lets your SDK send traces to this project.</p><button disabled={!project || busy} onClick={() => void createKey()} style={buttonStyle}>{busy ? "Generating…" : "Generate ingestion key"}</button></> :
          <div><p><strong>Copy this secret now. It cannot be retrieved later.</strong></p><code style={{ display: "block", overflowWrap: "anywhere", padding: 12, background: "#111827", borderRadius: 8 }}>{secret}</code><button onClick={() => void copySecret()} style={buttonStyle}>Copy secret</button><h3>Configure the SDK</h3><pre style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere", background: "#111827", padding: 14, borderRadius: 8 }}>export AGENTTRACE_PROJECT_KEY="YOUR_PROJECT_KEY"\n# Configure your AgentTrace SDK exporter to send to your deployment.</pre><p style={{ color: "#fbbf24" }}>Store the key in your deployment's secret manager or environment variables. Do not commit it to source control.</p><a href="/keys" style={{ color: "#93c5fd" }}>Manage project keys</a> · <a href="/workspace" style={{ color: "#93c5fd" }}>Open workspace</a></div>}
      </section>
    </div>
  </main>;
}
