
import hashlib
import hmac
import mimetypes
from datetime import date, datetime, time, timedelta, timezone

from pydantic import BaseModel
from cryptography.exceptions import InvalidTag

from pathlib import Path
from typing import Literal
from uuid import uuid4
from urllib.parse import quote

from fastapi import (
    APIRouter,
    UploadFile,
    File,
    Form,
    Depends,
    HTTPException,
    Query,
    Request,
)
from sqlalchemy import or_

from fastapi.responses import Response
from sqlalchemy.orm import Session

from database import get_db
from db_models import (
    Case,
    AuditLog,
    Evidence,
    EvidenceStorageReference,
    EvidenceVersion,
)
from dependencies import get_current_user

from rbac_service import (
    user_has_role_permission,
    user_can_access_case,
    user_can_access_evidence,
)

from evidence_storage_service import (
    STORAGE_DIR,
    StorageProviderUnavailable,
    new_local_storage_reference,
    new_storage_key,
    resolve_evidence_path,
    resolve_storage_target,
    store_local_upload,
)

from evidence_encryption_service import read_evidence_plaintext
from case_lifecycle_service import require_case_accepts_evidence


router = APIRouter(
    prefix="/evidence",
    tags=["Evidence Management"],
)


# =======================================
# CONFIGURATION
# =======================================

MAX_FILE_SIZE = 50 * 1024 * 1024  # 50 MB

ALLOWED_EXTENSIONS = {
    ".pdf", ".jpg", ".jpeg", ".png", ".webp",
    ".gif", ".mp4", ".mov", ".avi",
    ".doc", ".docx", ".txt", ".log", ".json",
    ".xlsx", ".csv", ".zip",
}

PREVIEW_CONTENT_TYPES = {
    ".pdf": "application/pdf",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
    ".txt": "text/plain; charset=utf-8",
    ".log": "text/plain; charset=utf-8",
    ".csv": "text/csv; charset=utf-8",
    ".json": "application/json",
}


class EvidenceRetentionUpdate(BaseModel):
    legal_hold: bool | None = None
    retention_until: datetime | None = None


class EvidenceDispositionRequest(BaseModel):
    action: Literal["archive", "dispose"]


# =======================================
# AUDIT LOGGING
# =======================================

def create_audit_log(
    db,
    current_user,
    action,
    details=None,
    evidence_id=None,
    case_id=None,
    ip_address=None,
):
    audit = AuditLog(
        evidence_id=evidence_id,
        case_id=case_id,
        actor_email=current_user["email"],
        action=action,
        details=details,
        ip_address=ip_address,
        created_at=datetime.now(timezone.utc),
    )

    db.add(audit)


def get_client_ip(request: Request):
    if request.client:
        return request.client.host

    return None


def require_evidence_permission(current_user, permission, db):
    """
    Check whether the user has the required RBAC role permission.

    Resource-specific access is checked separately.
    """

    if not user_has_role_permission(
        db,
        current_user["email"],
        permission,
    ):
        raise HTTPException(
            status_code=403,
            detail="You are not allowed to perform this evidence operation",
        )


def evidence_retention_state(evidence):
    now = datetime.now(timezone.utc)
    retention_until = evidence.retention_until
    if retention_until and retention_until.tzinfo is None:
        retention_until = retention_until.replace(tzinfo=timezone.utc)
    return {
        "legal_hold": bool(evidence.legal_hold),
        "retention_until": evidence.retention_until,
        "retention_active": bool(retention_until and retention_until > now),
        "retention_expired": bool(retention_until and retention_until <= now),
    }


def require_evidence_mutable(evidence):
    if evidence.status in {"Archived", "Disposal Pending", "Disposed"}:
        raise HTTPException(
            status_code=423,
            detail=f"Evidence cannot be modified while it is {evidence.status.lower()}.",
        )

    state = evidence_retention_state(evidence)
    if state["legal_hold"]:
        raise HTTPException(
            status_code=423,
            detail="Evidence is under active legal hold and cannot be modified.",
        )
    if state["retention_active"]:
        raise HTTPException(
            status_code=423,
            detail="Evidence is under active retention and cannot be modified.",
        )


def require_evidence_content_available(evidence):
    if evidence.status in {"Disposal Pending", "Disposed"}:
        raise HTTPException(
            status_code=410,
            detail="Evidence content has been disposed or is being disposed.",
        )


