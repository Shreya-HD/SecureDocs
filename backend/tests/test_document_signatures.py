import hashlib
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

import evidence_storage_service
from auth import create_access_token, hash_password
from database import SessionLocal
from db_models import (
    AuditLog,
    Case,
    CaseAssignment,
    DocumentSignature,
    Evidence,
    EvidenceStorageReference,
    EvidenceVersion,
    User,
)
from evidence_encryption_service import encrypt_evidence
from main import app
from rbac_models import (
    Department,
    Role,
    UserDepartment,
    UserRole,
)


client = TestClient(app)


@pytest.fixture
def signature_case(tmp_path, monkeypatch):
    storage_root = tmp_path / "signature-evidence"
    storage_root.mkdir()
    monkeypatch.setattr(evidence_storage_service, "STORAGE_DIR", storage_root)
    monkeypatch.setenv(
        "DOCUMENT_SIGNATURE_HMAC_KEY",
        "test-only-document-signing-key-with-adequate-length",
    )

    suffix = uuid4().hex
    signer_email = f"signature-reviewer-{suffix}@example.test"
    viewer_email = f"signature-viewer-{suffix}@example.test"
    outsider_email = f"signature-outsider-{suffix}@example.test"
    case_id = f"SIG-{suffix[:10].upper()}"
    evidence_id = f"SIGEVD-{suffix[:10].upper()}"
    storage_key = f"{evidence_id}.sdems"
    content = b"Fictional signature verification exhibit.\n"
    encrypted_path = storage_root / storage_key
    encrypted_path.write_bytes(encrypt_evidence(content))

    with SessionLocal() as db:
        department = db.query(Department).filter(
            Department.code == "INV"
        ).one()
        reviewer_role = db.query(Role).filter(
            Role.slug == "evidence_review_officer"
        ).one()
        viewer_role = db.query(Role).filter(
            Role.slug == "read_only_viewer"
        ).one()
        db.add_all(
            [
                User(
                    email=signer_email,
                    full_name="Signature Test Reviewer",
                    password=hash_password("Signature-Test-Password-2026!"),
                    role="evidence_review_officer",
                    is_active=True,
                ),
                User(
                    email=viewer_email,
                    full_name="Signature Test Viewer",
                    password=hash_password("Signature-Test-Password-2026!"),
                    role="read_only_viewer",
                    is_active=True,
                ),
                User(
                    email=outsider_email,
                    full_name="Signature Test Outsider",
                    password=hash_password("Signature-Test-Password-2026!"),
                    role="evidence_review_officer",
                    is_active=True,
                ),
            ]
        )
        db.flush()
        db.add_all(
            [
                UserRole(
                    user_email=signer_email,
                    role_id=reviewer_role.role_id,
                ),
                UserRole(
                    user_email=viewer_email,
                    role_id=viewer_role.role_id,
                ),
                UserRole(
                    user_email=outsider_email,
                    role_id=reviewer_role.role_id,
                ),
                UserDepartment(
                    user_email=signer_email,
                    department_id=department.department_id,
                    is_primary=True,
                ),
                UserDepartment(
                    user_email=viewer_email,
                    department_id=department.department_id,
                    is_primary=True,
                ),
            ]
        )
        db.add(
            Case(
                case_id=case_id,
                case_title="Digital signature test case",
                description="Case for signature API tests.",
                case_type="Digital evidence",
                department_id=department.department_id,
                created_by=signer_email,
                status="Open",
            )
        )
        db.flush()
        db.add(
            CaseAssignment(
                case_id=case_id,
                user_email=viewer_email,
            )
        )
        db.add(
            Evidence(
                evidence_id=evidence_id,
                case_id=case_id,
                original_filename="signature-test.txt",
                stored_filename=storage_key,
                file_path=None,
                file_type="text/plain",
                file_size=len(content),
                sha256_hash=hashlib.sha256(content).hexdigest(),
                uploaded_by=signer_email,
                status="Collected",
            )
        )
        db.flush()
        db.add(
            EvidenceStorageReference(
                evidence_id=evidence_id,
                storage_provider="local",
                storage_key=storage_key,
            )
        )
        db.commit()

    yield {
        "case_id": case_id,
        "evidence_id": evidence_id,
        "storage_root": storage_root,
        "signer_email": signer_email,
        "viewer_email": viewer_email,
        "outsider_email": outsider_email,
        "signer_headers": {
            "Authorization": (
                f"Bearer {create_access_token({'sub': signer_email})}"
            )
        },
        "viewer_headers": {
            "Authorization": (
                f"Bearer {create_access_token({'sub': viewer_email})}"
            )
        },
        "outsider_headers": {
            "Authorization": (
                f"Bearer {create_access_token({'sub': outsider_email})}"
            )
        },
    }

    with SessionLocal() as db:
        db.query(DocumentSignature).filter(
            DocumentSignature.evidence_id == evidence_id
        ).delete(synchronize_session=False)
        db.query(EvidenceVersion).filter(
            EvidenceVersion.evidence_id == evidence_id
        ).delete(synchronize_session=False)
        db.query(AuditLog).filter(
            AuditLog.case_id == case_id
        ).delete(synchronize_session=False)
        db.query(EvidenceStorageReference).filter(
            EvidenceStorageReference.evidence_id == evidence_id
        ).delete(synchronize_session=False)
        db.query(Evidence).filter(
            Evidence.evidence_id == evidence_id
        ).delete(synchronize_session=False)
        db.query(CaseAssignment).filter(
            CaseAssignment.case_id == case_id
        ).delete(synchronize_session=False)
        db.query(Case).filter(Case.case_id == case_id).delete(
            synchronize_session=False
        )
        db.query(UserDepartment).filter(
            UserDepartment.user_email.in_(
                [signer_email, viewer_email, outsider_email]
            )
        ).delete(synchronize_session=False)
        db.query(UserRole).filter(
            UserRole.user_email.in_(
                [signer_email, viewer_email, outsider_email]
            )
        ).delete(synchronize_session=False)
        db.query(User).filter(
            User.email.in_([signer_email, viewer_email, outsider_email])
        ).delete(synchronize_session=False)
        db.commit()


