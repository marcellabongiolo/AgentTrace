import pytest

from agenttrace.redaction import REDACTED, TelemetryRedactor


def test_redacts_sensitive_fields_recursively_and_preserves_safe_metrics():
    redactor = TelemetryRedactor()
    payload = {
        "metadata": {
            "api_key": "provider-secret",
            "nested": [{"authorization": "Bearer private-value"}],
            "environment": "production",
        },
        "spans": [
            {
                "error": "Request failed with Bearer abc.def-123",
                "metrics": {
                    "llm.input_tokens": 120,
                    "llm.output_tokens": 30,
                    "token_count": 150,
                },
            }
        ],
    }

    result = redactor.redact(payload)

    assert result["metadata"]["api_key"] == REDACTED
    assert result["metadata"]["nested"][0]["authorization"] == REDACTED
    assert result["metadata"]["environment"] == "production"
    assert result["spans"][0]["error"] == f"Request failed with {REDACTED}"
    assert result["spans"][0]["metrics"] == {
        "llm.input_tokens": 120,
        "llm.output_tokens": 30,
        "token_count": 150,
    }
    assert payload["metadata"]["api_key"] == "provider-secret"


@pytest.mark.parametrize(
    "secret",
    [
        "sk-proj-1234567890abcdefghijkl",
        "AKIA1234567890ABCDEF",
        "ghp_123456789012345678901234567890",
        "xoxb-12345678901234567890",
        "eyJabcdefghijk.abcdefghijk.abcdefghijk",
    ],
)
def test_redacts_common_provider_and_platform_secret_formats(secret):
    redactor = TelemetryRedactor()
    assert redactor.redact(f"credential={secret}") == f"credential={REDACTED}"


def test_custom_patterns_are_applied_to_free_text():
    redactor = TelemetryRedactor([r"internal-[A-Z]{8}"])
    assert redactor.redact("upstream internal-ABCDEFGH failed") == (
        f"upstream {REDACTED} failed"
    )


def test_invalid_custom_pattern_fails_during_policy_creation():
    with pytest.raises(ValueError, match="Invalid telemetry redaction regex"):
        TelemetryRedactor(["["])