def get_disposal_targets(db, evidence):
    targets = []
    reference = db.get(EvidenceStorageReference, evidence.evidence_id)
    if reference:
        targets.append(
            resolve_storage_target(
                reference.storage_provider,
                reference.storage_key,
                reference.legacy_path,
            )
        )
    elif evidence.file_path:
        targets.append(
            resolve_storage_target(
                "local",
                "",
                evidence.file_path,
            )
        )
    else:
        raise HTTPException(
            status_code=404,
            detail="Stored evidence file reference is missing.",
        )

    versions = (
        db.query(EvidenceVersion)
        .filter(EvidenceVersion.evidence_id == evidence.evidence_id)
        .all()
    )
    for version in versions:
        targets.append(
            resolve_storage_target(
                version.storage_provider,
                version.storage_key,
                version.legacy_path,
            )
        )
    return list(dict.fromkeys(targets))


# =======================================
# ACCESS CONTROL
# =======================================

def check_case_access(case, current_user, db, permission_key):
    """
    Check permission and scope for a case using the RBAC service.
    """

    return user_can_access_case(
        db,
        current_user["email"],
        permission_key,
        case,
    )


def check_evidence_access(
    evidence,
    current_user,
    db,
    permission_key,
):
    """
    Check access to one exact evidence record.

    The RBAC service evaluates:
    - Active user status.
    - Required permission.
    - Parent case scope.
    - Exact temporary evidence grants.
    """

    case = db.query(Case).filter(
        Case.case_id == evidence.case_id
    ).first()

    if not case:
        raise HTTPException(
            status_code=404,
            detail="Associated case not found",
        )

    if not user_can_access_evidence(
        db,
        current_user["email"],
        permission_key,
        evidence,
    ):
        raise HTTPException(
            status_code=404,
            detail="Evidence not found",
        )

    return case


# =======================================
# SHA-256 INTEGRITY VERIFICATION
# =======================================

def calculate_sha256(plaintext: bytes) -> str:
    return hashlib.sha256(plaintext).hexdigest()


def read_verified_plaintext(
    evidence,
    file_path,
    db,
    current_user,
    request,
):
    try:
        plaintext = read_evidence_plaintext(file_path)

    except (InvalidTag, ValueError) as error:
        create_audit_log(
            db=db,
            current_user=current_user,
            action="INTEGRITY_FAILED",
            details="Evidence could not be authenticated or decrypted",
            evidence_id=evidence.evidence_id,
            case_id=evidence.case_id,
            ip_address=get_client_ip(request),
        )

        db.commit()

        raise HTTPException(
            status_code=409,
            detail="Evidence integrity verification failed",
        ) from error

    except RuntimeError as error:
        raise HTTPException(
            status_code=503,
            detail="Evidence decryption is unavailable",
        ) from error

    calculated_hash = calculate_sha256(plaintext)

    if not hmac.compare_digest(
        calculated_hash,
        evidence.sha256_hash,
    ):
        create_audit_log(
            db=db,
            current_user=current_user,
            action="INTEGRITY_FAILED",
            details="SHA-256 hash of original evidence did not match",
            evidence_id=evidence.evidence_id,
            case_id=evidence.case_id,
            ip_address=get_client_ip(request),
        )

        db.commit()

        raise HTTPException(
            status_code=409,
            detail="Evidence integrity verification failed",
        )

    return plaintext, calculated_hash


# =======================================
# UPLOAD EVIDENCE
# =======================================

