import json
import logging
from datetime import datetime, timezone
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from database import get_db
from db_models import (
    AuditLog,
    Case,
    Evidence,
    EvidenceQrCode,
    EvidenceQrScanLog,
)
from dependencies import get_current_user
from qr_token_service import (
    QrConfigurationError,
    QrTokenFormatError,
    QrTokenGenerationError,
    hash_qr_token,
)
from rbac_service import (
    is_user_active,
    user_can_access_evidence,
    user_can_manage_evidence_qr,
    user_has_role_permission,
)
from evidence_qr_service import (
    ActiveQrAlreadyExistsError,
    EvidenceNotFoundError,
    InvalidQrExpiryError,
    QrPersistenceError,
    QrRecordNotFoundError,
    QrTokenCollisionError,
    generate_evidence_qr,
    get_evidence_qr_status,
    regenerate_evidence_qr,
    revoke_evidence_qr,
)


router = APIRouter(prefix="/evidence", tags=["Evidence QR"])
logger = logging.getLogger("sdems.qr_resolution")


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _record_qr_event(
    db: Session,
    *,
    request: Request,
    current_user: dict,
    qr_record: EvidenceQrCode | None,
    evidence: Evidence | None,
    access_result: str,
    denial_reason: str | None,
) -> bool:
    now = _utc_now()
    scan_context = {
        "endpoint": "evidence_qr_resolution",
        "client_ip": _client_ip(request),
    }
    try:
        db.add(
            EvidenceQrScanLog(
                qr_id=qr_record.qr_id if qr_record else None,
                evidence_id=evidence.evidence_id if evidence else None,
                scanned_by=current_user.get("email"),
                scanned_at=now,
                access_result=access_result,
                denial_reason=denial_reason if access_result == "Denied" else None,
                request_context=scan_context,
            )
        )
        audit_kwargs = {
            "evidence_id": evidence.evidence_id if evidence else None,
            "case_id": evidence.case_id if evidence else None,
            "actor_email": current_user.get("email"),
            "action": (
                    "QR_SCAN_ALLOWED"
                    if access_result == "Allowed"
                    else "QR_SCAN_DENIED"
            ),
            "details": json.dumps(
                    {
                        "reason": denial_reason,
                        "qr_id": qr_record.qr_id if qr_record else None,
                    },
                    sort_keys=True,
                    separators=(",", ":"),
            ),
            "ip_address": _client_ip(request),
            "created_at": now,
        }
        if db.get_bind().dialect.name == "sqlite":
            audit_kwargs["audit_id"] = (
                (uuid4().int >> 64) & ((1 << 63) - 1)
            )
        db.add(AuditLog(**audit_kwargs))
        db.flush()
        return True
    except SQLAlchemyError:
        db.rollback()
        logger.warning(
            "QR scan audit write failed",
            extra={"scan_result": access_result},
        )
        return False


def _deny(
    db: Session,
    *,
    request: Request,
    current_user: dict,
    qr_record: EvidenceQrCode | None,
    evidence: Evidence | None,
    reason: str,
    status_code: int = 404,
) -> None:
    audited = _record_qr_event(
        db,
        request=request,
        current_user=current_user,
        qr_record=qr_record,
        evidence=evidence,
        access_result="Denied",
        denial_reason=reason,
    )
    if audited:
        try:
            db.commit()
        except SQLAlchemyError:
            db.rollback()

    raise HTTPException(
        status_code=status_code,
        detail="Evidence or QR code not found",
    )


def _get_management_evidence(
    db: Session,
    evidence_id: str,
    current_user: dict,
) -> Evidence:
    evidence = (
        db.query(Evidence)
        .filter(Evidence.evidence_id == evidence_id)
        .first()
    )
    if evidence is None:
        raise HTTPException(status_code=404, detail="Evidence not found")

    if not user_can_manage_evidence_qr(
        db,
        current_user["email"],
        evidence,
    ):
        raise HTTPException(status_code=404, detail="Evidence not found")

    return evidence


def _record_management_audit(
    db: Session,
    *,
    request: Request,
    current_user: dict,
    evidence: Evidence,
    action: str,
    qr_id: str | None,
    status: str,
) -> None:
    audit_kwargs = {
        "evidence_id": evidence.evidence_id,
        "case_id": evidence.case_id,
        "actor_email": current_user["email"],
        "action": action,
        "details": json.dumps(
            {
                "qr_id": qr_id,
                "status": status,
            },
            sort_keys=True,
            separators=(",", ":"),
        ),
        "ip_address": _client_ip(request),
        "created_at": _utc_now(),
    }
    if db.get_bind().dialect.name == "sqlite":
        audit_kwargs["audit_id"] = (
            (uuid4().int >> 64) & ((1 << 63) - 1)
        )
    db.add(AuditLog(**audit_kwargs))
    db.flush()


