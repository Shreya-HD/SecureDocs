
import logging
import os

import httpx
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger("sdems.email")

RESEND_API_URL = "https://api.resend.com/emails"


class EmailDeliveryError(Exception):
    """Raised when an email cannot be delivered."""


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

        except httpx.HTTPError:
            logger.exception("Email delivery through Resend failed.")

            raise EmailDeliveryError(
                "Email delivery failed. Please try again later."
            ) from None

    raise EmailDeliveryError(
        "Unsupported email provider configuration."
    )