@router.post("/upload")
async def upload_evidence(
    request: Request,
    case_id: str = Form(...),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    require_evidence_permission(
        current_user,
        "evidence.upload",
        db,
    )

    case = (
        db.query(Case)
        .filter(Case.case_id == case_id)
        .with_for_update()
        .first()
    )

    if not case:
        raise HTTPException(
            status_code=404,
            detail="Case not found",
        )

    if not check_case_access(
        case,
        current_user,
        db,
        "evidence.upload",
    ):
        raise HTTPException(
            status_code=403,
            detail="You do not have access to this case",
        )

    require_case_accepts_evidence(case)

    if not file.filename:
        raise HTTPException(
            status_code=400,
            detail="Filename is missing",
        )

    original_filename = Path(
        file.filename.replace("\\", "/")
    ).name

    extension = Path(original_filename).suffix.lower()

    if extension not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail="File type is not supported",
        )

    STORAGE_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    stored_filename = new_storage_key(original_filename)
    file_path = STORAGE_DIR / stored_filename

    file_created = False
    database_committed = False

    try:
        STORAGE_DIR.mkdir(
            parents=True,
            exist_ok=True,
        )

        total_size, file_hash = await store_local_upload(
            file,
            file_path,
            MAX_FILE_SIZE,
        )

        file_created = True

        file_type = (
            file.content_type
            or mimetypes.guess_type(original_filename)[0]
            or "application/octet-stream"
        )

        evidence_id = "EVD-" + uuid4().hex[:12].upper()

        evidence = Evidence(
            evidence_id=evidence_id,
            case_id=case_id,
            original_filename=original_filename,
            stored_filename=stored_filename,
            file_path=None,
            file_type=file_type,
            file_size=total_size,
            sha256_hash=file_hash,
            uploaded_by=current_user["email"],
            status="Pending",
            uploaded_at=datetime.now(timezone.utc),
        )

        db.add(evidence)

        db.add(
            new_local_storage_reference(
                evidence_id=evidence_id,
                storage_key=stored_filename,
            )
        )

        # Insert evidence before creating its audit record.
        db.flush()

        create_audit_log(
            db=db,
            current_user=current_user,
            action="EVIDENCE_UPLOADED",
            details=f"Uploaded file: {original_filename}",
            evidence_id=evidence_id,
            case_id=case_id,
            ip_address=get_client_ip(request),
        )

        db.commit()
        database_committed = True

        db.refresh(evidence)

        return {
            "message": "Evidence uploaded successfully",
            "evidence_id": evidence.evidence_id,
            "case_id": evidence.case_id,
            "filename": evidence.original_filename,
            "file_size": evidence.file_size,
            "sha256_hash": evidence.sha256_hash,
            "status": evidence.status,
        }

    except Exception:
        db.rollback()

        if (
            file_created
            and not database_committed
            and file_path.exists()
        ):
            file_path.unlink()

        raise

    finally:
        await file.close()


# =======================================
# LIST EVIDENCE
# =======================================

