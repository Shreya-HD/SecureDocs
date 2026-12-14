import hashlib
import hmac
import math
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import delete, func, text
from sqlalchemy.orm import Session

from auth import SECRET_KEY
from db_models import AuditLog, AuthRateLimitEvent, User


@dataclass(frozen=True)
class RateLimit:
    attempts: int
    window_seconds: int


RATE_LIMITS = {
    "login": {
        "email": RateLimit(5, 15 * 60),
        "ip": RateLimit(30, 15 * 60),
    },
    "registration_submit": {
        "email": RateLimit(3, 60 * 60),
        "ip": RateLimit(20, 60 * 60),
    },
    "registration_verify": {
        "email": RateLimit(5, 15 * 60),
        "ip": RateLimit(30, 15 * 60),
    },
    "otp_resend": {
        "email": RateLimit(5, 60 * 60),
        "ip": RateLimit(20, 60 * 60),
    },
    "login_otp_send": {
        "email": RateLimit(5, 60 * 60),
        "ip": RateLimit(20, 60 * 60),
    },
    "login_otp_verify": {
        "email": RateLimit(5, 15 * 60),
        "ip": RateLimit(30, 15 * 60),
    },
    "password_reset_request": {
        "email": RateLimit(3, 60 * 60),
        "ip": RateLimit(20, 60 * 60),
    },
    "password_reset": {
        "email": RateLimit(5, 15 * 60),
        "ip": RateLimit(30, 15 * 60),
    },
}


def _bucket_hash(operation: str, dimension: str, value: str) -> str:
    message = f"{operation}:{dimension}:{value}".encode("utf-8")
    return hmac.new(
        SECRET_KEY.encode("utf-8"),
        message,
        hashlib.sha256,
    ).hexdigest()


def _bucket_lock_key(bucket_hash: str) -> int:
    return int.from_bytes(
        bytes.fromhex(bucket_hash[:16]),
        byteorder="big",
        signed=True,
    )


def _normalized_datetime(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _buckets(operation: str, email: str | None, ip_address: str | None):
    if operation not in RATE_LIMITS:
        raise ValueError(f"Unknown authentication rate-limit operation: {operation}")

    values = []
    if email:
        values.append(("email", email.strip().lower()))
    if ip_address:
        values.append(("ip", ip_address))

    return [
        (
            dimension,
            _bucket_hash(operation, dimension, value),
            RATE_LIMITS[operation][dimension],
        )
        for dimension, value in values
    ]


def _write_lockout_audit(
    db: Session,
    operation: str,
    dimension: str,
    bucket_hash: str,
    email: str | None,
    ip_address: str | None,
    now: datetime,
    window_seconds: int,
) -> None:
    lockout_cutoff = now - timedelta(seconds=window_seconds)
    already_logged = (
        db.query(AuthRateLimitEvent.event_id)
        .filter(
            AuthRateLimitEvent.operation == operation,
            AuthRateLimitEvent.bucket_hash == bucket_hash,
            AuthRateLimitEvent.is_lockout.is_(True),
            AuthRateLimitEvent.occurred_at >= lockout_cutoff,
        )
        .first()
    )
    if already_logged:
        return

    db.add(
        AuthRateLimitEvent(
            operation=operation,
            bucket_hash=bucket_hash,
            occurred_at=now,
            is_lockout=True,
        )
    )
    db.add(
        AuditLog(
            actor_email=(
                db.query(User.email)
                .filter(User.email == email)
                .scalar()
                if email
                else None
            ),
            action="AUTH_RATE_LIMITED",
            details=(
                f"Authentication rate limit triggered for {operation} "
                f"({dimension} bucket {bucket_hash[:12]})."
            ),
            ip_address=ip_address,
            created_at=now,
        )
    )


def consume_auth_attempt(
    db: Session,
    operation: str,
    email: str | None,
    ip_address: str | None,
) -> None:
    """Atomically check and record one auth attempt per email and source IP."""
    now = datetime.now(timezone.utc)
    normalized_email = email.strip().lower() if email else None
    buckets = _buckets(operation, normalized_email, ip_address)

    for lock_key in sorted({_bucket_lock_key(bucket_hash) for _, bucket_hash, _ in buckets}):
        db.execute(
            text("SELECT pg_advisory_xact_lock(:lock_key)"),
            {"lock_key": lock_key},
        )

    for dimension, bucket_hash, limit in buckets:
        cutoff = now - timedelta(seconds=limit.window_seconds)
        matching = db.query(AuthRateLimitEvent).filter(
            AuthRateLimitEvent.operation == operation,
            AuthRateLimitEvent.bucket_hash == bucket_hash,
            AuthRateLimitEvent.is_lockout.is_(False),
            AuthRateLimitEvent.occurred_at >= cutoff,
        )
        attempt_count = matching.with_entities(func.count()).scalar() or 0
        if attempt_count >= limit.attempts:
            oldest_attempt = (
                matching.order_by(AuthRateLimitEvent.occurred_at.asc())
                .with_entities(AuthRateLimitEvent.occurred_at)
                .first()
            )
            retry_after = limit.window_seconds
            if oldest_attempt:
                unlock_at = (
                    _normalized_datetime(oldest_attempt[0])
                    + timedelta(seconds=limit.window_seconds)
                )
                retry_after = max(
                    1,
                    math.ceil((unlock_at - now).total_seconds()),
                )
            _write_lockout_audit(
                db=db,
                operation=operation,
                dimension=dimension,
                bucket_hash=bucket_hash,
                email=normalized_email,
                ip_address=ip_address,
                now=now,
                window_seconds=limit.window_seconds,
            )
            db.commit()
            raise HTTPException(
                status_code=429,
                detail=(
                    f"Too many {operation.replace('_', ' ')} attempts. "
                    f"Try again in {retry_after} seconds."
                ),
                headers={"Retry-After": str(retry_after)},
            )

    db.execute(
        delete(AuthRateLimitEvent).where(
            AuthRateLimitEvent.occurred_at < now - timedelta(days=1)
        )
    )
    for _, bucket_hash, _ in buckets:
        db.add(
            AuthRateLimitEvent(
                operation=operation,
                bucket_hash=bucket_hash,
                occurred_at=now,
                is_lockout=False,
            )
        )
    db.commit()


def clear_auth_attempts(
    db: Session,
    operation: str,
    email: str | None,
    ip_address: str | None,
    commit: bool = True,
) -> None:
    buckets = _buckets(
        operation,
        email.strip().lower() if email else None,
        ip_address,
    )
    for _, bucket_hash, _ in buckets:
        db.execute(
            delete(AuthRateLimitEvent).where(
                AuthRateLimitEvent.operation == operation,
                AuthRateLimitEvent.bucket_hash == bucket_hash,
            )
        )
    if commit:
        db.commit()
