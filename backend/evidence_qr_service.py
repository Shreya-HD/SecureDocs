from dataclasses import dataclass
from datetime import datetime, timezone
from io import BytesIO

import qrcode
from qrcode.constants import ERROR_CORRECT_H
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from db_models import Evidence, EvidenceQrCode, User
from qr_token_service import (
    QrConfigurationError,
    QrTokenGenerationError,
    QrTokenFormatError,
    build_qr_url,
    generate_qr_token,
    hash_qr_token,
)


TOKEN_COLLISION_ATTEMPTS = 5


class EvidenceQrServiceError(Exception):
    """Base error for evidence QR lifecycle operations."""


class EvidenceNotFoundError(EvidenceQrServiceError):
    pass


class QrCreatorUnavailableError(EvidenceQrServiceError):
    pass


class ActiveQrAlreadyExistsError(EvidenceQrServiceError):
    pass


class QrRecordNotFoundError(EvidenceQrServiceError):
    pass


class QrTokenCollisionError(EvidenceQrServiceError):
    pass


class QrImageGenerationError(EvidenceQrServiceError):
    pass


class QrPersistenceError(EvidenceQrServiceError):
    pass


class InvalidQrExpiryError(EvidenceQrServiceError):
    pass


@dataclass(frozen=True)
class EvidenceQrStatus:
    qr_id: str
    evidence_id: str
    status: str
    created_at: datetime
    expires_at: datetime | None
    revoked_at: datetime | None


@dataclass(frozen=True)
class GeneratedEvidenceQr:
    status: EvidenceQrStatus
    qr_url: str
    png_bytes: bytes
    media_type: str = "image/png"


def generate_qr_png(qr_url: str) -> bytes:
    """Render a high-error-correction QR PNG in memory."""
    try:
        code = qrcode.QRCode(
            version=None,
            error_correction=ERROR_CORRECT_H,
            box_size=10,
            border=4,
        )
        code.add_data(qr_url, optimize=0)
        code.make(fit=True)
        image = code.make_image(fill_color="black", back_color="white")
        output = BytesIO()
        image.save(
            output,
            format="PNG",
            optimize=False,
            compress_level=9,
        )
        return output.getvalue()
    except (OSError, TypeError, ValueError, qrcode.exceptions.DataOverflowError):
        raise QrImageGenerationError(
            "QR image generation failed."
        ) from None