def test_sign_list_verify_and_detect_changed_document_hash(signature_case):
    evidence_id = signature_case["evidence_id"]
    signed = client.post(
        f"/evidence/{evidence_id}/signatures",
        headers=signature_case["signer_headers"],
        json={
            "approval_note": "Reviewed and approved for the exercise.",
            "purpose": "Forensic review",
        },
    )
    assert signed.status_code == 201
    signature = signed.json()["signature"]
    assert signature["signature_algorithm"] == "HMAC-SHA256"
    assert signature["document_sha256"]
    assert signature["signature_value"]
    assert signature["signer_email"] == signature_case["signer_email"]
    assert signature["signer_role"] == "evidence_review_officer"

    listed = client.get(
        f"/evidence/{evidence_id}/signatures",
        headers=signature_case["signer_headers"],
    )
    assert listed.status_code == 200
    assert len(listed.json()["signatures"]) == 1
    assert listed.json()["signatures"][0]["signature_id"] == signature["signature_id"]

    verification_url = (
        f"/evidence/{evidence_id}/signatures/"
        f"{signature['signature_id']}/verify"
    )
    verified = client.post(
        verification_url,
        headers=signature_case["signer_headers"],
    )
    assert verified.status_code == 200
    assert verified.json()["verification_status"] == "VALID", verified.json()
    assert verified.json()["is_valid"] is True

    stored_path = (
        signature_case["storage_root"] / f"{evidence_id}.sdems"
    )
    stored_path.write_bytes(encrypt_evidence(b"Modified content after signing.\n"))
    changed_file = client.post(
        verification_url,
        headers=signature_case["signer_headers"],
    )
    assert changed_file.status_code == 200
    assert changed_file.json()["verification_status"] == "INVALID"
    assert changed_file.json()["document_integrity"] == "TAMPERED_OR_UNAVAILABLE"

    original_content = b"Fictional signature verification exhibit.\n"
    stored_path.write_bytes(encrypt_evidence(original_content))
    with SessionLocal() as db:
        evidence = db.query(Evidence).filter(
            Evidence.evidence_id == evidence_id
        ).one()
        evidence.sha256_hash = "0" * 64
        db.commit()

    tampered = client.post(
        verification_url,
        headers=signature_case["signer_headers"],
    )
    assert tampered.status_code == 200
    assert tampered.json()["verification_status"] == "INVALID"
    assert tampered.json()["is_valid"] is False

    with SessionLocal() as db:
        events = {
            row.action
            for row in db.query(AuditLog).filter(
                AuditLog.evidence_id == evidence_id
            )
        }
        assert "DOCUMENT_SIGNED" in events
        assert "DOCUMENT_SIGNATURE_VERIFIED" in events
        assert db.query(DocumentSignature).filter(
            DocumentSignature.signature_id == signature["signature_id"],
            DocumentSignature.is_valid.is_(False),
        ).count() == 1


