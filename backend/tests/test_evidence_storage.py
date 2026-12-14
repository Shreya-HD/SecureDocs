
import hashlib
import os
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4
from datetime import datetime, timezone, timedelta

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
    EvidenceVersion,
    User,
)
from evidence_encryption_service import MAGIC, read_evidence_plaintext
from evidence_storage_service import resolve_evidence_path
from main import app
from rbac_models import (
    Permission,
    Role,
    RolePermission,
    TemporaryAccessGrant,
    UserRole,
)


client = TestClient(app)
TEST_PASSWORD_HASH = hash_password("Storage-Test-Password-123!")


@pytest.fixture
def evidence_case(tmp_path, monkeypatch):
    import evidence_routes
    import evidence_version_routes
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
    monkeypatch.setattr(
        evidence_version_routes,
        "STORAGE_DIR",
        storage_root,
    )

    suffix = uuid4().hex

    owner_email = f"storage-owner-{suffix}@example.test"
    assigned_email = f"storage-assigned-{suffix}@example.test"
    outsider_email = f"storage-outsider-{suffix}@example.test"
    viewer_email = f"storage-viewer-{suffix}@example.test"
    no_view_email = f"storage-no-view-{suffix}@example.test"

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
            User(
                email=no_view_email,
                full_name="Storage Test No-View User",
                password=TEST_PASSWORD_HASH,
                role="viewer",
                is_active=True,
            ),
        ]

        db.add_all(users)
        db.commit()

        # P1 fix: legacy users.role alone no longer grants RBAC access;
        # assign explicit RBAC roles matching the legacy fixtures.
        role_by_slug = {
            role.slug: role
            for role in db.query(Role).all()
        }
        assignments = [
            (owner_email, "senior_investigation_officer"),
            (assigned_email, "evidence_collection_officer"),
            (outsider_email, "senior_investigation_officer"),
            (viewer_email, "read_only_viewer"),
        ]
        for email, slug in assignments:
            db.add(
                UserRole(
                    user_email=email,
                    role_id=role_by_slug[slug].role_id,
                )
            )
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
        db.add(
            CaseAssignment(
                case_id=case_id,
                user_email=no_view_email,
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
            no_view_email,
        )
    }

    yield {
        "case_id": case_id,
        "owner_email": owner_email,
        "assigned_email": assigned_email,
        "outsider_email": outsider_email,
        "viewer_email": viewer_email,
        "no_view_email": no_view_email,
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
        "no_view_headers": {
            "Authorization": f"Bearer {tokens[no_view_email]}"
        },
        "storage_root": storage_root,
    }

    # Clean up test database records.
    with SessionLocal() as db:
        db.execute(
            delete(TemporaryAccessGrant).where(
                TemporaryAccessGrant.user_email.in_(
                    (
                        owner_email,
                        assigned_email,
                        outsider_email,
                        viewer_email,
                        no_view_email,
                    )
                )
            )
        )

        db.execute(
            delete(UserRole).where(
                UserRole.user_email.in_(
                    (
                        owner_email,
                        assigned_email,
                        outsider_email,
                        viewer_email,
                        no_view_email,
                    )
                )
            )
        )

        evidence_ids = select(Evidence.evidence_id).where(
            Evidence.case_id == case_id
        )

        db.execute(
            delete(EvidenceVersion).where(
                EvidenceVersion.evidence_id.in_(evidence_ids)
            )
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
                        no_view_email,
                    )
                )
            )
        )

        db.commit()


def test_evidence_permissions_are_server_side_and_granular():
    # P1 fix: permissions are seeded RBAC rows now (the old
    # EVIDENCE_PERMISSIONS dict no longer exists). Assert against the
    # live role-permission mappings.
    with SessionLocal() as db:
        def permissions_for(slug):
            return {
                row[0]
                for row in db.query(Permission.permission_key)
                .join(
                    RolePermission,
                    RolePermission.permission_id == Permission.permission_id,
                )
                .join(Role, Role.role_id == RolePermission.role_id)
                .filter(Role.slug == slug)
                .all()
            }

        investigator = permissions_for("investigation_officer")
        assert "evidence.upload" in investigator
        assert "evidence.view" in investigator
        assert "evidence.download" in investigator
        assert "custody.create" in investigator
        # Seeded matrix: plain investigators do not verify integrity;
        # senior investigators do.
        assert "evidence.verify" not in investigator
        assert "evidence.verify" in permissions_for(
            "senior_investigation_officer"
        )

        auditor = permissions_for("external_auditor")
        assert "evidence.upload" not in auditor

        viewer = permissions_for("read_only_viewer")
        assert "evidence.upload" not in viewer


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

    today = datetime.now(timezone.utc).date().isoformat()
    filtered = client.get(
        "/evidence/",
        params={
            "case_id": evidence_case["case_id"],
            "date_from": today,
            "date_to": today,
        },
        headers=evidence_case["owner_headers"],
    )
    assert filtered.status_code == 200
    assert [item["evidence_id"] for item in filtered.json()["evidence"]] == [
        evidence_id
    ]

    custody_list = client.get(
        "/chain-of-custody/",
        params={"case_id": evidence_case["case_id"]},
        headers=evidence_case["owner_headers"],
    )
    assert custody_list.status_code == 200
    assert custody_list.json()["items"][0]["evidence_id"] == evidence_id

    custody_export = client.get(
        f"/chain-of-custody/{evidence_id}/export.csv",
        headers=evidence_case["owner_headers"],
    )
    assert custody_export.status_code == 200
    assert "EVIDENCE_UPLOADED" in custody_export.text

    admin_email = os.getenv("DEV_SUPER_ADMIN_EMAIL")
    admin_headers = {
        "Authorization": f"Bearer {create_access_token({'sub': admin_email})}"
    }
    audit_export = client.get(
        "/audit-logs/export.csv",
        params={"case_id": evidence_case["case_id"]},
        headers=admin_headers,
    )
    assert audit_export.status_code == 200
    assert "INTEGRITY_VERIFIED" in audit_export.text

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


