
import logging
import os
import smtplib
import ssl
from dataclasses import dataclass
from email.message import EmailMessage

import httpx
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger("sdems.email")

RESEND_API_URL = "https://api.resend.com/emails"
SMTP_TIMEOUT_SECONDS = 15


class EmailDeliveryError(Exception):
    """Raised when an email cannot be delivered."""


@dataclass(frozen=True)
class SMTPSettings:
    host: str
    port: int
    username: str | None
    password: str | None
    sender: str
    use_tls: bool
    use_ssl: bool


def _read_bool_setting(name: str, default: bool) -> bool:
    raw_value = os.getenv(name)
    if raw_value is None or not raw_value.strip():
        return default

    value = raw_value.strip().lower()
    if value in {"1", "true", "yes", "on"}:
        return True
    if value in {"0", "false", "no", "off"}:
        return False
    raise EmailDeliveryError("SMTP configuration is invalid.")


def _get_smtp_settings() -> SMTPSettings:
    host = os.getenv("SMTP_HOST", "").strip()
    sender = os.getenv("SMTP_FROM_EMAIL", "").strip()
    if not host or not sender:
        raise EmailDeliveryError("SMTP configuration is incomplete.")

    use_ssl = _read_bool_setting("SMTP_USE_SSL", False)
    use_tls = _read_bool_setting("SMTP_USE_TLS", not use_ssl)
    if use_ssl and use_tls:
        raise EmailDeliveryError("SMTP configuration is invalid.")

    raw_port = os.getenv("SMTP_PORT", "").strip()
    try:
        port = int(raw_port) if raw_port else (465 if use_ssl else 587)
    except ValueError:
        raise EmailDeliveryError("SMTP configuration is invalid.") from None
    if not 1 <= port <= 65535:
        raise EmailDeliveryError("SMTP configuration is invalid.")

    username = os.getenv("SMTP_USERNAME", "").strip() or None
    password = os.getenv("SMTP_PASSWORD") or None
    if bool(username) != bool(password):
        raise EmailDeliveryError("SMTP configuration is incomplete.")
    if username and not (use_tls or use_ssl):
        raise EmailDeliveryError(
            "SMTP authentication requires TLS or SSL."
        )

    return SMTPSettings(
        host=host,
        port=port,
        username=username,
        password=password,
        sender=sender,
        use_tls=use_tls,
        use_ssl=use_ssl,
    )


def get_email_provider_status() -> dict:
    """Return provider readiness without exposing hosts or credentials."""
    provider = os.getenv("EMAIL_PROVIDER", "console").strip().lower()
    environment = os.getenv("APP_ENV", "development").strip().lower()
    status = {
        "email_provider_mode": provider,
        "email_provider_configured": False,
        "smtp_configuration_status": "not_selected",
        "smtp_transport": None,
    }

    if provider == "console":
        status["email_provider_configured"] = environment == "development"
    elif provider == "smtp":
        try:
            settings = _get_smtp_settings()
        except EmailDeliveryError:
            status["smtp_configuration_status"] = "incomplete"
        else:
            status["email_provider_configured"] = True
            status["smtp_configuration_status"] = "ready"
            status["smtp_transport"] = (
                "ssl" if settings.use_ssl
                else "starttls" if settings.use_tls
                else "plain"
            )
    elif provider == "resend":
        status["email_provider_configured"] = bool(
            os.getenv("RESEND_API_KEY") and os.getenv("EMAIL_FROM")
        )

    return status


def _send_smtp_email(
    recipient: str,
    subject: str,
    html_content: str,
    text_content: str | None,
) -> dict:
    settings = _get_smtp_settings()
    message = EmailMessage()
    message["From"] = settings.sender
    message["To"] = recipient
    message["Subject"] = subject
    message.set_content(
        text_content or "Please view this message in an HTML-capable email client."
    )
    message.add_alternative(html_content, subtype="html")

    try:
        if settings.use_ssl:
            connection = smtplib.SMTP_SSL(
                settings.host,
                settings.port,
                timeout=SMTP_TIMEOUT_SECONDS,
                context=ssl.create_default_context(),
            )
        else:
            connection = smtplib.SMTP(
                settings.host,
                settings.port,
                timeout=SMTP_TIMEOUT_SECONDS,
            )

        with connection as server:
            if settings.use_tls:
                server.ehlo()
                server.starttls(context=ssl.create_default_context())
                server.ehlo()
            if settings.username:
                server.login(settings.username, settings.password)
            refused_recipients = server.send_message(message)
            if refused_recipients:
                raise smtplib.SMTPRecipientsRefused(refused_recipients)
    except (
        OSError,
        smtplib.SMTPException,
        ssl.SSLError,
        ValueError,
    ) as error:
        logger.warning(
            "SMTP email delivery failed (%s).",
            type(error).__name__,
        )
        raise EmailDeliveryError(
            "Email delivery failed. Please try again later."
        ) from None

    return {
        "provider": "smtp",
        "status": "accepted",
    }


def send_email(
    recipient: str,
    subject: str,
    html_content: str,
    text_content: str | None = None,
) -> dict:
    """
    Send an email using the configured provider.

    Development:
        EMAIL_PROVIDER=console

    Production:
        EMAIL_PROVIDER=smtp
        or
        EMAIL_PROVIDER=resend
    """

    provider = os.getenv("EMAIL_PROVIDER", "console").strip().lower()
    environment = os.getenv("APP_ENV", "development").strip().lower()

    if provider == "console":

        if environment != "development":
            raise EmailDeliveryError(
                "Console email delivery is disabled outside development."
            )

        print("\n========== SDEMS DEVELOPMENT EMAIL ==========")
        print("Recipient:", recipient)
        print("Subject:", subject)
        print(text_content or html_content)
        print("=============================================\n")

        return {
            "provider": "console",
            "status": "accepted",
        }

    if provider == "resend":

        api_key = os.getenv("RESEND_API_KEY")
        sender = os.getenv("EMAIL_FROM")

        if not api_key or not sender:
            raise EmailDeliveryError(
                "Resend configuration is incomplete."
            )

        payload = {
            "from": sender,
            "to": [recipient],
            "subject": subject,
            "html": html_content,
        }

        if text_content:
            payload["text"] = text_content

        try:
            response = httpx.post(
                RESEND_API_URL,
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json=payload,
                timeout=15.0,
            )

            response.raise_for_status()
            result = response.json()

            return {
                "provider": "resend",
                "status": "accepted",
                "message_id": result.get("id"),
            }

        except httpx.HTTPError as error:
            logger.warning(
                "Resend email delivery failed (%s).",
                type(error).__name__,
            )

            raise EmailDeliveryError(
                "Email delivery failed. Please try again later."
            ) from None

    if provider == "smtp":
        return _send_smtp_email(
            recipient=recipient,
            subject=subject,
            html_content=html_content,
            text_content=text_content,
        )

    raise EmailDeliveryError(
        "Unsupported email provider configuration."
    )