@router.get("/")
def list_evidence(
    search: str | None = Query(default=None, max_length=200),
    case_id: str | None = Query(default=None, max_length=20),
    department_id: str | None = Query(default=None, max_length=36),
    status: str | None = Query(default=None, max_length=30),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    """
    Return only evidence records the user can view.

    This includes:
    - Evidence accessible through normal case scope.
    - Evidence accessible through an exact temporary grant.

    Administrator and auditor roles do not automatically bypass scope.
    """

    if date_from and date_to and date_to < date_from:
        raise HTTPException(
            status_code=422,
            detail="date_to must be on or after date_from.",
        )

    query = db.query(Evidence).join(Case, Case.case_id == Evidence.case_id)

    if search and search.strip():
        term = f"%{search.strip()}%"
        query = query.filter(
            or_(
                Evidence.original_filename.ilike(term),
                Evidence.evidence_id.ilike(term),
                Evidence.case_id.ilike(term),
            )
        )
    if case_id:
        query = query.filter(Evidence.case_id == case_id.strip())
    if department_id:
        query = query.filter(Case.department_id == department_id.strip())
    if status:
        query = query.filter(Evidence.status.ilike(status.strip()))
    if date_from:
        query = query.filter(
            Evidence.uploaded_at
            >= datetime.combine(date_from, time.min, tzinfo=timezone.utc)
        )
    if date_to:
        query = query.filter(
            Evidence.uploaded_at
            < datetime.combine(
                date_to + timedelta(days=1),
                time.min,
                tzinfo=timezone.utc,
            )
        )

    all_records = query.order_by(Evidence.uploaded_at.desc()).all()

    accessible_records = []

    for item in all_records:
        if user_can_access_evidence(
            db,
            current_user["email"],
            "evidence.view",
            item,
        ):
            accessible_records.append(item)

    return {
        "total_evidence": len(accessible_records),
        "evidence": [
            {
                "evidence_id": item.evidence_id,
                "case_id": item.case_id,
                "original_filename": item.original_filename,
                "file_type": item.file_type,
                "file_size": item.file_size,
                "sha256_hash": item.sha256_hash,
                "uploaded_by": item.uploaded_by,
                "status": item.status,
                "uploaded_at": item.uploaded_at,
                **evidence_retention_state(item),
            }
            for item in accessible_records
        ],
    }


# =======================================
# AUDITED IN-BROWSER PREVIEW
# =======================================

@router.get("/{evidence_id}/preview")
def preview_evidence(
    evidence_id: str,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    evidence = (
        db.query(Evidence)
        .filter(Evidence.evidence_id == evidence_id)
        .first()
    )
    if not evidence:
        raise HTTPException(status_code=404, detail="Evidence not found")

    check_evidence_access(
        evidence,
        current_user,
        db,
        "evidence.view",
    )
    require_evidence_content_available(evidence)

    extension = Path(evidence.original_filename).suffix.lower()
    content_type = PREVIEW_CONTENT_TYPES.get(extension)
    if content_type is None:
        raise HTTPException(
            status_code=415,
            detail="Preview is not supported for this file format.",
        )

    try:
        file_path = resolve_evidence_path(evidence, db)
    except HTTPException as error:
        if error.status_code != 404:
            raise
        create_audit_log(
            db=db,
            current_user=current_user,
            action="FILE_MISSING",
            details="Preview failed because stored evidence is missing",
            evidence_id=evidence.evidence_id,
            case_id=evidence.case_id,
            ip_address=get_client_ip(request),
        )
        db.commit()
        raise HTTPException(
            status_code=404,
            detail="Stored evidence file is missing.",
        ) from error
    except StorageProviderUnavailable as error:
        raise HTTPException(
            status_code=501,
            detail="This evidence storage provider is not configured.",
        ) from error

    plaintext, _ = read_verified_plaintext(
        evidence,
        file_path,
        db,
        current_user,
        request,
    )
    create_audit_log(
        db=db,
        current_user=current_user,
        action="evidence.preview",
        details=f"Previewed evidence file: {evidence.original_filename}",
        evidence_id=evidence.evidence_id,
        case_id=evidence.case_id,
        ip_address=get_client_ip(request),
    )
    db.commit()

    return Response(
        content=plaintext,
        media_type=content_type,
        headers={
            "Content-Disposition": (
                "inline; filename*=UTF-8''"
                f"{quote(evidence.original_filename, safe='')}"
            ),
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
            "X-Frame-Options": "SAMEORIGIN",
        },
    )


# =======================================
# VERIFY EVIDENCE INTEGRITY
# =======================================

@router.get("/{evidence_id}/verify")
def verify_evidence(
    evidence_id: str,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    evidence = db.query(Evidence).filter(
        Evidence.evidence_id == evidence_id
    ).first()

    if not evidence:
        raise HTTPException(
            status_code=404,
            detail="Evidence not found",
        )

    check_evidence_access(
        evidence,
        current_user,
        db,
        "evidence.verify",
    )
    require_evidence_content_available(evidence)

    try:
        file_path = resolve_evidence_path(evidence, db)

    except HTTPException as error:
        if error.status_code != 404:
            raise

        create_audit_log(
            db=db,
            current_user=current_user,
            action="INTEGRITY_FAILED",
            details="Stored evidence file is missing",
            evidence_id=evidence.evidence_id,
            case_id=evidence.case_id,
            ip_address=get_client_ip(request),
        )

        db.commit()

        raise HTTPException(
            status_code=404,
            detail="Stored evidence file is missing",
        )

    except StorageProviderUnavailable as error:
        raise HTTPException(
            status_code=501,
            detail="This evidence storage provider is not configured",
        ) from error

    _, calculated_hash = read_verified_plaintext(
        evidence,
        file_path,
        db,
        current_user,
        request,
    )

    create_audit_log(
        db=db,
        current_user=current_user,
        action="INTEGRITY_VERIFIED",
        details="SHA-256 hash of original evidence matched successfully",
        evidence_id=evidence.evidence_id,
        case_id=evidence.case_id,
        ip_address=get_client_ip(request),
    )

    db.commit()

    return {
        "evidence_id": evidence.evidence_id,
        "filename": evidence.original_filename,
        "stored_sha256_hash": evidence.sha256_hash,
        "calculated_sha256_hash": calculated_hash,
        "integrity_status": "VERIFIED",
        "integrity_verified": True,
        "message": "Evidence integrity verified successfully",
    }


# =======================================
# VIEW EVIDENCE DETAILS
# =======================================

@router.get("/{evidence_id}")
def get_evidence(
    evidence_id: str,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    evidence = db.query(Evidence).filter(
        Evidence.evidence_id == evidence_id
    ).first()

    if not evidence:
        raise HTTPException(
            status_code=404,
            detail="Evidence not found",
        )

    check_evidence_access(
        evidence,
        current_user,
        db,
        "evidence.view",
    )

    create_audit_log(
        db=db,
        current_user=current_user,
        action="EVIDENCE_VIEWED",
        details="Viewed evidence details",
        evidence_id=evidence.evidence_id,
        case_id=evidence.case_id,
        ip_address=get_client_ip(request),
    )

    db.commit()

    return {
        "evidence_id": evidence.evidence_id,
        "case_id": evidence.case_id,
        "original_filename": evidence.original_filename,
        "file_type": evidence.file_type,
        "file_size": evidence.file_size,
        "sha256_hash": evidence.sha256_hash,
        "uploaded_by": evidence.uploaded_by,
        "status": evidence.status,
        "uploaded_at": evidence.uploaded_at,
        **evidence_retention_state(evidence),
    }


@router.patch("/{evidence_id}/retention")
def update_evidence_retention(
    evidence_id: str,
    payload: EvidenceRetentionUpdate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    require_evidence_permission(
        current_user,
        "evidence.manage_retention",
        db,
    )
    evidence = (
        db.query(Evidence)
        .filter(Evidence.evidence_id == evidence_id)
        .with_for_update()
        .first()
    )
    if not evidence:
        raise HTTPException(status_code=404, detail="Evidence not found")
    if evidence.status in {"Disposal Pending", "Disposed"}:
        raise HTTPException(
            status_code=409,
            detail="Retention settings cannot be changed after disposal has started.",
        )
    check_evidence_access(
        evidence,
        current_user,
        db,
        "evidence.manage_retention",
    )
    fields = payload.model_fields_set
    if not fields:
        raise HTTPException(status_code=422, detail="At least one field is required.")
    if "legal_hold" in fields and payload.legal_hold is None:
        raise HTTPException(
            status_code=422,
            detail="legal_hold must be a boolean.",
        )
    if payload.retention_until and payload.retention_until.tzinfo is None:
        raise HTTPException(
            status_code=422,
            detail="retention_until must include a timezone.",
        )
    if "retention_until" in fields:
        if payload.retention_until is None:
            evidence.retention_until = None
        else:
            evidence.retention_until = payload.retention_until
    if "legal_hold" in fields:
        evidence.legal_hold = payload.legal_hold

    create_audit_log(
        db=db,
        current_user=current_user,
        action="EVIDENCE_RETENTION_UPDATED",
        details=(
            f"Legal hold: {bool(evidence.legal_hold)}; "
            f"retention until: {evidence.retention_until or 'none'}"
        ),
        evidence_id=evidence.evidence_id,
        case_id=evidence.case_id,
        ip_address=get_client_ip(request),
    )
    db.commit()
    db.refresh(evidence)
    return {
        "evidence_id": evidence.evidence_id,
        **evidence_retention_state(evidence),
    }


@router.post("/{evidence_id}/disposition")
def dispose_or_archive_evidence(
    evidence_id: str,
    payload: EvidenceDispositionRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    require_evidence_permission(
        current_user,
        "evidence.manage_retention",
        db,
    )
    evidence = (
        db.query(Evidence)
        .filter(Evidence.evidence_id == evidence_id)
        .with_for_update()
        .first()
    )
    if not evidence:
        raise HTTPException(status_code=404, detail="Evidence not found")
    check_evidence_access(
        evidence,
        current_user,
        db,
        "evidence.manage_retention",
    )

    if evidence.legal_hold:
        raise HTTPException(
            status_code=409,
            detail="Evidence under legal hold cannot be archived or disposed.",
        )
    retention_until = evidence.retention_until
    if retention_until is None:
        raise HTTPException(
            status_code=409,
            detail="Evidence must have an expired retention date before disposition.",
        )
    if retention_until.tzinfo is None:
        retention_until = retention_until.replace(tzinfo=timezone.utc)
    now = datetime.now(timezone.utc)
    if retention_until > now:
        raise HTTPException(
            status_code=409,
            detail="Evidence retention period has not expired.",
        )

    if payload.action == "archive":
        if evidence.status in {"Archived", "Disposal Pending", "Disposed"}:
            raise HTTPException(
                status_code=409,
                detail=f"Evidence is already {evidence.status.lower()}.",
            )
        previous_status = evidence.status
        evidence.status = "Archived"
        create_audit_log(
            db=db,
            current_user=current_user,
            action="EVIDENCE_ARCHIVED",
            details=(
                f"Archived after retention expired on "
                f"{retention_until.isoformat()}; previous status: "
                f"{previous_status}."
            ),
            evidence_id=evidence.evidence_id,
            case_id=evidence.case_id,
            ip_address=get_client_ip(request),
        )
        db.commit()
        db.refresh(evidence)
        return {
            "evidence_id": evidence.evidence_id,
            "status": evidence.status,
            "message": "Evidence archived; stored content and audit metadata were retained.",
        }

    if evidence.status == "Disposed":
        raise HTTPException(
            status_code=409,
            detail="Evidence content has already been disposed.",
        )

    targets = get_disposal_targets(db, evidence)
    evidence.status = "Disposal Pending"
    create_audit_log(
        db=db,
        current_user=current_user,
        action="EVIDENCE_DISPOSAL_STARTED",
        details=(
            f"Disposal started after retention expired on "
            f"{retention_until.isoformat()}."
        ),
        evidence_id=evidence.evidence_id,
        case_id=evidence.case_id,
        ip_address=get_client_ip(request),
    )
    db.commit()

    try:
        for target in targets:
            if target.exists():
                target.unlink()
    except OSError as error:
        create_audit_log(
            db=db,
            current_user=current_user,
            action="EVIDENCE_DISPOSAL_FAILED",
            details="Stored content cleanup failed; retry disposal to complete.",
            evidence_id=evidence.evidence_id,
            case_id=evidence.case_id,
            ip_address=get_client_ip(request),
        )
        db.commit()
        raise HTTPException(
            status_code=503,
            detail="Evidence disposal is incomplete; retry the disposal action.",
        ) from error

    evidence.status = "Disposed"
    create_audit_log(
        db=db,
        current_user=current_user,
        action="EVIDENCE_DISPOSED",
        details=(
            f"Disposed {len(targets)} stored file target(s) after retention "
            f"expired on {retention_until.isoformat()}; evidence and version "
            "metadata were retained."
        ),
        evidence_id=evidence.evidence_id,
        case_id=evidence.case_id,
        ip_address=get_client_ip(request),
    )
    db.commit()
    db.refresh(evidence)
    return {
        "evidence_id": evidence.evidence_id,
        "status": evidence.status,
        "message": "Evidence content disposed; audit and metadata records were retained.",
    }


# =======================================
# DOWNLOAD EVIDENCE
# =======================================

@router.get("/{evidence_id}/download")
def download_evidence(
    evidence_id: str,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    evidence = db.query(Evidence).filter(
        Evidence.evidence_id == evidence_id
    ).first()

    if not evidence:
        raise HTTPException(
            status_code=404,
            detail="Evidence not found",
        )

    check_evidence_access(
        evidence,
        current_user,
        db,
        "evidence.download",
    )
    require_evidence_content_available(evidence)

    try:
        file_path = resolve_evidence_path(evidence, db)

    except HTTPException as error:
        if error.status_code != 404:
            raise

        create_audit_log(
            db=db,
            current_user=current_user,
            action="FILE_MISSING",
            details="Download failed because stored file is missing",
            evidence_id=evidence.evidence_id,
            case_id=evidence.case_id,
            ip_address=get_client_ip(request),
        )

        db.commit()

        raise HTTPException(
            status_code=404,
            detail="Stored evidence file is missing",
        )

    except StorageProviderUnavailable as error:
        raise HTTPException(
            status_code=501,
            detail="This evidence storage provider is not configured",
        ) from error

    plaintext, _ = read_verified_plaintext(
        evidence,
        file_path,
        db,
        current_user,
        request,
    )

    create_audit_log(
        db=db,
        current_user=current_user,
        action="EVIDENCE_DOWNLOADED",
        details="Evidence downloaded after successful integrity check",
        evidence_id=evidence.evidence_id,
        case_id=evidence.case_id,
        ip_address=get_client_ip(request),
    )

    db.commit()

    return Response(
        content=plaintext,
        media_type=evidence.file_type or "application/octet-stream",
        headers={
            "Content-Disposition": (
                "attachment; filename*=UTF-8''"
                f"{quote(evidence.original_filename, safe='')}"
            ),
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )
