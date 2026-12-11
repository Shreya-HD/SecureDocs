
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select, text
from sqlalchemy.exc import IntegrityError

from auth import create_access_token, hash_password
from database import SessionLocal, engine
from db_models import (
    AuditLog,
    Case,
    CaseAssignment,
    Evidence,
    EvidenceStorageReference,
    User,
)
from evidence_encryption_service import MAGIC, read_evidence_plaintext
from evidence_routes import EVIDENCE_PERMISSIONS
from evidence_storage_service import resolve_evidence_path
from main import app


client = TestClient(app)
TEST_PASSWORD_HASH = hash_password("Storage-Test-Password-123!")


@pytest.fixture
def evidence_case(tmp_path, monkeypatch):
    import evidence_routes
    import evidence_storage_service

    storage_root = tmp_path / "private-evidence"

    monkeypatch.setattr(
        evidence_routes,
        "STORAGE_DIR",
        storage_root,
    )
    monkeypatch.setattr(
        evidence_storage_service,
        "STORAGE_DIR",
        storage_root,
    )

    suffix = uuid4().hex

    owner_email = f"storage-owner-{suffix}@example.test"
    assigned_email = f"storage-assigned-{suffix}@example.test"
    outsider_email = f"storage-outsider-{suffix}@example.test"
    viewer_email = f"storage-viewer-{suffix}@example.test"

    case_id = f"CASE-{suffix[:10].upper()}"

    with SessionLocal() as db:
        users = [
            User(
                email=owner_email,
                full_name="Storage Test Owner",
                password=TEST_PASSWORD_HASH,
                role="investigator",
                is_active=True,
            ),
            User(
                email=assigned_email,
                full_name="Storage Test Assignee",
                password=TEST_PASSWORD_HASH,
                role="authorized_officer",
                is_active=True,
            ),
            User(
                email=outsider_email,
                full_name="Storage Test Outsider",
                password=TEST_PASSWORD_HASH,
                role="investigator",
                is_active=True,
            ),
            User(
                email=viewer_email,
                full_name="Storage Test Viewer",
                password=TEST_PASSWORD_HASH,
                role="viewer",
                is_active=True,
            ),
        ]

        db.add_all(users)
        db.commit()

        db.add(
            Case(
                case_id=case_id,
                case_title="Storage reference test case",
                description="Case for evidence storage tests.",
                case_type="Digital evidence",
                created_by=owner_email,
                status="Open",
            )
        )

        db.add(
            CaseAssignment(
                case_id=case_id,
                user_email=assigned_email,
            )
        )

        db.commit()

    tokens = {
        email: create_access_token({"sub": email})
        for email in (
            owner_email,
            assigned_email,
            outsider_email,
            viewer_email,
        )
    }

    yield {
        "case_id": case_id,
        "owner_email": owner_email,
        "assigned_email": assigned_email,
        "outsider_email": outsider_email,
        "viewer_email": viewer_email,
        "owner_headers": {
            "Authorization": f"Bearer {tokens[owner_email]}"
        },
        "assigned_headers": {
            "Authorization": f"Bearer {tokens[assigned_email]}"
        },
        "outsider_headers": {
            "Authorization": f"Bearer {tokens[outsider_email]}"
        },
        "viewer_headers": {
            "Authorization": f"Bearer {tokens[viewer_email]}"
        },
        "storage_root": storage_root,
    }

    # Clean up test database records.
    with SessionLocal() as db:
        evidence_ids = select(Evidence.evidence_id).where(
            Evidence.case_id == case_id
        )

        db.execute(
            delete(EvidenceStorageReference).where(
                EvidenceStorageReference.evidence_id.in_(evidence_ids)
            )
        )

        db.execute(
            delete(AuditLog).where(
                AuditLog.case_id == case_id
            )
        )

        db.execute(
            delete(Evidence).where(
                Evidence.case_id == case_id
            )
        )

        db.execute(
            delete(CaseAssignment).where(
                CaseAssignment.case_id == case_id
            )
        )

        db.execute(
            delete(Case).where(
                Case.case_id == case_id
            )
        )

        db.execute(
            delete(User).where(
                User.email.in_(
                    (
                        owner_email,
                        assigned_email,
                        outsider_email,
                        viewer_email,
                    )
                )
            )
        )

        db.commit()


def test_evidence_permissions_are_server_side_and_granular():
    assert "evidence.upload" in EVIDENCE_PERMISSIONS["investigator"]
    assert "evidence.view" in EVIDENCE_PERMISSIONS["investigator"]
    assert "evidence.download" in EVIDENCE_PERMISSIONS["investigator"]
    assert "evidence.verify" in EVIDENCE_PERMISSIONS["investigator"]
    assert "evidence.storage.access" in EVIDENCE_PERMISSIONS["investigator"]

    assert "evidence.upload" not in EVIDENCE_PERMISSIONS["auditor"]

    assert (
        "evidence.storage.access"
        not in EVIDENCE_PERMISSIONS.get("viewer", set())
    )


def test_upload_uses_random_storage_reference_and_case_scope(evidence_case):
    response = client.post(
        "/evidence/upload",
        headers=evidence_case["owner_headers"],
        data={
            "case_id": evidence_case["case_id"],
        },
        files={
            "file": (
                "original report.txt",
                b"evidence contents",
                "text/plain",
            )
        },
    )

    assert response.status_code == 200

    payload = response.json()
    evidence_id = payload["evidence_id"]

    assert "file_path" not in payload
    assert "storage_key" not in payload
    assert "original report.txt" not in payload.get(
        "storage_reference", ""
    )

    with SessionLocal() as db:
        item = db.get(Evidence, evidence_id)
        reference = db.get(
            EvidenceStorageReference,
            evidence_id,
        )

        assert item is not None
        assert item.file_path is None

        assert reference.storage_provider == "local"
        assert reference.storage_key != item.original_filename
        assert Path(reference.storage_key).name == reference.storage_key

        resolved = resolve_evidence_path(item, db)

        # Verify encryption at rest.
        stored_data = resolved.read_bytes()
        assert stored_data.startswith(MAGIC)

        # Verify that the original contents can be decrypted.
        plaintext = read_evidence_plaintext(resolved)
        assert plaintext == b"evidence contents"

    # Integrity verification hashes the original plaintext.
    verified = client.get(
        f"/evidence/{evidence_id}/verify",
        headers=evidence_case["owner_headers"],
    )
    assert verified.status_code == 200
    assert verified.json()["integrity_verified"] is True
    assert verified.json()["calculated_sha256_hash"] == payload["sha256_hash"]

    # Authorized downloads return the original plaintext, never ciphertext.
    downloaded = client.get(
        f"/evidence/{evidence_id}/download",
        headers=evidence_case["owner_headers"],
    )
    assert downloaded.status_code == 200
    assert downloaded.content == b"evidence contents"
    assert downloaded.content.startswith(b"SDEMS1") is False

    # An unrelated investigator must not access this evidence.
    outsider_detail = client.get(
        f"/evidence/{evidence_id}",
        headers=evidence_case["outsider_headers"],
    )

    assert outsider_detail.status_code == 404

    outsider_download = client.get(
        f"/evidence/{evidence_id}/download",
        headers=evidence_case["outsider_headers"],
    )

    assert outsider_download.status_code == 404

    # An assigned officer should be able to view the evidence.
    assigned_detail = client.get(
        f"/evidence/{evidence_id}",
        headers=evidence_case["assigned_headers"],
    )

    assert assigned_detail.status_code == 200

    # A viewer must not be allowed to upload evidence.
    viewer_upload = client.post(
        "/evidence/upload",
        headers=evidence_case["viewer_headers"],
        data={
            "case_id": evidence_case["case_id"],
        },
        files={
            "file": (
                "blocked.txt",
                b"not allowed",
                "text/plain",
            )
        },
    )

    assert viewer_upload.status_code == 403

    # Authentication is required.
    unauthenticated = client.get(
        f"/evidence/{evidence_id}"
    )

    assert unauthenticated.status_code == 401