def test_signing_requires_permission_and_records_denied_attempt(signature_case):
    response = client.post(
        f"/evidence/{signature_case['evidence_id']}/signatures",
        headers=signature_case["viewer_headers"],
        json={"purpose": "Unauthorized attempt"},
    )
    assert response.status_code == 403
    with SessionLocal() as db:
        assert db.query(AuditLog).filter(
            AuditLog.evidence_id == signature_case["evidence_id"],
            AuditLog.actor_email == signature_case["viewer_email"],
            AuditLog.action == "DOCUMENT_SIGNATURE_FAILED",
        ).count() == 1


def test_signature_api_requires_authentication_and_scope(signature_case):
    evidence_id = signature_case["evidence_id"]
    assert client.get(
        f"/evidence/{evidence_id}/signatures"
    ).status_code == 401

    signed = client.post(
        f"/evidence/{evidence_id}/signatures",
        headers=signature_case["signer_headers"],
        json={},
    )
    assert signed.status_code == 201

    hidden = client.get(
        f"/evidence/{evidence_id}/signatures",
        headers=signature_case["outsider_headers"],
    )
    assert hidden.status_code == 404
    denied = client.post(
        f"/evidence/{evidence_id}/signatures",
        headers=signature_case["outsider_headers"],
        json={},
    )
    assert denied.status_code == 404
    with SessionLocal() as db:
        assert db.query(AuditLog).filter(
            AuditLog.evidence_id == evidence_id,
            AuditLog.actor_email == signature_case["outsider_email"],
            AuditLog.action == "DOCUMENT_SIGNATURE_FAILED",
        ).count() == 1


def test_signature_can_target_an_evidence_version(signature_case):
    evidence_id = signature_case["evidence_id"]
    version_id = str(uuid4())
    version_content = b"Fictional updated signature exhibit version.\n"
    version_key = f"{version_id}.sdems"
    (signature_case["storage_root"] / version_key).write_bytes(
        encrypt_evidence(version_content)
    )
    with SessionLocal() as db:
        db.add(
            EvidenceVersion(
                version_id=version_id,
                evidence_id=evidence_id,
                version_number=1,
                original_filename="signature-test-v1.txt",
                stored_filename=version_key,
                storage_provider="local",
                storage_key=version_key,
                storage_uri=None,
                legacy_path=None,
                file_type="text/plain",
                file_size=len(version_content),
                sha256_hash=hashlib.sha256(version_content).hexdigest(),
                uploaded_by=signature_case["signer_email"],
            )
        )
        db.commit()

    signed = client.post(
        f"/evidence/{evidence_id}/signatures",
        headers=signature_case["signer_headers"],
        json={"version_id": version_id, "purpose": "Version approval"},
    )
    assert signed.status_code == 201
    signature_id = signed.json()["signature"]["signature_id"]

    listed = client.get(
        f"/evidence/{evidence_id}/signatures",
        params={"version_id": version_id},
        headers=signature_case["signer_headers"],
    )
    assert listed.status_code == 200
    assert len(listed.json()["signatures"]) == 1
    assert listed.json()["signatures"][0]["version_id"] == version_id

    verified = client.post(
        f"/evidence/{evidence_id}/signatures/{signature_id}/verify",
        headers=signature_case["signer_headers"],
    )
    assert verified.status_code == 200
    assert verified.json()["verification_status"] == "VALID"
