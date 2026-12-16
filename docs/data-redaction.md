# Telemetry data redaction

The FastAPI ingestion endpoint applies a redaction policy to each validated trace **before it is written to SQLite**. The policy works recursively through trace metadata, span errors, event messages and attributes, and metric values.

## Built-in coverage

- Sensitive structured fields are replaced with `[REDACTED]` when their names identify credentials, including API keys, authorization headers, access/refresh tokens, passwords, cookies, private keys and credentials.
- Common secret formats are detected in free text, including Bearer credentials, OpenAI-style keys, AWS access-key IDs, GitHub tokens, Slack tokens and JWT-shaped values.
- Token-count metrics such as `llm.input_tokens`, `llm.output_tokens` and `token_count` are retained; their names are not treated as credentials.
- The input object is not mutated. Non-sensitive values remain unchanged.

## Custom patterns

Supply additional Python regular expressions when constructing the API:

```python
from agenttrace.api import create_app

app = create_app(
    redaction_patterns=[
        r"customer-[A-Z]{6}",
        r"internal-[0-9]{10}",
    ],
)
```

For deployment configuration, set `AGENTTRACE_REDACTION_PATTERNS` to a JSON array of regex strings:

```dotenv
AGENTTRACE_REDACTION_PATTERNS=["customer-[A-Z]{6}","internal-[0-9]{10}"]
```

Invalid JSON or invalid regular expressions fail application startup rather than silently disabling the policy.

## Scope and limitations

- Redaction is applied at the API ingestion boundary before database persistence. It does not remove secrets from the instrumented application's memory, local logs, network traffic before it reaches the API, or other systems.
- This is defense in depth, not a guarantee that every secret or personal-data format is recognized. New credential formats, encoded values, binary payloads and arbitrary sensitive business data may pass through.
- Applications should avoid sending prompts, completions, credentials or unnecessary personal data in telemetry in the first place.
- Review custom patterns against representative fixtures. Broad expressions can redact useful diagnostic content.
- This policy does not collect hidden model reasoning and does not change the SDK's event semantics.

Keep the API behind authentication and HTTPS, restrict network access, and treat stored telemetry as potentially sensitive even when redaction is enabled.