def _status_payload(status) -> dict:
    return {
        "qr_id": status.qr_id,
        "evidence_id": status.evidence_id,
        "status": status.status,
        "created_at": status.created_at.isoformat(),
        "expires_at": (
            status.expires_at.isoformat()
            if status.expires_at is not None
            else None
        ),
        "revoked_at": (
            status.revoked_at.isoformat()
            if status.revoked_at is not None
            else None
        ),
    }


@router.get("/{evidence_id}/qr/status")
def qr_status(
    evidence_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    evidence = _get_management_evidence(
        db,
        evidence_id,
        current_user,
    )
    try:
        status = get_evidence_qr_status(db, evidence.evidence_id)
    except QrRecordNotFoundError:
        raise HTTPException(
            status_code=404,
            detail="No QR code exists for this evidence",
        )
    return _status_payload(status)


@router.post("/{evidence_id}/qr/generate")
def generate_qr(
    evidence_id: str,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    evidence = _get_management_evidence(
        db,
        evidence_id,
        current_user,
    )
    try:
        result = generate_evidence_qr(db, evidence, _get_user(db, current_user))
        _record_management_audit(
            db,
            request=request,
            current_user=current_user,
            evidence=evidence,
            action="QR_GENERATED",
            qr_id=result.status.qr_id,
            status=result.status.status,
        )
        db.commit()
    except ActiveQrAlreadyExistsError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="An active QR code already exists",
        )
    except (
        EvidenceNotFoundError,
        QrRecordNotFoundError,
    ):
        db.rollback()
        raise HTTPException(status_code=404, detail="Evidence not found")
    except (
        InvalidQrExpiryError,
        QrTokenCollisionError,
        QrPersistenceError,
        QrConfigurationError,
        QrTokenGenerationError,
    ):
        db.rollback()
        raise HTTPException(
            status_code=503,
            detail="QR code could not be generated",
        )
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=503,
            detail="QR code could not be generated",
        )

    filename = f"{evidence.evidence_id}-qr.png"
    return Response(
        content=result.png_bytes,
        media_type="image/png",
        headers={
            "Content-Disposition": f'inline; filename="{filename}"',
            "Cache-Control": "no-store",
            "X-QR-ID": result.status.qr_id,
            "X-QR-Status": result.status.status,
        },
    )


@router.post("/{evidence_id}/qr/regenerate")
def regenerate_qr(
    evidence_id: str,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    evidence = _get_management_evidence(
        db,
        evidence_id,
        current_user,
    )
    try:
        result = regenerate_evidence_qr(
            db,
            evidence,
            _get_user(db, current_user),
        )
        _record_management_audit(
            db,
            request=request,
            current_user=current_user,
            evidence=evidence,
            action="QR_REGENERATED",
            qr_id=result.status.qr_id,
            status=result.status.status,
        )
        db.commit()
    except EvidenceNotFoundError:
        db.rollback()
        raise HTTPException(status_code=404, detail="Evidence not found")
    except (
        InvalidQrExpiryError,
        QrTokenCollisionError,
        QrPersistenceError,
        QrConfigurationError,
        QrTokenGenerationError,
    ):
        db.rollback()
        raise HTTPException(
            status_code=503,
            detail="QR code could not be regenerated",
        )
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=503,
            detail="QR code could not be regenerated",
        )

    filename = f"{evidence.evidence_id}-qr.png"
    return Response(
        content=result.png_bytes,
        media_type="image/png",
        headers={
            "Content-Disposition": f'inline; filename="{filename}"',
            "Cache-Control": "no-store",
            "X-QR-ID": result.status.qr_id,
            "X-QR-Status": result.status.status,
        },
    )


