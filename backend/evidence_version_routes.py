
import hashlib
import hmac
import mimetypes
import os

from pathlib import Path, PurePosixPath
from datetime import datetime, timezone
from uuid import uuid4
from urllib.parse import quote

from cryptography.exceptions import InvalidTag

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Request,
    UploadFile,
)
from fastapi.responses import Response
from sqlalchemy import func
from sqlalchemy.orm import Session

from database import get_db
from db_models import Evidence, EvidenceVersion, AuditLog
from dependencies import get_current_user

from rbac_service import (
    user_has_role_permission,
    user_can_access_evidence,
)

from evidence_storage_service import (
    STORAGE_DIR,
    StorageProviderUnavailable,
    new_storage_key,
    store_local_upload,
)
from evidence_routes import require_evidence_mutable

from evidence_encryption_service import read_evidence_plaintext


router = APIRouter(
    prefix="/evidence",
    tags=["Evidence Version History"],
)

MAX_FILE_SIZE = 50 * 1024 * 1024

ALLOWED_EXTENSIONS = {
    ".pdf", ".jpg", ".jpeg", ".png",
    ".gif", ".mp4", ".mov", ".avi",
    ".doc", ".docx", ".txt",
    ".xlsx", ".csv", ".zip",
}


# =======================================
# COMMON HELPERS
# =======================================

def require_permission(db, current_user, permission):
    if not user_has_role_permission(
        db,
        current_user["email"],
        permission,
    ):
        raise HTTPException(
            status_code=403,
            detail="You are not allowed to perform this operation",
        )


def get_accessible_evidence(
    db,
    evidence_id,
    current_user,
    permission,
):
    evidence = (
        db.query(Evidence)
        .filter(Evidence.evidence_id == evidence_id)
        .first()
    )

    if not evidence:
        raise HTTPException(
            status_code=404,
            detail="Evidence not found",
        )

    if not user_can_access_evidence(
        db,
        current_user["email"],
        permission,
        evidence,
    ):
        raise HTTPException(
            status_code=404,
            detail="Evidence not found",
        )

    return evidence


def get_client_ip(request):
    if request.client:
        return request.client.host
    return None


def create_version_audit(
    db,
    current_user,
    evidence,
    action,
    details,
    request,
):
    db.add(
        AuditLog(
            evidence_id=evidence.evidence_id,
            case_id=evidence.case_id,
            actor_email=current_user["email"],
            action=action,
            details=details,
            ip_address=get_client_ip(request),
            created_at=datetime.now(timezone.utc),
        )
    )


def resolve_version_path(version):
    if version.storage_provider != "local":
        raise StorageProviderUnavailable

    if version.legacy_path:
        candidate = Path(version.legacy_path)
    else:
        key = PurePosixPath(version.storage_key)

        if (
            key.is_absolute()
            or not key.parts
            or any(part in {"", ".", ".."} for part in key.parts)
        ):
            raise HTTPException(
                status_code=404,
                detail="Stored evidence version is missing",
            )

        candidate = STORAGE_DIR.joinpath(*key.parts)

    try:
        root = STORAGE_DIR.resolve(strict=True)
        resolved = candidate.resolve(strict=True)

        if (
            not resolved.is_file()
            or os.path.commonpath(
                (str(root), str(resolved))
            ) != str(root)
        ):
            raise HTTPException(
                status_code=404,
                detail="Stored evidence version is missing",
            )

        return resolved

    except (OSError, ValueError) as error:
        raise HTTPException(
            status_code=404,
            detail="Stored evidence version is missing",
        ) from error


def get_version(db, evidence_id, version_id):
    version = (
        db.query(EvidenceVersion)
        .filter(
            EvidenceVersion.evidence_id == evidence_id,
            EvidenceVersion.version_id == version_id,
        )
        .first()
    )

    if not version:
        raise HTTPException(
            status_code=404,
            detail="Evidence version not found",
        )

    return version


