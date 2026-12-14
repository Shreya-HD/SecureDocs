
import hashlib
import hmac
import os
import secrets

from datetime import datetime, timedelta, timezone

from sqlalchemy import text
from sqlalchemy.orm import Session

from rbac_models import EmailVerificationCode
from email_service import send_email, EmailDeliveryError


OTP_LENGTH = 6
OTP_EXPIRY_MINUTES = 5
OTP_MAX_ATTEMPTS = 5
OTP_RESEND_COOLDOWN_SECONDS = 60

ALLOWED_PURPOSES = {
    "registration",
    "password_reset",
    "login",
}


class EmailVerificationError(Exception):
    """Raised when email verification cannot be completed."""


def get_otp_secret() -> bytes:
    secret = os.getenv("EMAIL_OTP_SECRET")

    if not secret or len(secret.encode("utf-8")) < 32:
        raise EmailVerificationError(
            "Email verification security configuration is incomplete."
        )

    return secret.encode("utf-8")


def normalize_email(email: str) -> str:
    return email.strip().lower()


def generate_otp() -> str:
    return str(secrets.randbelow(10 ** OTP_LENGTH)).zfill(OTP_LENGTH)


def hash_otp(email: str, purpose: str, otp: str) -> str:
    secret = get_otp_secret()

    message = (
        f"{normalize_email(email)}|{purpose}|{otp}"
    ).encode("utf-8")

    return hmac.new(
        secret,
        message,
        hashlib.sha256,
    ).hexdigest()


def acquire_otp_lock(
    db: Session,
    email: str,
    purpose: str,
) -> None:
    """
    Serialize OTP operations for the same email and purpose.

    PostgreSQL transaction-level advisory locks also protect
    first-time issuance when no OTP database row exists yet.
    """

    lock_identity = f"{normalize_email(email)}|{purpose}"

    lock_key = int.from_bytes(
        hashlib.sha256(
            lock_identity.encode("utf-8")
        ).digest()[:8],
        byteorder="big",
        signed=True,
    )

    db.execute(
        text("SELECT pg_advisory_xact_lock(:lock_key)"),
        {"lock_key": lock_key},
    )