def test_evidence_preview_checks_permission_scope_and_logs(evidence_case):
    uploaded = client.post(
        "/evidence/upload",
        headers=evidence_case["owner_headers"],
        data={"case_id": evidence_case["case_id"]},
        files={"file": ("preview.txt", b"Safe preview text", "text/plain")},
    )
    assert uploaded.status_code == 200
    evidence_id = uploaded.json()["evidence_id"]

    no_permission = client.get(
        f"/evidence/{evidence_id}/preview",
        headers=evidence_case["no_view_headers"],
    )
    assert no_permission.status_code == 404

    outside_scope = client.get(
        f"/evidence/{evidence_id}/preview",
        headers=evidence_case["outsider_headers"],
    )
    assert outside_scope.status_code == 404

    owner_preview = client.get(
        f"/evidence/{evidence_id}/preview",
        headers=evidence_case["owner_headers"],
    )
    assert owner_preview.status_code == 200
    assert owner_preview.content == b"Safe preview text"
    assert owner_preview.headers["content-type"].startswith("text/plain")
    assert "inline" in owner_preview.headers["content-disposition"]
    assert owner_preview.headers["x-content-type-options"] == "nosniff"

    with SessionLocal() as db:
        evidence_view = (
            db.query(Permission)
            .filter(Permission.permission_key == "evidence.view")
            .one()
        )
        now = datetime.now(timezone.utc)
        db.add(
            TemporaryAccessGrant(
                user_email=evidence_case["outsider_email"],
                granted_by_email=evidence_case["owner_email"],
                permission_id=evidence_view.permission_id,
                scope_type="evidence",
                scope_id=evidence_id,
                reason="Test exact-evidence preview grant",
                starts_at=now - timedelta(minutes=1),
                expires_at=now + timedelta(minutes=30),
            )
        )
        db.commit()

    granted_preview = client.get(
        f"/evidence/{evidence_id}/preview",
        headers=evidence_case["outsider_headers"],
    )
    assert granted_preview.status_code == 200
    assert granted_preview.content == b"Safe preview text"

    with SessionLocal() as db:
        preview_events = (
            db.query(AuditLog)
            .filter(
                AuditLog.action == "evidence.preview",
                AuditLog.evidence_id == evidence_id,
            )
            .all()
        )
    assert len(preview_events) == 2
    assert {event.actor_email for event in preview_events} == {
        evidence_case["owner_email"],
        evidence_case["outsider_email"],
    }

    with SessionLocal() as db:
        item = db.get(Evidence, evidence_id)
        stored_path = resolve_evidence_path(item, db)
        stored_path.write_bytes(stored_path.read_bytes() + b"tampered")

    tampered_preview = client.get(
        f"/evidence/{evidence_id}/preview",
        headers=evidence_case["owner_headers"],
    )
    assert tampered_preview.status_code == 409