def read_verified_version(
    db,
    evidence,
    version,
    current_user,
    request,
):
    try:
        file_path = resolve_version_path(version)
        plaintext = read_evidence_plaintext(file_path)

    except HTTPException as error:
        if error.status_code == 404:
            create_version_audit(
                db,
                current_user,
                evidence,
                "INTEGRITY_FAILED",
                f"Stored version {version.version_number} is missing",
                request,
            )
            db.commit()
        raise

    except StorageProviderUnavailable:
        raise HTTPException(
            status_code=501,
            detail="This storage provider is not configured",
        )

    except (InvalidTag, ValueError) as error:
        create_version_audit(
            db,
            current_user,
            evidence,
            "INTEGRITY_FAILED",
            f"Version {version.version_number} could not be authenticated or decrypted",
            request,
        )
        db.commit()

        raise HTTPException(
            status_code=409,
            detail="Evidence version integrity verification failed",
        ) from error

    except RuntimeError as error:
        raise HTTPException(
            status_code=503,
            detail="Evidence decryption is unavailable",
        ) from error

    calculated_hash = hashlib.sha256(plaintext).hexdigest()

    if not hmac.compare_digest(
        calculated_hash,
        version.sha256_hash,
    ):
        create_version_audit(
            db,
            current_user,
            evidence,
            "INTEGRITY_FAILED",
            f"SHA-256 mismatch for version {version.version_number}",
            request,
        )
        db.commit()

        raise HTTPException(
            status_code=409,
            detail="Evidence version integrity verification failed",
        )

    return plaintext, calculated_hash


# =======================================
# LIST VERSION HISTORY
# =======================================

