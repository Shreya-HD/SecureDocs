
import hashlib
import hmac
import mimetypes

from cryptography.exceptions import InvalidTag

from pathlib import Path
from datetime import datetime, timezone
from uuid import uuid4
from urllib.parse import quote

from fastapi import (
    APIRouter,
    UploadFile,
    File,
    Form,
    Depends,
    HTTPException,
    Request,
)

from fastapi.responses import Response
from sqlalchemy.orm import Session

from database import get_db
from db_models import Evidence, Case, AuditLog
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
    store_local_upload,
)

from evidence_encryption_service import read_evidence_plaintext


router = APIRouter(
    prefix="/evidence",
    tags=["Evidence Management"],
)


# =======================================
# CONFIGURATION
# =======================================

MAX_FILE_SIZE = 50 * 1024 * 1024  # 50 MB

ALLOWED_EXTENSIONS = {
    ".pdf", ".jpg", ".jpeg", ".png",
    ".gif", ".mp4", ".mov", ".avi",
    ".doc", ".docx", ".txt",
    ".xlsx", ".csv", ".zip",
}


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

    case = db.query(Case).filter(
        Case.case_id == case_id
    ).first()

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

    all_records = db.query(Evidence).order_by(
        Evidence.uploaded_at.desc()
    ).all()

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
            }
            for item in accessible_records
        ],
    }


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
