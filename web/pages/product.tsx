import Head from "next/head";
import React from "react";

const features = [
  {
    number: "01",
    title: "Trace an entire run",
    description:
      "Follow an execution from the agent entry point through nested spans, tool calls, and application events.",
  },
  {
    number: "02",
    title: "Understand failures",
    description:
      "Inspect errors, timing, and structured context to see where an execution went off track.",
  },
  {
    number: "03",
    title: "See the signals together",
    description:
      "Bring spans, metrics, and status into one view instead of stitching together scattered logs.",
  },
];

const steps = [
  ["Instrument", "Add the Python SDK to the agent workflow you want to understand."],
  ["Send telemetry", "Record application-provided traces, spans, events, metrics, and errors."],
  ["Investigate", "Open a run in the dashboard and follow its execution details."],
];

export default function ProductPage() {
  return (
    <>
      <Head>
        <title>AgentTrace — AI agent observability</title>
        <meta
          name="description"
          content="Understand Python AI-agent executions with structured traces, spans, events, metrics, and failure diagnostics."
        />
        <meta name="viewport" content="width=device-width, initial-scale=1" />
      </Head>
      <main style={styles.page}>
        <div style={styles.container}>
          <header style={styles.header}>
            <a href="/product" aria-label="AgentTrace home" style={styles.brand}>
              <span style={styles.brandMark}>A</span>
              <span>AgentTrace</span>
            </a>
            <nav aria-label="Main navigation" style={styles.nav}>
              <a href="#features" style={styles.navLink}>Features</a>
              <a href="#how-it-works" style={styles.navLink}>How it works</a>
              <a href="https://github.com/marcellabongiolo/AgentTrace" style={styles.navLink}>
                GitHub
              </a>
              <a href="/login" style={styles.loginLink}>Dashboard login</a>
            </nav>
          </header>

          <section style={styles.hero} aria-labelledby="hero-title">
            <div style={styles.heroCopy}>
              <div style={styles.status}>
                <span style={styles.statusDot} />
                Local MVP · hosted service in preparation
              </div>
              <p style={styles.eyebrow}>OBSERVABILITY FOR PYTHON AI AGENTS</p>
              <h1 id="hero-title" style={styles.title}>
                Understand every
                <span style={styles.titleAccent}> agent run.</span>
              </h1>
              <p style={styles.subtitle}>
                See what your agent did, which tools it called, where time went,
                and why an execution failed — all in one trace.
              </p>
              <div style={styles.actions}>
                <a
                  href="https://github.com/marcellabongiolo/AgentTrace"
                  style={styles.primaryButton}
                >
                  Explore the project <span aria-hidden="true">↗</span>
                </a>
                <a href="#how-it-works" style={styles.secondaryButton}>
                  See how it works
                </a>
                <a
                  href="https://github.com/marcellabongiolo/AgentTrace/blob/main/docs/portfolio-demo-guide.md"
                  style={styles.secondaryButton}
                >
                  Run the local demo
                </a>
              </div>
              <p style={styles.note}>
                Built for explicit application telemetry. No hidden model reasoning is collected.
              </p>
            </div>

            <div style={styles.preview} aria-label="Illustrative trace preview">
              <div style={styles.previewTop}>
                <div style={styles.windowDots}><i /><i /><i /></div>
                <span style={styles.previewLabel}>TRACE OVERVIEW</span>
                <span style={styles.previewBadge}>demo</span>
              </div>
              <div style={styles.traceName}>research-agent <span style={styles.traceTime}>2.48s</span></div>
              <div style={styles.traceMeta}>trace_8f21c4 · 3 spans · 1 tool call</div>
              <div style={styles.timeline}>
                <div style={styles.timelineRow}>
                  <span style={styles.timelineLine} />
                  <div style={styles.spanBlock}>
                    <div style={styles.spanHeader}><strong>agent.run</strong><span>2.48s</span></div>
                    <div style={styles.spanBar}><span style={{ width: "100%" }} /></div>
                  </div>
                </div>
                <div style={styles.timelineChild}>
                  <span style={styles.timelineLine} />
                  <div style={styles.spanBlock}>
                    <div style={styles.spanHeader}><strong>search_documents</strong><span>1.62s</span></div>
                    <div style={styles.spanBar}><span style={{ width: "66%" }} /></div>
                  </div>
                </div>
                <div style={styles.timelineChild}>
                  <span style={styles.timelineLine} />
                  <div style={styles.spanBlock}>
                    <div style={styles.spanHeader}><strong>rank_results</strong><span>0.54s</span></div>
                    <div style={styles.spanBar}><span style={{ width: "30%" }} /></div>
                  </div>
                </div>
              </div>
              <div style={styles.event}>
                <span style={styles.eventDot} />
                <div><strong>tool_call</strong><small>Fetched 4 documents</small></div>
                <span style={styles.eventTime}>1.62s</span>
              </div>
              <div style={styles.previewFooter}>
                <span>STATUS</span><strong>SUCCESS</strong>
                <span>EVENTS</span><strong>4</strong>
                <span>METRICS</span><strong>2</strong>
              </div>
              <p style={styles.previewCaption}>
                Illustrative interface preview · sample data, not a live customer trace
              </p>
            </div>
          </section>

          <section id="features" style={styles.features} aria-labelledby="features-title">
            <p style={styles.eyebrow}>FROM BLACK BOX TO CLEAR TRACE</p>
            <h2 id="features-title" style={styles.sectionTitle}>
              Debug the execution, not the guesswork.
            </h2>
            <div style={styles.featureGrid}>
              {features.map((feature) => (
                <article key={feature.number} style={styles.featureCard}>
                  <span style={styles.featureNumber}>{feature.number}</span>
                  <h3 style={styles.cardTitle}>{feature.title}</h3>
                  <p style={styles.cardText}>{feature.description}</p>
                </article>
              ))}
            </div>
          </section>

          <section id="how-it-works" style={styles.how} aria-labelledby="how-title">
            <div>
              <p style={styles.eyebrow}>A SIMPLE WORKFLOW</p>
              <h2 id="how-title" style={styles.sectionTitle}>From Python code to useful insight.</h2>
            </div>
            <div style={styles.steps}>
              {steps.map(([title, description], index) => (
                <article key={title} style={styles.step}>
                  <span style={styles.stepNumber}>0{index + 1}</span>
                  <div><h3 style={styles.cardTitle}>{title}</h3><p style={styles.cardText}>{description}</p></div>
                </article>
              ))}
            </div>
          </section>

          <section style={styles.bottomCta}>
            <p style={styles.eyebrow}>BUILT IN THE OPEN</p>
            <h2 style={styles.ctaTitle}>Explore the MVP. Help shape what comes next.</h2>
            <p style={styles.ctaText}>
              AgentTrace is currently available as a local, self-hosted MVP.
              A hosted pilot is being planned; public signup and paid plans are not available yet.
            </p>
            <a href="https://github.com/marcellabongiolo/AgentTrace" style={styles.primaryButton}>
              View source on GitHub <span aria-hidden="true">↗</span>
            </a>
          </section>

          <footer style={styles.footer}>
            <span>© {new Date().getFullYear()} AgentTrace</span>
            <span>Structured observability for AI-agent applications</span>
          </footer>
        </div>
      </main>
    </>
  );
}