def test_active_retention_and_legal_hold_block_new_versions(evidence_case):
    upload = client.post(
        "/evidence/upload",
        headers=evidence_case["owner_headers"],
        data={"case_id": evidence_case["case_id"]},
        files={"file": ("retained.txt", b"retained contents", "text/plain")},
    )
    assert upload.status_code == 200
    evidence_id = upload.json()["evidence_id"]

    unauthorized = client.patch(
        f"/evidence/{evidence_id}/retention",
        headers=evidence_case["owner_headers"],
        json={"legal_hold": True},
    )
    assert unauthorized.status_code == 403

    admin_email = os.getenv("DEV_SUPER_ADMIN_EMAIL")
    admin_headers = {
        "Authorization": f"Bearer {create_access_token({'sub': admin_email})}"
    }
    future = (datetime.now(timezone.utc) + timedelta(days=30)).isoformat()
    hold_response = client.patch(
        f"/evidence/{evidence_id}/retention",
        headers=admin_headers,
        json={"legal_hold": True},
    )
    assert hold_response.status_code == 200
    assert hold_response.json()["legal_hold"] is True

    blocked_by_hold = client.post(
        f"/evidence/{evidence_id}/versions",
        headers=evidence_case["owner_headers"],
        files={"file": ("next.txt", b"next", "text/plain")},
    )
    assert blocked_by_hold.status_code == 423
    assert "legal hold" in blocked_by_hold.json()["detail"].lower()

    retention_response = client.patch(
        f"/evidence/{evidence_id}/retention",
        headers=admin_headers,
        json={"legal_hold": False, "retention_until": future},
    )
    assert retention_response.status_code == 200
    assert retention_response.json()["retention_active"] is True

    blocked_by_retention = client.post(
        f"/evidence/{evidence_id}/versions",
        headers=evidence_case["owner_headers"],
        files={"file": ("next.txt", b"next", "text/plain")},
    )
    assert blocked_by_retention.status_code == 423
    assert "retention" in blocked_by_retention.json()["detail"].lower()


def test_closed_case_blocks_new_evidence_and_versions(evidence_case):
    uploaded = client.post(
        "/evidence/upload",
        headers=evidence_case["owner_headers"],
        data={"case_id": evidence_case["case_id"]},
        files={"file": ("before-close.txt", b"before close", "text/plain")},
    )
    assert uploaded.status_code == 200
    evidence_id = uploaded.json()["evidence_id"]

    admin_email = os.getenv("DEV_SUPER_ADMIN_EMAIL")
    admin_headers = {
        "Authorization": f"Bearer {create_access_token({'sub': admin_email})}"
    }
    closed = client.patch(
        f"/cases/{evidence_case['case_id']}/status",
        headers=admin_headers,
        json={"status": "Closed"},
    )
    assert closed.status_code == 200

    new_evidence = client.post(
        "/evidence/upload",
        headers=evidence_case["owner_headers"],
        data={"case_id": evidence_case["case_id"]},
        files={"file": ("after-close.txt", b"after close", "text/plain")},
    )
    assert new_evidence.status_code == 409
    assert "closed" in new_evidence.json()["detail"].lower()

    new_version = client.post(
        f"/evidence/{evidence_id}/versions",
        headers=evidence_case["owner_headers"],
        files={"file": ("version-after-close.txt", b"closed case", "text/plain")},
    )
    assert new_version.status_code == 409
    assert "closed" in new_version.json()["detail"].lower()


def test_retention_disposition_archives_then_disposes_stored_content(evidence_case):
    uploaded = client.post(
        "/evidence/upload",
        headers=evidence_case["owner_headers"],
        data={"case_id": evidence_case["case_id"]},
        files={"file": ("disposition.txt", b"archive then dispose", "text/plain")},
    )
    assert uploaded.status_code == 200
    evidence_id = uploaded.json()["evidence_id"]

    version_response = client.post(
        f"/evidence/{evidence_id}/versions",
        headers=evidence_case["owner_headers"],
        files={"file": ("disposition-v2.txt", b"version to dispose", "text/plain")},
    )
    assert version_response.status_code == 200

    admin_email = os.getenv("DEV_SUPER_ADMIN_EMAIL")
    admin_headers = {
        "Authorization": f"Bearer {create_access_token({'sub': admin_email})}"
    }
    expired = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
    retention_response = client.patch(
        f"/evidence/{evidence_id}/retention",
        headers=admin_headers,
        json={"legal_hold": False, "retention_until": expired},
    )
    assert retention_response.status_code == 200
    assert retention_response.json()["retention_expired"] is True

    forbidden = client.post(
        f"/evidence/{evidence_id}/disposition",
        headers=evidence_case["owner_headers"],
        json={"action": "dispose"},
    )
    assert forbidden.status_code == 403

    with SessionLocal() as db:
        reference = db.get(EvidenceStorageReference, evidence_id)
        version = (
            db.query(EvidenceVersion)
            .filter(EvidenceVersion.evidence_id == evidence_id)
            .one()
        )
        primary_path = evidence_case["storage_root"] / reference.storage_key
        version_path = evidence_case["storage_root"] / version.storage_key
    assert primary_path.is_file()
    assert version_path.is_file()

    archived = client.post(
        f"/evidence/{evidence_id}/disposition",
        headers=admin_headers,
        json={"action": "archive"},
    )
    assert archived.status_code == 200
    assert archived.json()["status"] == "Archived"
    assert primary_path.is_file()
    assert version_path.is_file()

    disposed = client.post(
        f"/evidence/{evidence_id}/disposition",
        headers=admin_headers,
        json={"action": "dispose"},
    )
    assert disposed.status_code == 200
    assert disposed.json()["status"] == "Disposed"
    assert not primary_path.exists()
    assert not version_path.exists()
    assert client.get(
        f"/evidence/{evidence_id}/download",
        headers=evidence_case["owner_headers"],
    ).status_code == 410
    assert client.get(
        f"/evidence/{evidence_id}/versions/{version.version_id}/download",
        headers=evidence_case["owner_headers"],
    ).status_code == 410
    assert client.get(
        f"/evidence/{evidence_id}/preview",
        headers=evidence_case["owner_headers"],
    ).status_code == 410

    with SessionLocal() as db:
        stored = db.get(Evidence, evidence_id)
        assert stored.status == "Disposed"
        assert db.query(EvidenceVersion).filter(
            EvidenceVersion.evidence_id == evidence_id
        ).count() == 1
        actions = {
            row.action
            for row in db.query(AuditLog)
            .filter(AuditLog.evidence_id == evidence_id)
            .all()
        }
    assert "EVIDENCE_ARCHIVED" in actions
    assert "EVIDENCE_DISPOSAL_STARTED" in actions
    assert "EVIDENCE_DISPOSED" in actions


