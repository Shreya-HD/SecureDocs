import base64
import hashlib
import os
import re
import secrets
from urllib.parse import urlsplit, urlunsplit


QR_TOKEN_BYTES = 32
_TOKEN_PATTERN = re.compile(r"^[A-Za-z0-9_-]{43}$")
_LOOPBACK_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})


class QrConfigurationError(Exception):
    """Raised when the QR resolution URL configuration is invalid."""


class QrTokenGenerationError(Exception):
    """Raised when secure random token material cannot be generated."""


class QrTokenFormatError(ValueError):
    """Raised when a value is not a generated QR token."""


def generate_qr_token() -> str:
    """Create a 256-bit URL-safe token without padding."""
    try:
        token_bytes = secrets.token_bytes(QR_TOKEN_BYTES)
        if len(token_bytes) != QR_TOKEN_BYTES:
            raise QrTokenGenerationError(
                "Secure QR token generation failed."
            )
        token = base64.urlsafe_b64encode(
            token_bytes
        ).rstrip(b"=").decode("ascii")
    except (OSError, TypeError, ValueError):
        raise QrTokenGenerationError(
            "Secure QR token generation failed."
        ) from None
    if not _TOKEN_PATTERN.fullmatch(token):
        raise QrTokenGenerationError(
            "Secure QR token generation failed."
        )
    return token


def hash_qr_token(token: str) -> str:
    """Return the SHA-256 digest used for token lookup."""
    if not isinstance(token, str) or not _TOKEN_PATTERN.fullmatch(token):
        raise QrTokenFormatError("QR token format is invalid.")
    return hashlib.sha256(token.encode("ascii")).hexdigest()


def _validated_base_url(
    base_url: str | None,
    app_environment: str | None,
) -> str:
    configured_value = (
        base_url if base_url is not None else os.getenv("QR_BASE_URL", "")
    )
    if not isinstance(configured_value, str):
        raise QrConfigurationError("QR base URL is missing or invalid.")
    configured_url = configured_value.strip()
    environment = (
        app_environment
        if app_environment is not None
        else os.getenv("APP_ENV", "production")
    ).strip().lower()

    if (
        not configured_url
        or "\\" in configured_url
        or "?" in configured_url
        or "#" in configured_url
        or any(ord(character) < 32 for character in configured_url)
    ):
        raise QrConfigurationError("QR base URL is missing or invalid.")

    try:
        parsed = urlsplit(configured_url)
        hostname = parsed.hostname
        port = parsed.port
    except ValueError:
        raise QrConfigurationError("QR base URL is invalid.") from None

    if (
        not hostname
        or any(character.isspace() for character in hostname)
        or (port is not None and port == 0)
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
        or parsed.path not in ("", "/")
    ):
        raise QrConfigurationError("QR base URL is invalid.")

    if parsed.scheme.lower() == "https":
        pass
    elif (
        parsed.scheme.lower() == "http"
        and environment == "development"
        and hostname.lower() in _LOOPBACK_HOSTS
    ):
        pass
    else:
        raise QrConfigurationError(
            "QR base URL must use HTTPS outside development loopback."
        )

    return urlunsplit(
        (parsed.scheme.lower(), parsed.netloc, "", "", "")
    ).rstrip("/")


def build_qr_url(
    token: str,
    base_url: str | None = None,
    app_environment: str | None = None,
) -> str:
    """Build the fixed QR resolution URL from validated configuration."""
    if not isinstance(token, str) or not _TOKEN_PATTERN.fullmatch(token):
        raise QrTokenFormatError("QR token format is invalid.")
    validated_base = _validated_base_url(base_url, app_environment)
    return f"{validated_base}/evidence/qr/{token}"
