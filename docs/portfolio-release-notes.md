# Portfolio MVP release notes

This snapshot describes the local portfolio MVP, not a published package or hosted service.

## Included

- Python SDK with nested spans, events, metrics and error capture.
- FastAPI ingestion and query service with SQLite persistence.
- Next.js dashboard for trace search, filtering and inspection.
- Synthetic monitoring demo with a deliberately failed execution.
- Automated Python and frontend checks and Docker image builds.

## Review path

1. Read the [architecture and demo guide](architecture-and-demo.md).
2. Follow the [portfolio demo walkthrough](portfolio-demo-guide.md).
3. Use the [review discussion questions](portfolio-review-questions.md) to explore design trade-offs.

## Scope and limitations

The demo does not require a paid LLM provider. Its retrieval and ranking are simulated; telemetry ingestion and dashboard inspection are real. The project is a local MVP, not a production-scale hosted service. No package-registry release or public deployment is implied.

See the [README](../README.md) for setup, quality checks and current limitations.
