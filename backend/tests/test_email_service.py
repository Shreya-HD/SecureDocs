import re
from uuid import uuid4

import pytest

import email_service
from database import SessionLocal
from email_verification_service import (
    issue_email_verification_code,
    verify_email_verification_code,
)
from rbac_models import EmailVerificationCode


class FakeSMTP:
    messages = []
    starttls_calls = 0
    logins = []

    def __init__(self, host, port, timeout, context=None):
        self.host = host
        self.port = port
        self.timeout = timeout
        self.context = context

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False

    def ehlo(self):
        return None

    def starttls(self, context=None):
        type(self).starttls_calls += 1

    def login(self, username, password):
        type(self).logins.append((username, password))

    def send_message(self, message):
        type(self).messages.append(message)
        return {}


@pytest.fixture
def smtp_environment(monkeypatch):
    FakeSMTP.messages = []
    FakeSMTP.starttls_calls = 0
    FakeSMTP.logins = []
    monkeypatch.setattr(email_service.smtplib, "SMTP", FakeSMTP)
    monkeypatch.setattr(email_service.smtplib, "SMTP_SSL", FakeSMTP)
    monkeypatch.setenv("EMAIL_PROVIDER", "smtp")
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("SMTP_HOST", "smtp.example.invalid")
    monkeypatch.setenv("SMTP_PORT", "587")
    monkeypatch.setenv("SMTP_USERNAME", "smtp-test-user")
    monkeypatch.setenv("SMTP_PASSWORD", "smtp-test-secret")
    monkeypatch.setenv("SMTP_FROM_EMAIL", "no-reply@example.invalid")
    monkeypatch.setenv("SMTP_USE_TLS", "true")
    monkeypatch.setenv("SMTP_USE_SSL", "false")
    monkeypatch.setenv("EMAIL_OTP_SECRET", "pytest-otp-secret-" + "x" * 40)
    return FakeSMTP


def test_smtp_delivers_all_otp_purposes_and_verifies_codes(
    smtp_environment, caplog
):
    smtp = smtp_environment
    email = f"smtp-otp-{uuid4().hex}@example.invalid"
    purposes = ("registration", "login", "password_reset")

    try:
        with SessionLocal() as db:
            for purpose in purposes:
                result = issue_email_verification_code(db, email, purpose)
                assert result["delivery_provider"] == "smtp"
                assert len(smtp.messages) == purposes.index(purpose) + 1

                message = smtp.messages[-1]
                assert message["To"] == email
                assert message["From"] == "no-reply@example.invalid"
                plain_body = message.get_body(
                    preferencelist=("plain",)
                ).get_content()
                html_body = message.get_body(
                    preferencelist=("html",)
                ).get_content()
                match = re.search(r"\b\d{6}\b", plain_body)
                assert match
                code = match.group(0)
                assert code in html_body

                assert verify_email_verification_code(
                    db, email, purpose, code
                )
                db.commit()

        assert smtp.starttls_calls == len(purposes)
        assert smtp.logins == [
            ("smtp-test-user", "smtp-test-secret")
        ] * len(purposes)
        assert "smtp-test-secret" not in caplog.text
        for message in smtp.messages:
            code = re.search(
                r"\b\d{6}\b",
                message.get_body(preferencelist=("plain",)).get_content(),
            ).group(0)
            assert code not in caplog.text
    finally:
        with SessionLocal() as db:
            db.query(EmailVerificationCode).filter(
                EmailVerificationCode.email == email
            ).delete(synchronize_session=False)
            db.commit()


def test_smtp_configuration_status_does_not_expose_credentials(
    smtp_environment,
):
    status = email_service.get_email_provider_status()

    assert status == {
        "email_provider_mode": "smtp",
        "email_provider_configured": True,
        "smtp_configuration_status": "ready",
        "smtp_transport": "starttls",
    }
    assert "smtp-test-secret" not in repr(status)
    assert "smtp.example.invalid" not in repr(status)


def test_smtp_supports_implicit_ssl(smtp_environment, monkeypatch):
    smtp = smtp_environment
    monkeypatch.setenv("SMTP_USE_TLS", "false")
    monkeypatch.setenv("SMTP_USE_SSL", "true")
    monkeypatch.setenv("SMTP_PORT", "465")

    result = email_service.send_email(
        recipient="dev@example.invalid",
        subject="SSL delivery",
        html_content="<p>Code</p>",
        text_content="Code",
    )

    assert result == {"provider": "smtp", "status": "accepted"}
    assert smtp.messages[-1]["Subject"] == "SSL delivery"
    assert email_service.get_email_provider_status()["smtp_transport"] == "ssl"


def test_console_provider_remains_available_for_development(monkeypatch):
    monkeypatch.setenv("EMAIL_PROVIDER", "console")
    monkeypatch.setenv("APP_ENV", "development")
    output = []
    monkeypatch.setattr("builtins.print", lambda *args, **kwargs: output.append(args))

    result = email_service.send_email(
        recipient="dev@example.invalid",
        subject="Development OTP",
        html_content="<p>123456</p>",
        text_content="123456",
    )

    assert result == {"provider": "console", "status": "accepted"}
    assert any("SDEMS DEVELOPMENT EMAIL" in str(line) for line in output)
