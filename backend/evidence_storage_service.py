
import hashlib
import os
from pathlib import Path, PurePosixPath
from uuid import uuid4

from fastapi import HTTPException, UploadFile

from db_models import Evidence, EvidenceStorageReference
from evidence_encryption_service import encrypt_evidence


STORAGE_DIR = Path(__file__).resolve().parent / "evidence_storage"


class StorageProviderUnavailable(Exception):
    pass


# =======================================
# STORAGE KEY GENERATION
# =======================================

def new_storage_key(original_filename: str) -> str:
    extension = Path(original_filename).suffix.lower()

    if not extension or len(extension) > 16:
        extension = ""

    return f"{uuid4().hex}{extension}"


# =======================================
# STORAGE REFERENCE CREATION
# =======================================

def new_local_storage_reference(
    evidence_id: str,
    storage_key: str,
) -> EvidenceStorageReference:

    return EvidenceStorageReference(
        evidence_id=evidence_id,
        storage_provider="local",
        storage_key=storage_key,
    )


# =======================================
# SECURE LOCAL PATH RESOLUTION
# =======================================

def _resolve_local_path(candidate: Path) -> Path:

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
                detail="Stored evidence file is missing",
            )

        return resolved

    except (OSError, ValueError) as error:

        raise HTTPException(
            status_code=404,
            detail="Stored evidence file is missing",
        ) from error


def resolve_storage_target(
    storage_provider: str,
    storage_key: str,
    legacy_path: str | None = None,
) -> Path:
    """Resolve a local storage target safely, including already-missing files."""
    if storage_provider != "local":
        raise StorageProviderUnavailable

    if legacy_path:
        candidate = Path(legacy_path)
    else:
        key = PurePosixPath(storage_key)
        if (
            key.is_absolute()
            or not key.parts
            or any(part in {"", ".", ".."} for part in key.parts)
        ):
            raise HTTPException(
                status_code=404,
                detail="Stored evidence file is missing",
            )
        candidate = STORAGE_DIR.joinpath(*key.parts)

    try:
        root = STORAGE_DIR.resolve(strict=True)
        resolved = candidate.resolve(strict=False)
        if (
            os.path.commonpath((str(root), str(resolved))) != str(root)
            or (resolved.exists() and not resolved.is_file())
        ):
            raise HTTPException(
                status_code=404,
                detail="Stored evidence file is missing",
            )
        return resolved
    except (OSError, ValueError) as error:
        raise HTTPException(
            status_code=404,
            detail="Stored evidence file is missing",
        ) from error


# =======================================
# STORAGE REFERENCE RESOLUTION
# =======================================

def resolve_storage_reference(
    reference: EvidenceStorageReference,
) -> Path:

    if reference.storage_provider != "local":
        raise StorageProviderUnavailable

    if reference.legacy_path:
        return _resolve_local_path(
            Path(reference.legacy_path)
        )

    key = PurePosixPath(reference.storage_key)

    if (
        key.is_absolute()
        or any(part in {"", ".", ".."} for part in key.parts)
    ):
        raise HTTPException(
            status_code=404,
            detail="Stored evidence file is missing",
        )

    return _resolve_local_path(
        STORAGE_DIR.joinpath(*key.parts)
    )


# =======================================
# EVIDENCE PATH RESOLUTION
# =======================================

def resolve_evidence_path(evidence: Evidence, db) -> Path:

    reference = db.query(
        EvidenceStorageReference
    ).filter(
        EvidenceStorageReference.evidence_id
        == evidence.evidence_id
    ).first()

    if reference is not None:
        return resolve_storage_reference(reference)

    # Backward compatibility for existing evidence.
    if evidence.file_path:
        return _resolve_local_path(
            Path(evidence.file_path)
        )

    raise HTTPException(
        status_code=404,
        detail="Stored evidence file is missing",
    )


# =======================================
# ENCRYPTED EVIDENCE UPLOAD
# =======================================

async def store_local_upload(
    file: UploadFile,
    destination: Path,
    max_file_size: int,
) -> tuple[int, str]:

    digest = hashlib.sha256()

    size = 0
    plaintext = bytearray()
    created_by_request = False

    try:

        # Read the original file and enforce the upload limit.
        while chunk := await file.read(1024 * 1024):

            size += len(chunk)

            if size > max_file_size:

                raise HTTPException(
                    status_code=413,
                    detail=(
                        f"File exceeds the "
                        f"{max_file_size // (1024 * 1024)} MB "
                        f"upload limit"
                    ),
                )

            # Calculate SHA-256 from original content.
            digest.update(chunk)

            plaintext.extend(chunk)

        # Reject empty files.
        if size == 0:

            raise HTTPException(
                status_code=400,
                detail="Empty files cannot be uploaded",
            )

        # Encrypt original content using AES-256-GCM.
        encrypted_data = encrypt_evidence(
            bytes(plaintext)
        )

        # Save only encrypted content.
        with destination.open("xb") as target:

            created_by_request = True

            target.write(encrypted_data)
            target.flush()

            # Restrict file permissions on supported systems.
            if os.name != "nt":
                os.fchmod(target.fileno(), 0o600)

        # Return original file size and original SHA-256.
        return size, digest.hexdigest()

    except Exception:

        # Remove partially created files if upload fails.
        if created_by_request and destination.exists():
            destination.unlink()

        raise

    finally:

        # Clear the temporary plaintext buffer.
        plaintext.clear()