def issue_email_verification_code(
    db: Session,
    email: str,
    purpose: str,
) -> dict:

    email = normalize_email(email)

    if purpose not in ALLOWED_PURPOSES:
        raise EmailVerificationError("Invalid verification purpose.")

    if not email:
        raise EmailVerificationError("Email address is required.")

    now = datetime.now(timezone.utc)

    try:
        # Prevent simultaneous issuance for the same email and purpose.
        acquire_otp_lock(db, email, purpose)

        latest_code = (
            db.query(EmailVerificationCode)
            .filter(
                EmailVerificationCode.email == email,
                EmailVerificationCode.purpose == purpose,
            )
            .order_by(
                EmailVerificationCode.created_at.desc()
            )
            .with_for_update()
            .first()
        )

        if latest_code and now < latest_code.resend_after:
            raise EmailVerificationError(
                "Please wait before requesting another verification code."
            )

        otp = generate_otp()
        otp_hash = hash_otp(email, purpose, otp)

        expires_at = now + timedelta(
            minutes=OTP_EXPIRY_MINUTES
        )

        resend_after = now + timedelta(
            seconds=OTP_RESEND_COOLDOWN_SECONDS
        )

        # Invalidate previous unused codes.
        (
            db.query(EmailVerificationCode)
            .filter(
                EmailVerificationCode.email == email,
                EmailVerificationCode.purpose == purpose,
                EmailVerificationCode.consumed_at.is_(None),
                EmailVerificationCode.superseded_at.is_(None),
            )
            .update(
                {"superseded_at": now},
                synchronize_session=False,
            )
        )

        verification = EmailVerificationCode(
            email=email,
            purpose=purpose,
            code_hash=otp_hash,
            expires_at=expires_at,
            attempts=0,
            max_attempts=OTP_MAX_ATTEMPTS,
            created_at=now,
            resend_after=resend_after,
        )

        db.add(verification)

        # Persist before sending so the code exists when email arrives.
        db.commit()
        db.refresh(verification)

    except EmailVerificationError:
        db.rollback()
        raise

    except Exception:
        db.rollback()
        raise EmailVerificationError(
            "Unable to issue a verification code."
        ) from None

    subject = "SecureDocs - Email Verification Code"

    text_content = (
        f"Your SecureDocs verification code is: {otp}\n\n"
        f"This code expires in {OTP_EXPIRY_MINUTES} minutes.\n"
        f"Maximum verification attempts: {OTP_MAX_ATTEMPTS}.\n"
        "Do not share this code with anyone.\n"
        "If you did not request this code, you can ignore this email."
    )

    html_content = f"""
    <html>
      <body>
        <h2>SecureDocs Email Verification</h2>
        <p>Your verification code is:</p>
        <h1 style="letter-spacing: 6px;">{otp}</h1>
        <p>This code expires in {OTP_EXPIRY_MINUTES} minutes.</p>
        <p>Maximum verification attempts: {OTP_MAX_ATTEMPTS}.</p>
        <p>Do not share this code with anyone.</p>
        <p>If you did not request this code, ignore this email.</p>
      </body>
    </html>
    """

    try:
        delivery = send_email(
            recipient=email,
            subject=subject,
            html_content=html_content,
            text_content=text_content,
        )

    except EmailDeliveryError:
        # Invalidate the code if delivery fails.
        try:
            db.rollback()

            failed_code = db.get(
                EmailVerificationCode,
                verification.code_id,
            )

            if failed_code:
                failed_code.superseded_at = datetime.now(
                    timezone.utc
                )
                db.commit()

        except Exception:
            db.rollback()

        raise EmailVerificationError(
            "Unable to send the verification email. Please try again later."
        ) from None

    return {
        "message": "Verification code sent successfully.",
        "expires_in_seconds": OTP_EXPIRY_MINUTES * 60,
        "resend_after_seconds": OTP_RESEND_COOLDOWN_SECONDS,
        "delivery_provider": delivery.get("provider"),
    }


def verify_email_verification_code(
    db: Session,
    email: str,
    purpose: str,
    submitted_code: str,
) -> bool:

    email = normalize_email(email)

    if purpose not in ALLOWED_PURPOSES:
        raise EmailVerificationError("Invalid verification purpose.")

    if not email:
        return False

    if not submitted_code or not submitted_code.isdigit():
        return False

    if len(submitted_code) != OTP_LENGTH:
        return False

    now = datetime.now(timezone.utc)

    try:
        # Serialize verification attempts for this email and purpose.
        acquire_otp_lock(db, email, purpose)

        verification = (
            db.query(EmailVerificationCode)
            .filter(
                EmailVerificationCode.email == email,
                EmailVerificationCode.purpose == purpose,
                EmailVerificationCode.consumed_at.is_(None),
                EmailVerificationCode.superseded_at.is_(None),
            )
            .order_by(
                EmailVerificationCode.created_at.desc()
            )
            .with_for_update()
            .first()
        )

        if verification is None:
            return False

        if verification.expires_at <= now:
            verification.superseded_at = now
            db.flush()
            db.commit()
            return False

        if verification.attempts >= verification.max_attempts:
            return False

        submitted_hash = hash_otp(
            email,
            purpose,
            submitted_code,
        )

        if not hmac.compare_digest(
            verification.code_hash,
            submitted_hash,
        ):
            verification.attempts += 1

            # Failed attempts must persist.
            db.commit()

            return False

        # Successful OTP consumption is NOT committed here.
        # The registration route commits this together with:
        # 1. registration.email_verified_at
        # 2. registration audit event
        verification.consumed_at = now

        db.flush()

        return True

    except Exception:
        db.rollback()
        raise