@router.get("/{evidence_id}/versions")
def list_evidence_versions(
    evidence_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    evidence = get_accessible_evidence(
        db,
        evidence_id,
        current_user,
        "evidence.view",
    )

    versions = (
        db.query(EvidenceVersion)
        .filter(EvidenceVersion.evidence_id == evidence.evidence_id)
        .order_by(EvidenceVersion.version_number.desc())
        .all()
    )

    create_version_audit(
        db,
        current_user,
        evidence,
        "EVIDENCE_VERSION_HISTORY_VIEWED",
        f"Viewed version history containing {len(versions)} versions",
        type("RequestInfo", (), {"client": None})(),
    )

    db.commit()

    return {
        "evidence_id": evidence.evidence_id,
        "original_filename": evidence.original_filename,
        "total_versions": len(versions),
        "versions": [
            {
                "version_id": item.version_id,
                "version_number": item.version_number,
                "original_filename": item.original_filename,
                "file_type": item.file_type,
                "file_size": item.file_size,
                "sha256_hash": item.sha256_hash,
                "uploaded_by": item.uploaded_by,
                "change_description": item.change_description,
                "uploaded_at": item.uploaded_at,
            }
            for item in versions
        ],
    }


# =======================================
# UPLOAD NEW VERSION
# =======================================

@router.post("/{evidence_id}/versions")
async def upload_evidence_version(
    evidence_id: str,
    request: Request,
    file: UploadFile = File(...),
    change_description: str = Form(""),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    require_permission(
        db,
        current_user,
        "evidence.upload",
    )

    # Lock the parent evidence row to serialize version numbering.
    evidence = (
        db.query(Evidence)
        .filter(Evidence.evidence_id == evidence_id)
        .with_for_update()
        .first()
    )

    if not evidence:
        raise HTTPException(
            status_code=404,
            detail="Evidence not found",
        )

    if not user_can_access_evidence(
        db,
        current_user["email"],
        "evidence.upload",
        evidence,
    ):
        raise HTTPException(
            status_code=403,
            detail="You do not have access to update this evidence",
        )

    require_evidence_mutable(evidence)

    if not file.filename:
        raise HTTPException(
            status_code=400,
            detail="Filename is missing",
        )

    original_filename = Path(
        file.filename.replace("\\", "/")
    ).name

    if Path(original_filename).suffix.lower() not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail="File type is not supported",
        )

    description = change_description.strip()

    if len(description) > 5000:
        raise HTTPException(
            status_code=400,
            detail="Change description cannot exceed 5000 characters",
        )

    STORAGE_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    version_number = (
        db.query(func.max(EvidenceVersion.version_number))
        .filter(EvidenceVersion.evidence_id == evidence_id)
        .scalar()
        or 0
    ) + 1

    stored_filename = new_storage_key(original_filename)
    file_path = STORAGE_DIR / stored_filename

    file_created = False
    database_committed = False

    try:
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

        version = EvidenceVersion(
            version_id=str(uuid4()),
            evidence_id=evidence_id,
            version_number=version_number,
            original_filename=original_filename,
            stored_filename=stored_filename,
            storage_provider="local",
            storage_key=stored_filename,
            storage_uri=None,
            legacy_path=None,
            file_type=file_type,
            file_size=total_size,
            sha256_hash=file_hash,
            uploaded_by=current_user["email"],
            change_description=description or None,
            uploaded_at=datetime.now(timezone.utc),
        )

        db.add(version)

        db.flush()

        create_version_audit(
            db,
            current_user,
            evidence,
            "EVIDENCE_VERSION_UPLOADED",
            (
                f"Uploaded version {version_number}: "
                f"{original_filename}; SHA-256: {file_hash}"
            ),
            request,
        )

        db.commit()
        database_committed = True

        db.refresh(version)

        return {
            "message": "Evidence version uploaded successfully",
            "evidence_id": evidence_id,
            "version_id": version.version_id,
            "version_number": version.version_number,
            "filename": version.original_filename,
            "file_size": version.file_size,
            "sha256_hash": version.sha256_hash,
            "uploaded_by": version.uploaded_by,
            "uploaded_at": version.uploaded_at,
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
# VERIFY VERSION INTEGRITY
# =======================================

@router.get("/{evidence_id}/versions/{version_id}/verify")
def verify_evidence_version(
    evidence_id: str,
    version_id: str,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    evidence = get_accessible_evidence(
        db,
        evidence_id,
        current_user,
        "evidence.verify",
    )

    version = get_version(
        db,
        evidence_id,
        version_id,
    )

    _, calculated_hash = read_verified_version(
        db,
        evidence,
        version,
        current_user,
        request,
    )

    create_version_audit(
        db,
        current_user,
        evidence,
        "EVIDENCE_VERSION_INTEGRITY_VERIFIED",
        f"SHA-256 verified for version {version.version_number}",
        request,
    )

    db.commit()

    return {
        "evidence_id": evidence_id,
        "version_id": version.version_id,
        "version_number": version.version_number,
        "stored_sha256_hash": version.sha256_hash,
        "calculated_sha256_hash": calculated_hash,
        "integrity_status": "VERIFIED",
        "integrity_verified": True,
    }


# =======================================
# DOWNLOAD VERSION
# =======================================

@router.get("/{evidence_id}/versions/{version_id}/download")
def download_evidence_version(
    evidence_id: str,
    version_id: str,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    evidence = get_accessible_evidence(
        db,
        evidence_id,
        current_user,
        "evidence.download",
    )

    version = get_version(
        db,
        evidence_id,
        version_id,
    )

    plaintext, _ = read_verified_version(
        db,
        evidence,
        version,
        current_user,
        request,
    )

    create_version_audit(
        db,
        current_user,
        evidence,
        "EVIDENCE_VERSION_DOWNLOADED",
        f"Downloaded version {version.version_number} after SHA-256 verification",
        request,
    )

    db.commit()

    return Response(
        content=plaintext,
        media_type=version.file_type or "application/octet-stream",
        headers={
            "Content-Disposition": (
                "attachment; filename*=UTF-8''"
                f"{quote(version.original_filename, safe='')}"
            ),
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )
