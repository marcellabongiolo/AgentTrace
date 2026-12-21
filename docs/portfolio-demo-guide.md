# Portfolio demo walkthrough

Use this guide to explore the local AgentTrace MVP. The demo uses synthetic data and does not require a paid LLM provider.

## Prepare

Follow the [local demo instructions](architecture-and-demo.md#five-minute-local-demo) to configure the environment, start Compose and export three demo runs. Do not commit your local environment file.

## Suggested walkthrough

1. Open the dashboard at localhost:3000 and sign in.
2. Refresh data and select a Document Research Agent execution.
3. Inspect the nested retrieve_documents, rank_results and prepare_summary spans.
4. Select the intentionally failed execution and inspect its error.
5. Run **Analyze recent traces** and explore divergence, context findings, retries, timeouts and failure clustering.

## What to explain

- The SDK records application-provided spans and events; it does not collect hidden model reasoning.
- The API validates and persists telemetry in SQLite, and the dashboard queries it for inspection.
- The example's retrieval, ranking and failure are simulated; the instrumentation and dashboard are real.
- The project is a local portfolio MVP, not a production-scale hosted service.

## Expected observations

- The sample runs appear under Document Research Agent after refresh.
- A successful trace shows nested retrieval, ranking and summary spans.
- The intentionally failed run exposes an error for inspection.
- The analysis view presents diagnostic evidence from recent traces.

If the list is empty, confirm the demo was exported rather than run offline, then refresh the dashboard. See the [local demo instructions](architecture-and-demo.md#five-minute-local-demo) for setup.

## Further reading

- [Architecture and reproducible demo](architecture-and-demo.md)
- [Repository overview and quality checks](../README.md)
