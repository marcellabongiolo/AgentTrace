# Portfolio review discussion questions

Use these prompts alongside the [demo walkthrough](portfolio-demo-guide.md) and [architecture guide](architecture-and-demo.md). They are discussion prompts, not additional test results.

## Instrumentation and data flow

- Where does an agent execution begin and end in the SDK?
- How do nested spans represent operations within a trace?
- Which telemetry is supplied by the application rather than inferred by the platform?
- Follow one sample trace from the SDK through the API and storage to the dashboard.

## Failure diagnostics

- In the synthetic failed execution, which evidence identifies the first divergence?
- How do retries and timeouts appear in the diagnostic report?
- What can a baseline comparison show, and what cannot be concluded from synthetic data?

## Engineering trade-offs

- Why use SQLite for the local MVP, and what would motivate a different storage backend?
- How does the SDK behave when telemetry export is unavailable?
- Which checks run in CI, and which dashboard interactions are covered by simulated DOM tests rather than a real browser?
- Which capabilities are intentionally outside the local MVP scope?

## Suggested evidence

- [Local demo walkthrough](portfolio-demo-guide.md)
- [Architecture and demo](architecture-and-demo.md)
- [Failure diagnostics](failure-diagnostics.md)
- [Repository overview and quality checks](../README.md)

The demo uses synthetic telemetry and does not require an LLM provider key. It does not establish production-scale performance.
