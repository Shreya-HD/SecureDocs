import hashlib
import json
import logging
from datetime import datetime, timezone
from uuid import uuid4

from cryptography.exceptions import InvalidTag
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from database import get_db
from db_models import (
    AuditLog,
    DocumentSignature,
    Evidence,
    EvidenceVersion,
)
from dependencies import get_current_user
from document_signature_service import (
    SIGNATURE_ALGORITHM,
    SignatureConfigurationError,
    create_document_signature,
    get_document_signature_key,
    verify_document_signature,
)
from evidence_encryption_service import read_evidence_plaintext
from evidence_routes import require_evidence_content_available
from evidence_storage_service import (
    StorageProviderUnavailable,
    resolve_evidence_path,
    resolve_storage_target,
)
from rbac_service import (
    has_active_temporary_grant,
    get_user_role_slugs,
    user_can_access_evidence,
    user_has_role_permission,
)
from rbac_models import Permission, Role, RolePermission


logger = logging.getLogger("sdems.document_signatures")
router = APIRouter(prefix="/evidence", tags=["Document Signatures"])


class DocumentSignatureRequest(BaseModel):
    approval_note: str | None = Field(default=None, max_length=2000)
    purpose: str | None = Field(default=None, max_length=160)
    version_id: str | None = Field(default=None, min_length=36, max_length=36)


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def _audit(
    db: Session,
    evidence: Evidence,
    actor_email: str,
    action: str,
    details: dict,
    request: Request,
) -> None:
    db.add(
        AuditLog(
            evidence_id=evidence.evidence_id,
            case_id=evidence.case_id,
            actor_email=actor_email,
            action=action,
            details=json.dumps(
                details,
                sort_keys=True,
                separators=(",", ":"),
            ),
            ip_address=_client_ip(request),
            created_at=datetime.now(timezone.utc),
        )
    )


def _record_sign_failure(
    db: Session,
    evidence: Evidence,
    actor_email: str,
    reason: str,
    request: Request,
) -> None:
    _audit(
        db,
        evidence,
        actor_email,
        "DOCUMENT_SIGNATURE_FAILED",
        {"reason": reason},
        request,
    )
    db.commit()


def _get_evidence(db: Session, evidence_id: str) -> Evidence:
    evidence = (
        db.query(Evidence)
        .filter(Evidence.evidence_id == evidence_id)
        .first()
    )
    if not evidence:
        raise HTTPException(status_code=404, detail="Evidence not found")
    return evidence


def _require_evidence_access(
    db: Session,
    evidence: Evidence,
    user_email: str,
    permission: str,
) -> None:
    if not user_can_access_evidence(
        db,
        user_email,
        permission,
        evidence,
    ):
        raise HTTPException(status_code=404, detail="Evidence not found")


def _has_role_or_scoped_grant(
    db: Session,
    evidence: Evidence,
    user_email: str,
    permission: str,
) -> bool:
    if user_has_role_permission(db, user_email, permission):
        return True
    return has_active_temporary_grant(
        db,
        user_email,
        permission,
        "evidence",
        evidence.evidence_id,
    ) or has_active_temporary_grant(
        db,
        user_email,
        permission,
        "case",
        evidence.case_id,
    )


def _get_version(
    db: Session,
    evidence: Evidence,
    version_id: str | None,
) -> EvidenceVersion | None:
    if version_id is None:
        return None
    version = (
        db.query(EvidenceVersion)
        .filter(
            EvidenceVersion.version_id == version_id,
            EvidenceVersion.evidence_id == evidence.evidence_id,
        )
        .first()
    )
    if not version:
        raise HTTPException(status_code=404, detail="Evidence version not found")
    return version


def _stored_sha256(
    evidence: Evidence,
    version: EvidenceVersion | None,
) -> str:
    return version.sha256_hash if version else evidence.sha256_hash


def _read_document(
    db: Session,
    evidence: Evidence,
    version: EvidenceVersion | None,
) -> bytes:
    if version:
        path = resolve_storage_target(
            version.storage_provider,
            version.storage_key,
            version.legacy_path,
        )
    else:
        path = resolve_evidence_path(evidence, db)
    return read_evidence_plaintext(path)


