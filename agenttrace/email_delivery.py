"""Minimal TLS-only SMTP delivery for account verification."""

from __future__ import annotations

import os
import smtplib
import ssl
from email.message import EmailMessage
from urllib.parse import urlsplit


class SMTPEmailSender:
    """Send plain-text transactional verification mail over authenticated TLS."""

    def __init__(
        self,
        *,
        host: str,
        port: int,
        sender: str,
        username: str | None = None,
        password: str | None = None,
        use_ssl: bool = False,
        timeout: float = 10.0,
    ) -> None:
        if not host or not sender or not 1 <= int(port) <= 65535:
            raise ValueError("SMTP host, sender and a valid port are required")
        if bool(username) != bool(password):
            raise ValueError("SMTP username and password must be configured together")
        self.host = host
        self.port = int(port)
        self.sender = sender
        self.username = username
        self.password = password
        self.use_ssl = use_ssl
        self.timeout = timeout

    @classmethod
    def from_environment(cls) -> SMTPEmailSender | None:
        host = os.getenv("AGENTTRACE_EMAIL_HOST", "").strip()
        sender = os.getenv("AGENTTRACE_EMAIL_FROM", "").strip()
        username = os.getenv("AGENTTRACE_EMAIL_USERNAME", "").strip() or None
        password = os.getenv("AGENTTRACE_EMAIL_PASSWORD") or None
        port_text = os.getenv("AGENTTRACE_EMAIL_PORT", "587")
        use_ssl_text = os.getenv("AGENTTRACE_EMAIL_USE_SSL", "0").strip().lower()

        if not host and not sender and not username and not password:
            return None
        if not host or not sender:
            raise ValueError(
                "Email delivery requires AGENTTRACE_EMAIL_HOST and AGENTTRACE_EMAIL_FROM"
            )
        if bool(username) != bool(password):
            raise ValueError(
                "AGENTTRACE_EMAIL_USERNAME and AGENTTRACE_EMAIL_PASSWORD must be paired"
            )
        if use_ssl_text not in {"0", "1", "false", "true"}:
            raise ValueError("AGENTTRACE_EMAIL_USE_SSL must be true or false")
        try:
            port = int(port_text)
        except ValueError as exc:
            raise ValueError("AGENTTRACE_EMAIL_PORT must be an integer") from exc
        return cls(
            host=host,
            port=port,
            sender=sender,
            username=username,
            password=password,
            use_ssl=use_ssl_text in {"1", "true"},
        )

    @staticmethod
    def verification_url(token: str, dashboard_origin: str) -> str:
        parsed = urlsplit(dashboard_origin)
        local_http = parsed.scheme == "http" and parsed.hostname in {
            "localhost", "127.0.0.1", "::1"
        }
        if (
            parsed.scheme != "https" and not local_http
        ) or not parsed.netloc or parsed.username or parsed.password or parsed.path or parsed.query or parsed.fragment:
            raise ValueError("AGENTTRACE_DASHBOARD_ORIGIN must be a trusted origin")
        return f"{dashboard_origin}/verify-email#token={token}"

    def send_verification(
        self, recipient: str, verification_url: str, expires_in_minutes: int
    ) -> None:
        message = EmailMessage()
        message["Subject"] = "TracePilot — verify your email address"
        message["From"] = self.sender
        message["To"] = recipient
        message.set_content(
            "A TracePilot account signup was requested for this email address.\n\n"
            f"Verify your email and choose a password using this link:\n{verification_url}\n\n"
            f"This link expires in {expires_in_minutes} minutes and can be used once. "
            "If you did not request this, you can ignore this message.\n"
        )

        context = ssl.create_default_context()
        if self.use_ssl:
            with smtplib.SMTP_SSL(
                self.host, self.port, timeout=self.timeout, context=context
            ) as client:
                if self.username and self.password:
                    client.login(self.username, self.password)
                client.send_message(message)
            return

        with smtplib.SMTP(self.host, self.port, timeout=self.timeout) as client:
            client.ehlo()
            client.starttls(context=context)
            client.ehlo()
            if self.username and self.password:
                client.login(self.username, self.password)
            client.send_message(message)