@router.post("/{evidence_id}/qr/revoke")
def revoke_qr(
    evidence_id: str,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    evidence = _get_management_evidence(
        db,
        evidence_id,
        current_user,
    )
    try:
        status = revoke_evidence_qr(db, evidence.evidence_id)
        _record_management_audit(
            db,
            request=request,
            current_user=current_user,
            evidence=evidence,
            action="QR_REVOKED",
            qr_id=status.qr_id,
            status=status.status,
        )
        db.commit()
    except QrRecordNotFoundError:
        db.rollback()
        raise HTTPException(
            status_code=404,
            detail="No QR code exists for this evidence",
        )
    except (QrPersistenceError, SQLAlchemyError):
        db.rollback()
        raise HTTPException(
            status_code=503,
            detail="QR code could not be revoked",
        )

    return _status_payload(status)


def _get_user(db: Session, current_user: dict):
    from db_models import User

    return db.query(User).filter(
        User.email == current_user["email"],
        User.is_active.is_(True),
    ).one_or_none()


@router.get("/qr/{token}")
def resolve_evidence_qr(
    token: str,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    email = current_user["email"]

    if not is_user_active(db, email):
        raise HTTPException(
            status_code=401,
            detail="Authentication required",
        )

    try:
        token_hash = hash_qr_token(token)
    except QrTokenFormatError:
        _deny(
            db,
            request=request,
            current_user=current_user,
            qr_record=None,
            evidence=None,
            reason="invalid_token_format",
        )

    qr_record = (
        db.query(EvidenceQrCode)
        .filter(EvidenceQrCode.token_hash == token_hash)
        .one_or_none()
    )
    if qr_record is None:
        _deny(
            db,
            request=request,
            current_user=current_user,
            qr_record=None,
            evidence=None,
            reason="invalid_token",
        )

    if qr_record.status == "Revoked":
        evidence = (
            db.query(Evidence)
            .filter(Evidence.evidence_id == qr_record.evidence_id)
            .first()
        )
        _deny(
            db,
            request=request,
            current_user=current_user,
            qr_record=qr_record,
            evidence=evidence,
            reason="revoked_qr",
        )

    now = datetime.now(timezone.utc)
    if (
        qr_record.status == "Expired"
        or (
            qr_record.status == "Active"
            and qr_record.expires_at is not None
            and qr_record.expires_at <= now
        )
    ):
        evidence = (
            db.query(Evidence)
            .filter(Evidence.evidence_id == qr_record.evidence_id)
            .first()
        )
        _deny(
            db,
            request=request,
            current_user=current_user,
            qr_record=qr_record,
            evidence=evidence,
            reason="expired_qr",
        )

    evidence = (
        db.query(Evidence)
        .filter(Evidence.evidence_id == qr_record.evidence_id)
        .first()
    )
    if evidence is None:
        _deny(
            db,
            request=request,
            current_user=current_user,
            qr_record=qr_record,
            evidence=None,
            reason="missing_evidence",
        )

    case = db.query(Case).filter(Case.case_id == evidence.case_id).first()
    if case is None:
        _deny(
            db,
            request=request,
            current_user=current_user,
            qr_record=qr_record,
            evidence=evidence,
            reason="missing_case",
        )

    if not user_can_access_evidence(
        db,
        email,
        "evidence.view",
        evidence,
    ):
        _deny(
            db,
            request=request,
            current_user=current_user,
            qr_record=qr_record,
            evidence=evidence,
            reason="permission_or_scope_denied",
        )

    can_download = user_can_access_evidence(
        db,
        email,
        "evidence.download",
        evidence,
    )
    can_verify = user_can_access_evidence(
        db,
        email,
        "evidence.verify",
        evidence,
    )
    can_view_custody = (
        user_has_role_permission(db, email, "custody.view")
        and user_can_access_evidence(
            db,
            email,
            "custody.view",
            evidence,
        )
    )

    collection = evidence.collection_metadata
    response = {
        "evidence_id": evidence.evidence_id,
        "name": evidence.original_filename,
        "file_type": evidence.file_type,
        "file_size": evidence.file_size,
        "case": {
            "case_id": case.case_id,
            "case_title": case.case_title,
            "status": case.status,
        },
        "qr_status": "Active",
        "integrity_status": "NOT_VERIFIED",
        "encryption_status": "ENCRYPTED",
        "permitted_actions": {
            "download": can_download,
            "verify": can_verify,
            "custody_history": can_view_custody,
        },
    }

    if collection is not None:
        collected_at = collection.collected_at
        if collected_at is not None:
            if collected_at.tzinfo is None:
                collected_at = collected_at.replace(tzinfo=timezone.utc)
            response["collected_at"] = (
                collected_at.astimezone(timezone.utc).isoformat()
            )
        if collection.location_description:
            response["location_description"] = collection.location_description

        if can_verify:
            response["location"] = {
                "latitude": (
                    float(collection.latitude)
                    if collection.latitude is not None
                    else None
                ),
                "longitude": (
                    float(collection.longitude)
                    if collection.longitude is not None
                    else None
                ),
                "accuracy_metres": (
                    float(collection.location_accuracy)
                    if collection.location_accuracy is not None
                    else None
                ),
                "source": collection.location_source,
            }
            response["sha256_hash"] = evidence.sha256_hash

    audited = _record_qr_event(
        db,
        request=request,
        current_user=current_user,
        qr_record=qr_record,
        evidence=evidence,
        access_result="Allowed",
        denial_reason=None,
    )
    if not audited:
        raise HTTPException(
            status_code=503,
            detail="QR access audit service unavailable",
        )

    try:
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=503,
            detail="QR access audit service unavailable",
        )

    return response