def _signature_response(signature: DocumentSignature) -> dict:
    return {
        "signature_id": signature.signature_id,
        "evidence_id": signature.evidence_id,
        "version_id": signature.version_id,
        "signer_user_id": signature.signer_user_id,
        "signer_email": signature.signer_email,
        "signer_role": signature.signer_role,
        "approval_note": signature.approval_note,
        "purpose": signature.purpose,
        "document_sha256": signature.document_sha256,
        "signature_algorithm": signature.signature_algorithm,
        "signature_value": signature.signature_value,
        "is_valid": signature.is_valid,
        "verification_status": (
            "UNVERIFIED"
            if signature.is_valid is None
            else "VALID"
            if signature.is_valid
            else "INVALID"
        ),
        "last_verified_at": signature.last_verified_at,
        "signed_at": signature.signed_at,
    }


def _signer_role(db: Session, user_email: str) -> str:
    roles = get_user_role_slugs(db, user_email)
    if not roles:
        return ""
    permission = (
        db.query(Permission)
        .filter(Permission.permission_key == "evidence.sign")
        .first()
    )
    if not permission:
        return ""
    for role_slug in roles:
        role = (
            db.query(Role)
            .join(RolePermission, RolePermission.role_id == Role.role_id)
            .filter(
                Role.slug == role_slug,
                RolePermission.permission_id == permission.permission_id,
            )
            .first()
        )
        if role:
            return role.slug
    return roles[0]