def _utc_datetime(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _effective_status(
    qr_record: EvidenceQrCode,
    now: datetime,
) -> str:
    if (
        qr_record.status == "Active"
        and qr_record.expires_at is not None
        and _utc_datetime(qr_record.expires_at) <= now
    ):
        return "Expired"
    return qr_record.status


def _status_response(
    qr_record: EvidenceQrCode,
    now: datetime | None = None,
) -> EvidenceQrStatus:
    current_time = now or datetime.now(timezone.utc)
    return EvidenceQrStatus(
        qr_id=qr_record.qr_id,
        evidence_id=qr_record.evidence_id,
        status=_effective_status(qr_record, current_time),
        created_at=_utc_datetime(qr_record.created_at),
        expires_at=(
            _utc_datetime(qr_record.expires_at)
            if qr_record.expires_at is not None
            else None
        ),
        revoked_at=(
            _utc_datetime(qr_record.revoked_at)
            if qr_record.revoked_at is not None
            else None
        ),
    )


def _validate_expiry(expires_at: datetime | None) -> datetime | None:
    if expires_at is None:
        return None
    if expires_at.tzinfo is None or expires_at.utcoffset() is None:
        raise InvalidQrExpiryError("QR expiry must include a timezone.")

    normalized = expires_at.astimezone(timezone.utc)
    if normalized <= datetime.now(timezone.utc):
        raise InvalidQrExpiryError("QR expiry must be in the future.")
    return normalized


def _load_evidence(
    db: Session,
    evidence_id: str,
    *,
    for_update: bool = True,
) -> Evidence:
    query = db.query(Evidence).filter(Evidence.evidence_id == evidence_id)
    if for_update:
        query = query.with_for_update()
    evidence = query.one_or_none()
    if evidence is None:
        raise EvidenceNotFoundError("Evidence record was not found.")
    return evidence


def _load_active_qrs(
    db: Session,
    evidence_id: str,
) -> list[EvidenceQrCode]:
    return (
        db.query(EvidenceQrCode)
        .filter(
            EvidenceQrCode.evidence_id == evidence_id,
            EvidenceQrCode.status == "Active",
        )
        .with_for_update()
        .all()
    )


def _validate_creator(db: Session, creator: User) -> User:
    creator_email = getattr(creator, "email", None)
    if not creator_email:
        raise QrCreatorUnavailableError(
            "QR creator is unavailable."
        )
    persisted_creator = (
        db.query(User)
        .filter(
            User.email == creator_email,
            User.is_active.is_(True),
        )
        .one_or_none()
    )
    if persisted_creator is None:
        raise QrCreatorUnavailableError(
            "QR creator is unavailable."
        )
    return persisted_creator


def _create_qr(
    db: Session,
    evidence: Evidence,
    creator: User,
    expires_at: datetime | None,
    replace_active: bool,
) -> GeneratedEvidenceQr:
    evidence_id = evidence.evidence_id
    persisted_evidence = _load_evidence(db, evidence_id)
    persisted_creator = _validate_creator(db, creator)
    now = datetime.now(timezone.utc)
    if expires_at is not None and expires_at <= now:
        raise InvalidQrExpiryError("QR expiry must be in the future.")
    active_qrs = _load_active_qrs(db, evidence_id)

    live_active_qrs = [
        qr_record
        for qr_record in active_qrs
        if _effective_status(qr_record, now) == "Active"
    ]
    if live_active_qrs and not replace_active:
        raise ActiveQrAlreadyExistsError(
            "Evidence already has an active QR code."
        )

    for _attempt in range(TOKEN_COLLISION_ATTEMPTS):
        token = generate_qr_token()
        token_hash = hash_qr_token(token)

        if (
            db.query(EvidenceQrCode.qr_id)
            .filter(EvidenceQrCode.token_hash == token_hash)
            .first()
            is not None
        ):
            continue

        qr_url = build_qr_url(token)
        png_bytes = generate_qr_png(qr_url)

        qr_record = EvidenceQrCode(
            evidence_id=persisted_evidence.evidence_id,
            token_hash=token_hash,
            created_by=persisted_creator.email,
            created_at=now,
            expires_at=expires_at,
            status="Active",
        )

        try:
            with db.begin_nested():
                for existing in active_qrs:
                    if _effective_status(existing, now) == "Expired":
                        existing.status = "Expired"
                    elif replace_active:
                        existing.status = "Revoked"
                        existing.revoked_at = now

                db.add(qr_record)
                db.flush()
        except IntegrityError:
            hash_collision = (
                db.query(EvidenceQrCode.qr_id)
                .filter(EvidenceQrCode.token_hash == token_hash)
                .first()
                is not None
            )
            if hash_collision:
                continue

            active_after_conflict = _load_active_qrs(db, evidence_id)
            if any(
                _effective_status(record, datetime.now(timezone.utc))
                == "Active"
                for record in active_after_conflict
            ):
                raise ActiveQrAlreadyExistsError(
                    "Evidence already has an active QR code."
                ) from None

            db.rollback()
            raise QrPersistenceError(
                "QR record could not be persisted."
            ) from None
        except SQLAlchemyError:
            db.rollback()
            raise QrPersistenceError(
                "QR record could not be persisted."
            ) from None

        return GeneratedEvidenceQr(
            status=_status_response(qr_record, now),
            qr_url=qr_url,
            png_bytes=png_bytes,
        )

    raise QrTokenCollisionError(
        "A unique QR token could not be generated."
    )


def generate_evidence_qr(
    db: Session,
    evidence: Evidence,
    creator: User,
    *,
    expires_at: datetime | None = None,
) -> GeneratedEvidenceQr:
    """Create the first active QR; the request owner commits the session."""
    try:
        normalized_expiry = _validate_expiry(expires_at)
        return _create_qr(
            db=db,
            evidence=evidence,
            creator=creator,
            expires_at=normalized_expiry,
            replace_active=False,
        )
    except (
        EvidenceQrServiceError,
        QrConfigurationError,
        QrTokenGenerationError,
        QrTokenFormatError,
    ):
        db.rollback()
        raise
    except SQLAlchemyError:
        db.rollback()
        raise QrPersistenceError(
            "QR record could not be persisted."
        ) from None


def get_evidence_qr_status(
    db: Session,
    evidence_id: str,
) -> EvidenceQrStatus:
    _load_evidence(db, evidence_id, for_update=False)
    qr_record = (
        db.query(EvidenceQrCode)
        .filter(EvidenceQrCode.evidence_id == evidence_id)
        .order_by(
            EvidenceQrCode.created_at.desc(),
            EvidenceQrCode.qr_id.desc(),
        )
        .first()
    )
    if qr_record is None:
        raise QrRecordNotFoundError(
            "Evidence has no QR record."
        )
    return _status_response(qr_record)


def revoke_evidence_qr(
    db: Session,
    evidence_id: str,
    *,
    qr_id: str | None = None,
) -> EvidenceQrStatus:
    try:
        _load_evidence(db, evidence_id)
        query = db.query(EvidenceQrCode).filter(
            EvidenceQrCode.evidence_id == evidence_id
        )
        if qr_id is not None:
            query = query.filter(EvidenceQrCode.qr_id == qr_id)
        else:
            query = query.order_by(
                EvidenceQrCode.created_at.desc(),
                EvidenceQrCode.qr_id.desc(),
            )

        qr_record = query.with_for_update().first()
        if qr_record is None:
            raise QrRecordNotFoundError(
                "QR record was not found."
            )

        now = datetime.now(timezone.utc)
        effective_status = _effective_status(qr_record, now)
        if effective_status == "Revoked":
            return _status_response(qr_record, now)
        if effective_status == "Expired":
            new_status = "Expired"
        else:
            new_status = "Revoked"

        with db.begin_nested():
            qr_record.status = new_status
            if new_status == "Revoked":
                qr_record.revoked_at = now
            db.flush()
        return _status_response(qr_record, now)
    except EvidenceQrServiceError:
        db.rollback()
        raise
    except SQLAlchemyError:
        db.rollback()
        raise QrPersistenceError(
            "QR status could not be updated."
        ) from None


def regenerate_evidence_qr(
    db: Session,
    evidence: Evidence,
    creator: User,
    *,
    expires_at: datetime | None = None,
) -> GeneratedEvidenceQr:
    """Revoke any active QR and create a fresh one in the same savepoint."""
    try:
        normalized_expiry = _validate_expiry(expires_at)
        return _create_qr(
            db=db,
            evidence=evidence,
            creator=creator,
            expires_at=normalized_expiry,
            replace_active=True,
        )
    except (
        EvidenceQrServiceError,
        QrConfigurationError,
        QrTokenGenerationError,
        QrTokenFormatError,
    ):
        db.rollback()
        raise
    except SQLAlchemyError:
        db.rollback()
        raise QrPersistenceError(
            "QR record could not be persisted."
        ) from None