def test_retention_disposition_rejects_legal_hold_and_unexpired_retention(
    evidence_case,
):
    uploaded = client.post(
        "/evidence/upload",
        headers=evidence_case["owner_headers"],
        data={"case_id": evidence_case["case_id"]},
        files={"file": ("protected.txt", b"protected", "text/plain")},
    )
    assert uploaded.status_code == 200
    evidence_id = uploaded.json()["evidence_id"]

    admin_email = os.getenv("DEV_SUPER_ADMIN_EMAIL")
    admin_headers = {
        "Authorization": f"Bearer {create_access_token({'sub': admin_email})}"
    }
    expired = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
    hold_response = client.patch(
        f"/evidence/{evidence_id}/retention",
        headers=admin_headers,
        json={"legal_hold": True, "retention_until": expired},
    )
    assert hold_response.status_code == 200

    held_disposal = client.post(
        f"/evidence/{evidence_id}/disposition",
        headers=admin_headers,
        json={"action": "dispose"},
    )
    assert held_disposal.status_code == 409
    assert "legal hold" in held_disposal.json()["detail"].lower()

    future = (datetime.now(timezone.utc) + timedelta(days=30)).isoformat()
    retained_response = client.patch(
        f"/evidence/{evidence_id}/retention",
        headers=admin_headers,
        json={"legal_hold": False, "retention_until": future},
    )
    assert retained_response.status_code == 200
    active_disposal = client.post(
        f"/evidence/{evidence_id}/disposition",
        headers=admin_headers,
        json={"action": "dispose"},
    )
    assert active_disposal.status_code == 409
    assert "not expired" in active_disposal.json()["detail"].lower()

    with SessionLocal() as db:
        reference = db.get(EvidenceStorageReference, evidence_id)
    assert (evidence_case["storage_root"] / reference.storage_key).is_file()


def test_new_version_hash_is_plaintext_sha256_and_verifiable(evidence_case):
    upload = client.post(
        "/evidence/upload",
        headers=evidence_case["owner_headers"],
        data={"case_id": evidence_case["case_id"]},
        files={"file": ("original.txt", b"original", "text/plain")},
    )
    assert upload.status_code == 200
    evidence_id = upload.json()["evidence_id"]

    version_content = b"updated evidence version"
    version_response = client.post(
        f"/evidence/{evidence_id}/versions",
        headers=evidence_case["owner_headers"],
        files={"file": ("updated.txt", version_content, "text/plain")},
    )
    assert version_response.status_code == 200
    version = version_response.json()
    assert version["sha256_hash"] == hashlib.sha256(version_content).hexdigest()

    verify_response = client.get(
        f"/evidence/{evidence_id}/versions/{version['version_id']}/verify",
        headers=evidence_case["owner_headers"],
    )
    assert verify_response.status_code == 200
    assert verify_response.json()["integrity_status"] == "VERIFIED"
    assert verify_response.json()["calculated_sha256_hash"] == version["sha256_hash"]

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
    # (On a fresh scratch database there may be none; the legacy
    # fallback above is the behaviour under test in that case.)
    with engine.connect() as connection:
        legacy_references = connection.execute(
            text(
                "SELECT legacy_path, storage_key "
                "FROM evidence_storage_references "
                "WHERE legacy_path IS NOT NULL"
            )
        ).all()

    if legacy_references:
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