@router.post("/{evidence_id}/signatures", status_code=201)
def sign_evidence(
    evidence_id: str,
    payload: DocumentSignatureRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    evidence = _get_evidence(db, evidence_id)
    email = current_user["email"]

    if not _has_role_or_scoped_grant(db, evidence, email, "evidence.sign"):
        _record_sign_failure(db, evidence, email, "permission_denied", request)
        raise HTTPException(
            status_code=403,
            detail="Permission required: evidence.sign",
        )
    if not user_can_access_evidence(db, email, "evidence.sign", evidence):
        _record_sign_failure(db, evidence, email, "scope_denied", request)
        raise HTTPException(status_code=404, detail="Evidence not found")

    require_evidence_content_available(evidence)
    version = _get_version(db, evidence, payload.version_id)
    try:
        plaintext = _read_document(db, evidence, version)
    except StorageProviderUnavailable as error:
        _record_sign_failure(
            db, evidence, email, "storage_unavailable", request
        )
        raise HTTPException(
            status_code=501,
            detail="This evidence storage provider is not configured.",
        ) from error
    except (HTTPException, InvalidTag, ValueError, OSError) as error:
        _record_sign_failure(
            db, evidence, email, "document_unavailable_or_invalid", request
        )
        if isinstance(error, HTTPException):
            raise
        raise HTTPException(
            status_code=409,
            detail="Evidence integrity verification failed.",
        ) from error

    document_sha256 = hashlib.sha256(plaintext).hexdigest()
    if document_sha256 != _stored_sha256(evidence, version):
        _record_sign_failure(
            db, evidence, email, "document_integrity_mismatch", request
        )
        raise HTTPException(
            status_code=409,
            detail="Evidence integrity verification failed.",
        )

    try:
        key = get_document_signature_key()
    except SignatureConfigurationError as error:
        _record_sign_failure(
            db, evidence, email, "signing_configuration_unavailable", request
        )
        raise HTTPException(
            status_code=503,
            detail="Document signing is not configured.",
        ) from error

    role_slug = _signer_role(db, email)
    if not role_slug:
        _record_sign_failure(db, evidence, email, "permission_denied", request)
        raise HTTPException(
            status_code=403,
            detail="Permission required: evidence.sign",
        )

    signature = DocumentSignature(
        signature_id=str(uuid4()),
        evidence_id=evidence.evidence_id,
        version_id=version.version_id if version else None,
        signer_user_id=email,
        signer_email=email,
        signer_role=role_slug,
        approval_note=(payload.approval_note or "").strip() or None,
        purpose=(payload.purpose or "").strip() or None,
        document_sha256=document_sha256,
        signature_algorithm=SIGNATURE_ALGORITHM,
        signature_value="",
        signed_at=datetime.now(timezone.utc),
    )
    signature.signature_value = create_document_signature(signature, key)
    db.add(signature)
    _audit(
        db,
        evidence,
        email,
        "DOCUMENT_SIGNED",
        {
            "signature_id": signature.signature_id,
            "version_id": signature.version_id,
            "document_sha256": document_sha256,
            "purpose": signature.purpose,
        },
        request,
    )
    db.commit()
    db.refresh(signature)
    return {"signature": _signature_response(signature)}


@router.get("/{evidence_id}/signatures")
def list_evidence_signatures(
    evidence_id: str,
    version_id: str | None = Query(default=None, min_length=36, max_length=36),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    evidence = _get_evidence(db, evidence_id)
    email = current_user["email"]
    if not _has_role_or_scoped_grant(db, evidence, email, "evidence.view"):
        raise HTTPException(
            status_code=403,
            detail="Permission required: evidence.view",
        )
    _require_evidence_access(db, evidence, email, "evidence.view")
    _get_version(db, evidence, version_id)

    query = db.query(DocumentSignature).filter(
        DocumentSignature.evidence_id == evidence.evidence_id
    )
    if version_id is not None:
        query = query.filter(DocumentSignature.version_id == version_id)
    signatures = query.order_by(DocumentSignature.signed_at.desc()).all()
    return {
        "evidence_id": evidence.evidence_id,
        "signatures": [_signature_response(item) for item in signatures],
    }


@router.post("/{evidence_id}/signatures/{signature_id}/verify")
def verify_evidence_signature(
    evidence_id: str,
    signature_id: str,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    evidence = _get_evidence(db, evidence_id)
    email = current_user["email"]
    if not _has_role_or_scoped_grant(
        db, evidence, email, "evidence.verify"
    ):
        raise HTTPException(
            status_code=403,
            detail="Permission required: evidence.verify",
        )
    _require_evidence_access(db, evidence, email, "evidence.verify")

    signature = (
        db.query(DocumentSignature)
        .filter(
            DocumentSignature.signature_id == signature_id,
            DocumentSignature.evidence_id == evidence.evidence_id,
        )
        .first()
    )
    if not signature:
        raise HTTPException(status_code=404, detail="Signature not found")
    version = _get_version(db, evidence, signature.version_id)
    try:
        key = get_document_signature_key()
    except SignatureConfigurationError as error:
        raise HTTPException(
            status_code=503,
            detail="Document signature verification is not configured.",
        ) from error

    calculated_hash = None
    content_matches = False
    if evidence.status not in {"Disposal Pending", "Disposed"}:
        try:
            plaintext = _read_document(db, evidence, version)
        except StorageProviderUnavailable as error:
            raise HTTPException(
                status_code=501,
                detail="This evidence storage provider is not configured.",
            ) from error
        except (HTTPException, InvalidTag, ValueError, OSError):
            content_matches = False
        else:
            calculated_hash = hashlib.sha256(plaintext).hexdigest()
            content_matches = (
                calculated_hash == _stored_sha256(evidence, version)
            )

    stored_hash_matches = (
        signature.document_sha256 == _stored_sha256(evidence, version)
    )
    signature_matches = verify_document_signature(signature, key)
    is_valid = bool(
        content_matches
        and stored_hash_matches
        and signature_matches
    )
    now = datetime.now(timezone.utc)
    signature.is_valid = is_valid
    signature.last_verified_at = now
    _audit(
        db,
        evidence,
        email,
        "DOCUMENT_SIGNATURE_VERIFIED",
        {
            "signature_id": signature.signature_id,
            "result": "valid" if is_valid else "invalid",
            "document_integrity": (
                "verified" if content_matches else "failed"
            ),
        },
        request,
    )
    db.commit()

    return {
        "signature_id": signature.signature_id,
        "is_valid": is_valid,
        "verification_status": "VALID" if is_valid else "INVALID",
        "document_integrity": (
            "VERIFIED" if content_matches else "TAMPERED_OR_UNAVAILABLE"
        ),
        "signature_authentic": signature_matches,
        "signed_hash_matches_current": stored_hash_matches,
        "signed_sha256": signature.document_sha256,
        "current_stored_sha256": _stored_sha256(evidence, version),
        "calculated_sha256": calculated_hash,
        "message": (
            "Document signature and content verified."
            if is_valid
            else "Signature verification failed; the signed content or "
            "signature record may have changed."
        ),
    }