@pytest.mark.parametrize("corruption", ["tag", "truncated", "header"])
def test_corrupted_ciphertext_is_rejected_by_verification_and_download(
    evidence_case,
    corruption,
):
    uploaded = client.post(
        "/evidence/upload",
        headers=evidence_case["owner_headers"],
        data={"case_id": evidence_case["case_id"]},
        files={
            "file": (
                "tamper-check.txt",
                b"original evidence bytes",
                "text/plain",
            )
        },
    )
    assert uploaded.status_code == 200
    evidence_id = uploaded.json()["evidence_id"]

    with SessionLocal() as db:
        item = db.get(Evidence, evidence_id)
        reference = db.get(EvidenceStorageReference, evidence_id)
        original_path = resolve_evidence_path(item, db)
        stored_data = original_path.read_bytes()
        if corruption == "tag":
            tampered = bytearray(stored_data)
            tampered[-1] ^= 0x01
        elif corruption == "truncated":
            tampered = stored_data[:-1]
        else:
            tampered = b"X" + stored_data[1:]
        tampered_path = evidence_case["storage_root"] / "tampered-copy.bin"
        with tampered_path.open("xb") as candidate:
            candidate.write(tampered)
        reference.storage_key = tampered_path.name
        db.commit()

    verification = client.get(
        f"/evidence/{evidence_id}/verify",
        headers=evidence_case["owner_headers"],
    )
    assert verification.status_code == 409

    download = client.get(
        f"/evidence/{evidence_id}/download",
        headers=evidence_case["owner_headers"],
    )
    assert download.status_code == 409


def test_missing_encryption_key_rejects_encrypted_evidence(
    evidence_case,
    monkeypatch,
):
    uploaded = client.post(
        "/evidence/upload",
        headers=evidence_case["owner_headers"],
        data={"case_id": evidence_case["case_id"]},
        files={
            "file": (
                "key-unavailable.txt",
                b"evidence requiring decryption",
                "text/plain",
            )
        },
    )
    assert uploaded.status_code == 200
    monkeypatch.delenv("EVIDENCE_ENCRYPTION_KEY", raising=False)

    verification = client.get(
        f"/evidence/{uploaded.json()['evidence_id']}/verify",
        headers=evidence_case["owner_headers"],
    )
    assert verification.status_code == 503
    assert verification.json()["detail"] == "Evidence decryption is unavailable"


def test_legacy_file_path_fallback_and_backfilled_references(
    tmp_path,
    monkeypatch,
):
    import evidence_storage_service

    root = tmp_path / "legacy"
    root.mkdir()

    monkeypatch.setattr(
        evidence_storage_service,
        "STORAGE_DIR",
        root,
    )

    legacy_file = root / "existing-random-file.pdf"
    legacy_file.write_bytes(b"pre-migration file")

    legacy_evidence = SimpleNamespace(
        evidence_id="EVD-LEGACY-TEST",
        file_path=str(legacy_file.resolve()),
    )

    db = Mock()

    db.query.return_value.filter.return_value.first.return_value = None

    # Legacy evidence must still resolve correctly.
    assert (
        resolve_evidence_path(legacy_evidence, db)
        == legacy_file.resolve()
    )

    # Existing legacy plaintext files remain readable.
    assert legacy_file.read_bytes() == b"pre-migration file"

    # Verify that previously backfilled storage references exist.
    with engine.connect() as connection:
        legacy_references = connection.execute(
            text(
                "SELECT legacy_path, storage_key "
                "FROM evidence_storage_references "
                "WHERE legacy_path IS NOT NULL"
            )
        ).all()

    assert legacy_references

    assert all(
        Path(path).is_file()
        for path, _ in legacy_references
    )

    assert all(
        Path(key).name == key
        for _, key in legacy_references
    )


def test_case_delete_is_restricted_while_evidence_exists(evidence_case):
    uploaded = client.post(
        "/evidence/upload",
        headers=evidence_case["owner_headers"],
        data={
            "case_id": evidence_case["case_id"],
        },
        files={
            "file": (
                "retained.txt",
                b"retained",
                "text/plain",
            )
        },
    )

    assert uploaded.status_code == 200

    # A case containing evidence must not be deleted.
    with SessionLocal() as db:
        with pytest.raises(IntegrityError):
            db.execute(
                delete(Case).where(
                    Case.case_id == evidence_case["case_id"]
                )
            )
            db.commit()

        db.rollback()

    # The evidence and its storage reference must remain intact.
    with SessionLocal() as db:
        evidence_id = uploaded.json()["evidence_id"]

        item = db.get(Evidence, evidence_id)
        reference = db.get(
            EvidenceStorageReference,
            evidence_id,
        )

        assert item is not None
        assert reference is not None

        resolved = resolve_evidence_path(item, db)

        # Verify encrypted storage.
        assert resolved.read_bytes().startswith(MAGIC)

        # Verify original contents remain recoverable.
        assert read_evidence_plaintext(resolved) == b"retained"