const styles: Record<string, React.CSSProperties> = {
  page: { minHeight: "100vh", background: "#080d17", color: "#eef4ff", fontFamily: "Inter, ui-sans-serif, system-ui, sans-serif" },
  container: { width: "min(1120px, calc(100% - 40px))", margin: "0 auto" },
  header: { minHeight: 76, display: "flex", alignItems: "center", justifyContent: "space-between", gap: 20, borderBottom: "1px solid #202b3b" },
  brand: { display: "inline-flex", alignItems: "center", gap: 10, color: "#f5f8ff", textDecoration: "none", fontWeight: 750, fontSize: 19, letterSpacing: "-.04em" },
  brandMark: { display: "grid", placeItems: "center", width: 31, height: 31, borderRadius: 9, background: "#a8c7ff", color: "#08101e", fontWeight: 900 },
  nav: { display: "flex", alignItems: "center", gap: 22, flexWrap: "wrap" },
  navLink: { color: "#a9b7ca", fontSize: 13, textDecoration: "none" },
  loginLink: { color: "#dce8ff", fontSize: 13, textDecoration: "none", border: "1px solid #394a62", borderRadius: 8, padding: "9px 12px" },
  hero: { display: "grid", gridTemplateColumns: "minmax(0, 1.05fr) minmax(320px, .95fr)", alignItems: "center", gap: 54, padding: "88px 0 96px" },
  heroCopy: { maxWidth: 590 },
  status: { display: "inline-flex", alignItems: "center", gap: 8, border: "1px solid #35445a", background: "#111c2d", borderRadius: 999, padding: "7px 12px", color: "#c5d4e9", fontSize: 11, letterSpacing: ".02em" },
  statusDot: { width: 7, height: 7, borderRadius: "50%", background: "#e8bd71" },
  eyebrow: { color: "#8eacd7", fontSize: 10, letterSpacing: ".17em", fontWeight: 800, margin: "24px 0 13px" },
  title: { color: "#f5f8ff", fontSize: "clamp(42px, 6vw, 68px)", letterSpacing: "-.065em", lineHeight: 1.02, margin: 0, maxWidth: 620 },
  titleAccent: { color: "#9fc1ff" },
  subtitle: { color: "#aab8ca", fontSize: 17, lineHeight: 1.75, maxWidth: 540, margin: "22px 0 26px" },
  actions: { display: "flex", gap: 12, flexWrap: "wrap" },
  primaryButton: { display: "inline-flex", alignItems: "center", gap: 12, padding: "13px 17px", borderRadius: 9, color: "#08101e", background: "#b4ceff", textDecoration: "none", fontSize: 13, fontWeight: 800 },
  secondaryButton: { display: "inline-flex", alignItems: "center", padding: "13px 17px", borderRadius: 9, color: "#dce7f7", border: "1px solid #3a4b62", textDecoration: "none", fontSize: 13, fontWeight: 650 },
  note: { color: "#71839b", fontSize: 11, lineHeight: 1.6, marginTop: 18 },
  preview: { border: "1px solid #2c3a4e", borderRadius: 16, background: "linear-gradient(145deg, #121d2d, #0d1421)", padding: 22, boxShadow: "0 28px 90px rgba(0,0,0,.3)" },
  previewTop: { display: "flex", alignItems: "center", gap: 12, paddingBottom: 18, borderBottom: "1px solid #29364a" },
  windowDots: { display: "flex", gap: 5 },
  previewLabel: { color: "#8395ae", fontSize: 9, letterSpacing: ".16em", fontWeight: 800 },
  previewBadge: { marginLeft: "auto", color: "#a9c8ff", background: "#1d304d", borderRadius: 5, padding: "4px 7px", fontSize: 9 },
  traceName: { display: "flex", justifyContent: "space-between", marginTop: 22, color: "#edf4ff", fontSize: 15, fontWeight: 750 },
  traceTime: { color: "#a7bbd7", fontWeight: 500, fontSize: 12 },
  traceMeta: { color: "#7589a4", fontSize: 10, marginTop: 5 },
  timeline: { margin: "24px 0 18px" },
  timelineRow: { display: "flex", gap: 12, minHeight: 60 },
  timelineChild: { display: "flex", gap: 12, marginLeft: 20, minHeight: 60 },
  timelineLine: { width: 2, borderRadius: 3, background: "#42628e", margin: "3px 0 9px 5px" },
  spanBlock: { flex: 1, minWidth: 0 },
  spanHeader: { display: "flex", justifyContent: "space-between", gap: 12, color: "#c9d7eb", fontSize: 11 },
  spanBar: { height: 5, background: "#26364d", borderRadius: 5, marginTop: 10, overflow: "hidden" },
  event: { display: "flex", alignItems: "center", gap: 10, borderTop: "1px solid #29364a", borderBottom: "1px solid #29364a", padding: "13px 0", color: "#b9cae0", fontSize: 10 },
  eventDot: { width: 7, height: 7, borderRadius: "50%", background: "#79c6ad" },
  eventTime: { marginLeft: "auto", color: "#8194ad" },
  previewFooter: { display: "grid", gridTemplateColumns: "auto 1fr auto 1fr auto 1fr", gap: 8, paddingTop: 15, color: "#8294ad", fontSize: 9, letterSpacing: ".08em" },
  previewCaption: { color: "#667b96", textAlign: "center", fontSize: 9, margin: "18px 0 0" },
  features: { borderTop: "1px solid #202b3b", padding: "70px 0 82px" },
  sectionTitle: { color: "#edf4ff", fontSize: "clamp(27px, 3.5vw, 39px)", letterSpacing: "-.045em", lineHeight: 1.15, margin: "0 0 30px", maxWidth: 640 },
  featureGrid: { display: "grid", gridTemplateColumns: "repeat(3, minmax(0, 1fr))", gap: 15 },
  featureCard: { border: "1px solid #27364a", background: "#101a29", borderRadius: 12, padding: 22 },
  featureNumber: { color: "#8caee0", fontSize: 11, letterSpacing: ".12em", fontWeight: 800 },
  cardTitle: { color: "#e7effc", fontSize: 16, margin: "13px 0 8px", letterSpacing: "-.02em" },
  cardText: { color: "#9aabc1", fontSize: 12, lineHeight: 1.8, margin: 0 },
  how: { display: "grid", gridTemplateColumns: "minmax(0, .85fr) minmax(0, 1.15fr)", gap: 55, padding: "70px 0", borderTop: "1px solid #202b3b" },
  steps: { display: "grid", gap: 20 },
  step: { display: "flex", gap: 18, paddingBottom: 19, borderBottom: "1px solid #263449" },
  stepNumber: { color: "#8eacd7", fontSize: 12, fontWeight: 800, paddingTop: 15 },
  bottomCta: { textAlign: "center", border: "1px solid #31435b", borderRadius: 16, padding: "48px 24px", background: "radial-gradient(ellipse at top, #182946, #0e1726 75%)", margin: "30px 0 55px" },
  ctaTitle: { color: "#f1f6ff", fontSize: "clamp(25px, 3vw, 34px)", letterSpacing: "-.04em", maxWidth: 650, margin: "0 auto 14px" },
  ctaText: { color: "#a5b5ca", fontSize: 13, lineHeight: 1.8, maxWidth: 650, margin: "0 auto 22px" },
  footer: { display: "flex", justifyContent: "space-between", gap: 18, flexWrap: "wrap", borderTop: "1px solid #202b3b", padding: "22px 0 32px", color: "#73849b", fontSize: 10 },
};

