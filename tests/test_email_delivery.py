import pytest

from agenttrace.email_delivery import SMTPEmailSender


def test_verification_url_uses_fragment_and_requires_trusted_origin():
    value = SMTPEmailSender.verification_url(
        "random-token-value", "https://dashboard.example.test"
    )
    assert value == "https://dashboard.example.test/verify-email#token=random-token-value"
    assert SMTPEmailSender.verification_url(
        "random-token-value", "http://localhost:3000"
    ).endswith("#token=random-token-value")

    with pytest.raises(ValueError):
        SMTPEmailSender.verification_url("token", "http://dashboard.example.test")
    with pytest.raises(ValueError):
        SMTPEmailSender.verification_url(
            "token", "https://dashboard.example.test/untrusted-path"
        )


def test_smtp_configuration_requires_tls_sender_and_paired_credentials(monkeypatch):
    monkeypatch.setenv("AGENTTRACE_EMAIL_HOST", "smtp.example.test")
    monkeypatch.setenv("AGENTTRACE_EMAIL_FROM", "no-reply@example.test")
    monkeypatch.setenv("AGENTTRACE_EMAIL_PORT", "465")
    monkeypatch.setenv("AGENTTRACE_EMAIL_USERNAME", "mailer")
    monkeypatch.setenv("AGENTTRACE_EMAIL_PASSWORD", "smtp-secret")
    monkeypatch.setenv("AGENTTRACE_EMAIL_USE_SSL", "1")
    sender = SMTPEmailSender.from_environment()
    assert sender is not None
    assert sender.use_ssl is True
    assert sender.port == 465

    monkeypatch.delenv("AGENTTRACE_EMAIL_PASSWORD")
    with pytest.raises(ValueError, match="must be paired"):
        SMTPEmailSender.from_environment()


def test_smtp_delivery_uses_starttls_before_authentication(monkeypatch):
    events = []

    class FakeSMTP:
        def __init__(self, host, port, timeout):
            events.append(("connect", host, port, timeout))

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, traceback):
            events.append(("close",))

        def ehlo(self):
            events.append(("ehlo",))

        def starttls(self, context):
            events.append(("starttls", context))

        def login(self, username, password):
            events.append(("login", username, password))

        def send_message(self, message):
            events.append(("send", message["To"], message["Subject"]))

    monkeypatch.setattr("agenttrace.email_delivery.smtplib.SMTP", FakeSMTP)
    sender = SMTPEmailSender(
        host="smtp.example.test",
        port=587,
        sender="no-reply@example.test",
        username="mailer",
        password="smtp-secret",
    )
    sender.send_verification(
        "person@example.test",
        "https://dashboard.example.test/verify-email#token=secret-token",
        30,
    )
    assert [item[0] for item in events] == [
        "connect", "ehlo", "starttls", "ehlo", "login", "send", "close"
    ]
    assert events[-2][1] == "person@example.test"
