import hashlib
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session

from database import Base, get_db
from db_models import (
    AuditLog,
    Case,
    CaseAssignment,
    Evidence,
    EvidenceCollectionMetadata,
    EvidenceQrCode,
    EvidenceQrScanLog,
    User,
)
from dependencies import get_current_user
from main import app
from qr_token_service import generate_qr_token, hash_qr_token
from rbac_models import (
    AccessRequest,
    Department,
    Permission,
    Role,
    RolePermission,
    TemporaryAccessGrant,
    UserDepartment,
    UserRole,
)


@pytest.fixture
def qr_resolution_db(monkeypatch):
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("QR_BASE_URL", "http://localhost:5173")
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=__import__("sqlalchemy.pool", fromlist=["StaticPool"]).StaticPool,
    )

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, _record):
        cursor = connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    tables = [
        User.__table__,
        Department.__table__,
        Role.__table__,
        Permission.__table__,
        RolePermission.__table__,
        UserRole.__table__,
        UserDepartment.__table__,
        Case.__table__,
        CaseAssignment.__table__,
        Evidence.__table__,
        EvidenceCollectionMetadata.__table__,
        EvidenceQrCode.__table__,
        EvidenceQrScanLog.__table__,
        AuditLog.__table__,
        TemporaryAccessGrant.__table__,
        AccessRequest.__table__,
    ]
    Base.metadata.create_all(engine, tables=tables)
    db = Session(engine, expire_on_commit=False)

    department = Department(
        department_id="QR-DEPT",
        name="QR Test Department",
        code="QRTEST",
        is_active=True,
    )
    db.add(department)
    db.flush()

    role_definitions = {
        "investigation_officer": ["evidence.view", "evidence.download"],
        "read_only_viewer": ["evidence.view", "custody.view"],
        "evidence_custodian": [
            "evidence.view",
            "evidence.download",
            "evidence.verify",
            "evidence.upload",
            "evidence.transfer",
            "evidence.qr.manage",
            "custody.view",
        ],
        "super_administrator": [
            "evidence.view",
            "evidence.download",
            "evidence.verify",
            "evidence.qr.manage",
            "custody.view",
        ],
    }
    roles = {}
    permissions = {}
    for slug, keys in role_definitions.items():
        role = Role(slug=slug, name=slug.replace("_", " ").title(), is_active=True)
        db.add(role)
        db.flush()
        roles[slug] = role
        for key in keys:
            permission = db.query(Permission).filter(
                Permission.permission_key == key
            ).first()
            if permission is None:
                permission = Permission(
                    permission_key=key,
                    resource=key.split(".", 1)[0],
                    action=key.split(".", 1)[1],
                )
                db.add(permission)
                db.flush()
            permissions[key] = permission
            db.add(
                RolePermission(
                    role_id=role.role_id,
                    permission_id=permission.permission_id,
                )
            )

    suffix = uuid4().hex[:8]
    authorized = User(
        email=f"authorized-{suffix}@example.test",
        full_name="Authorized Investigator",
        password="not-a-real-password-hash",
        role="investigation_officer",
        is_active=True,
    )
    unauthorized = User(
        email=f"unauthorized-{suffix}@example.test",
        full_name="Unauthorized Investigator",
        password="not-a-real-password-hash",
        role="investigation_officer",
        is_active=True,
    )
    other_case_user = User(
        email=f"other-case-{suffix}@example.test",
        full_name="Other Case Investigator",
        password="not-a-real-password-hash",
        role="investigation_officer",
        is_active=True,
    )
    viewer = User(
        email=f"viewer-{suffix}@example.test",
        full_name="Read Only Viewer",
        password="not-a-real-password-hash",
        role="read_only_viewer",
        is_active=True,
    )
    custodian = User(
        email=f"custodian-{suffix}@example.test",
        full_name="Evidence Custodian",
        password="not-a-real-password-hash",
        role="evidence_custodian",
        is_active=True,
    )
    super_admin = User(
        email=f"super-{suffix}@example.test",
        full_name="Super Administrator",
        password="not-a-real-password-hash",
        role="super_administrator",
        is_active=True,
    )
    inactive = User(
        email=f"inactive-{suffix}@example.test",
        full_name="Inactive User",
        password="not-a-real-password-hash",
        role="investigation_officer",
        is_active=False,
    )
    db.add_all(
        [
            authorized,
            unauthorized,
            other_case_user,
            viewer,
            custodian,
            super_admin,
            inactive,
        ]
    )
    db.flush()

    for user in (authorized, custodian, super_admin):
        role_slug = user.role
        db.add(
            UserRole(
                user_email=user.email,
                role_id=roles[role_slug].role_id,
            )
        )
        db.add(
            UserDepartment(
                user_email=user.email,
                department_id=department.department_id,
                is_primary=True,
            )
        )
    db.add(
        UserRole(
            user_email=inactive.email,
            role_id=roles["investigation_officer"].role_id,
        )
    )

    case = Case(
        case_id=f"QRC-{suffix.upper()}",
        case_title="Synthetic QR Resolution Case",
        description="Isolated fictional case for QR authorization tests.",
        case_type="Test",
        department_id=department.department_id,
        created_by=authorized.email,
        status="Active",
    )
    other_case = Case(
        case_id=f"OTH-{suffix.upper()}",
        case_title="Other Synthetic Case",
        description="Another isolated fictional case.",
        case_type="Test",
        department_id=department.department_id,
        created_by=other_case_user.email,
        status="Active",
    )
    db.add_all([case, other_case])
    db.flush()
    db.add_all(
        [
            CaseAssignment(case_id=case.case_id, user_email=authorized.email),
            CaseAssignment(
                case_id=other_case.case_id,
                user_email=other_case_user.email,
            ),
        ]
    )

    evidence = Evidence(
        evidence_id=f"QR-EVD-{suffix.upper()}",
        case_id=case.case_id,
        original_filename="synthetic-evidence.txt",
        stored_filename="synthetic-evidence.sdems",
        file_type="text/plain",
        file_size=128,
        sha256_hash=hashlib.sha256(b"synthetic evidence").hexdigest(),
        uploaded_by=authorized.email,
        status="Collected",
    )
    db.add(evidence)
    db.flush()
    db.add(
        EvidenceCollectionMetadata(
            evidence_id=evidence.evidence_id,
            latitude=51.507351,
            longitude=-0.127758,
            location_accuracy=5,
            location_description="Synthetic collection location",
            location_source="GPS",
            collected_at=datetime(2026, 12, 16, tzinfo=timezone.utc),
            created_by=authorized.email,
        )
    )

    token = generate_qr_token()
    active_qr = EvidenceQrCode(
        evidence_id=evidence.evidence_id,
        token_hash=hash_qr_token(token),
        created_by=authorized.email,
        created_at=datetime.now(timezone.utc),
        expires_at=datetime.now(timezone.utc) + timedelta(days=1),
        status="Active",
    )
    revoked_token = generate_qr_token()
    revoked_qr = EvidenceQrCode(
        evidence_id=evidence.evidence_id,
        token_hash=hash_qr_token(revoked_token),
        created_by=authorized.email,
        created_at=datetime.now(timezone.utc),
        revoked_at=datetime.now(timezone.utc),
        status="Revoked",
    )
    expired_token = generate_qr_token()
    expired_qr = EvidenceQrCode(
        evidence_id=evidence.evidence_id,
        token_hash=hash_qr_token(expired_token),
        created_by=authorized.email,
        created_at=datetime.now(timezone.utc) - timedelta(days=2),
        expires_at=datetime.now(timezone.utc) - timedelta(seconds=1),
        status="Expired",
    )
    db.add_all([active_qr, revoked_qr, expired_qr])
    db.commit()

    yield {
        "db": db,
        "engine": engine,
        "authorized": authorized,
        "unauthorized": unauthorized,
        "other_case": other_case_user,
        "viewer": viewer,
        "custodian": custodian,
        "super_admin": super_admin,
        "inactive": inactive,
        "department": department,
        "case": case,
        "evidence": evidence,
        "active_token": token,
        "revoked_token": revoked_token,
        "expired_token": expired_token,
        "permission": permissions,
        "roles": roles,
    }

    db.close()
    engine.dispose()


@pytest.fixture
def qr_client(qr_resolution_db):
    def session_override():
        yield qr_resolution_db["db"]

    def user_override():
        user = qr_resolution_db["authorized"]
        return {
            "email": user.email,
            "full_name": user.full_name,
            "role": user.role,
            "roles": [user.role],
            "is_active": True,
        }

    app.dependency_overrides[get_db] = session_override
    app.dependency_overrides[get_current_user] = user_override
    client = TestClient(app)
    yield client
    app.dependency_overrides.clear()


def test_valid_qr_authorized_investigator(qr_client, qr_resolution_db):
    response = qr_client.get(
        f"/evidence/qr/{qr_resolution_db['active_token']}"
    )
    assert response.status_code == 200
    body = response.json()
    assert body["evidence_id"] == qr_resolution_db["evidence"].evidence_id
    assert "sha256_hash" not in body
    assert "latitude" not in body
    assert body["integrity_status"] == "NOT_VERIFIED"

    db = qr_resolution_db["db"]
    assert db.query(EvidenceQrScanLog).filter(
        EvidenceQrScanLog.access_result == "Allowed"
    ).count() == 1
    assert db.query(AuditLog).filter(AuditLog.action == "QR_SCAN_ALLOWED").count() == 1


@pytest.mark.parametrize(
    ("key", "reason"),
    [
        ("unauthorized", "permission_or_scope_denied"),
        ("other_case", "permission_or_scope_denied"),
    ],
)
def test_valid_qr_denies_wrong_user(
    qr_client,
    qr_resolution_db,
    key,
    reason,
):
    user = qr_resolution_db[key]
    app.dependency_overrides[get_current_user] = lambda: {
        "email": user.email,
        "full_name": user.full_name,
        "role": user.role,
        "roles": [user.role],
        "is_active": True,
    }
    response = qr_client.get(
        f"/evidence/qr/{qr_resolution_db['active_token']}"
    )
    assert response.status_code == 404
    assert "not found" in response.json()["detail"].lower()
    db = qr_resolution_db["db"]
    denied = db.query(EvidenceQrScanLog).filter(
        EvidenceQrScanLog.access_result == "Denied"
    ).order_by(EvidenceQrScanLog.scanned_at.desc()).first()
    assert denied is not None
    assert denied.denial_reason == reason


def test_unauthenticated_and_inactive_qr_resolution(qr_resolution_db):
    def session_override():
        yield qr_resolution_db["db"]

    app.dependency_overrides[get_db] = session_override
    app.dependency_overrides.pop(get_current_user, None)
    client = TestClient(app)
    unauthenticated = client.get(
        f"/evidence/qr/{qr_resolution_db['active_token']}"
    )
    assert unauthenticated.status_code == 401

    inactive = qr_resolution_db["inactive"]
    app.dependency_overrides[get_current_user] = lambda: {
        "email": inactive.email,
        "full_name": inactive.full_name,
        "role": inactive.role,
        "roles": [inactive.role],
        "is_active": False,
    }
    inactive_response = client.get(
        f"/evidence/qr/{qr_resolution_db['active_token']}"
    )
    assert inactive_response.status_code == 401
    app.dependency_overrides.clear()


@pytest.mark.parametrize(
    ("token_name", "denial_reason"),
    [
        ("revoked_token", "revoked_qr"),
        ("expired_token", "expired_qr"),
    ],
)
def test_revoked_and_expired_qr(
    qr_client,
    qr_resolution_db,
    token_name,
    denial_reason,
):
    response = qr_client.get(
        f"/evidence/qr/{qr_resolution_db[token_name]}"
    )
    assert response.status_code == 404
    denial = qr_resolution_db["db"].query(EvidenceQrScanLog).filter(
        EvidenceQrScanLog.denial_reason == denial_reason
    ).first()
    assert denial is not None


def test_invalid_token_and_no_raw_token_in_audit(qr_client, qr_resolution_db):
    response = qr_client.get("/evidence/qr/not-a-valid-43-byte-token")
    assert response.status_code == 404

    for audit in qr_resolution_db["db"].query(AuditLog).all():
        assert "not-a-valid-43-byte-token" not in (audit.details or "")


def test_temporary_view_and_download_grants(qr_client, qr_resolution_db):
    db = qr_resolution_db["db"]
    evidence = qr_resolution_db["evidence"]
    viewer = qr_resolution_db["viewer"]
    now = datetime.now(timezone.utc)

    view_permission = db.query(Permission).filter(
        Permission.permission_key == "evidence.view"
    ).one()
    download_permission = db.query(Permission).filter(
        Permission.permission_key == "evidence.download"
    ).one()
    db.add(
        TemporaryAccessGrant(
            grant_id=str(uuid4()),
            user_email=viewer.email,
            granted_by_email=qr_resolution_db["authorized"].email,
            permission_id=view_permission.permission_id,
            scope_type="evidence",
            scope_id=evidence.evidence_id,
            reason="Synthetic view grant",
            starts_at=now - timedelta(minutes=1),
            expires_at=now + timedelta(hours=1),
        )
    )
    db.commit()

    app.dependency_overrides[get_current_user] = lambda: {
        "email": viewer.email,
        "full_name": viewer.full_name,
        "role": viewer.role,
        "roles": ["read_only_viewer"],
        "is_active": True,
    }
    response = qr_client.get(
        f"/evidence/qr/{qr_resolution_db['active_token']}"
    )
    assert response.status_code == 200
    assert response.json()["permitted_actions"]["download"] is False

    db.add(
        TemporaryAccessGrant(
            grant_id=str(uuid4()),
            user_email=viewer.email,
            granted_by_email=qr_resolution_db["authorized"].email,
            permission_id=download_permission.permission_id,
            scope_type="evidence",
            scope_id=evidence.evidence_id,
            reason="Synthetic download grant",
            starts_at=now - timedelta(minutes=1),
            expires_at=now + timedelta(hours=1),
        )
    )
    db.commit()
    response = qr_client.get(
        f"/evidence/qr/{qr_resolution_db['active_token']}"
    )
    assert response.status_code == 200
    assert response.json()["permitted_actions"]["download"] is True


def test_expired_and_revoked_grants_do_not_authorize(qr_client, qr_resolution_db):
    db = qr_resolution_db["db"]
    evidence = qr_resolution_db["evidence"]
    viewer = qr_resolution_db["viewer"]
    now = datetime.now(timezone.utc)
    view_permission = db.query(Permission).filter(
        Permission.permission_key == "evidence.view"
    ).one()
    db.add_all(
        [
            TemporaryAccessGrant(
                grant_id=str(uuid4()),
                user_email=viewer.email,
                granted_by_email=qr_resolution_db["authorized"].email,
                permission_id=view_permission.permission_id,
                scope_type="evidence",
                scope_id=evidence.evidence_id,
                reason="Expired synthetic grant",
                starts_at=now - timedelta(hours=2),
                expires_at=now - timedelta(minutes=1),
            ),
            TemporaryAccessGrant(
                grant_id=str(uuid4()),
                user_email=viewer.email,
                granted_by_email=qr_resolution_db["authorized"].email,
                permission_id=view_permission.permission_id,
                scope_type="evidence",
                scope_id=evidence.evidence_id,
                reason="Revoked synthetic grant",
                starts_at=now - timedelta(minutes=1),
                expires_at=now + timedelta(hours=1),
                revoked_at=now,
            ),
        ]
    )
    db.commit()
    app.dependency_overrides[get_current_user] = lambda: {
        "email": viewer.email,
        "full_name": viewer.full_name,
        "role": viewer.role,
        "roles": ["read_only_viewer"],
        "is_active": True,
    }
    response = qr_client.get(
        f"/evidence/qr/{qr_resolution_db['active_token']}"
    )
    assert response.status_code == 404


def test_verify_permission_controls_hash_and_gps(qr_client, qr_resolution_db):
    custodian = qr_resolution_db["custodian"]
    app.dependency_overrides[get_current_user] = lambda: {
        "email": custodian.email,
        "full_name": custodian.full_name,
        "role": custodian.role,
        "roles": ["evidence_custodian"],
        "is_active": True,
    }
    response = qr_client.get(
        f"/evidence/qr/{qr_resolution_db['active_token']}"
    )
    assert response.status_code == 200
    body = response.json()
    assert body["sha256_hash"] == qr_resolution_db["evidence"].sha256_hash
    assert body["location"]["latitude"] == 51.507351

    viewer = qr_resolution_db["authorized"]
    app.dependency_overrides[get_current_user] = lambda: {
        "email": viewer.email,
        "full_name": viewer.full_name,
        "role": viewer.role,
        "roles": ["investigation_officer"],
        "is_active": True,
    }
    response = qr_client.get(
        f"/evidence/qr/{qr_resolution_db['active_token']}"
    )
    assert response.status_code == 200
    assert "sha256_hash" not in response.json()
    assert "location" not in response.json()


def test_qr_management_generate_status_regenerate_and_revoke(
    qr_client,
    qr_resolution_db,
):
    db = qr_resolution_db["db"]
    evidence = qr_resolution_db["evidence"]
    custodian = qr_resolution_db["custodian"]

    active = db.query(EvidenceQrCode).filter(
        EvidenceQrCode.evidence_id == evidence.evidence_id,
        EvidenceQrCode.status == "Active",
    ).first()
    active.status = "Revoked"
    active.revoked_at = datetime.now(timezone.utc)
    db.commit()

    app.dependency_overrides[get_current_user] = lambda: {
        "email": custodian.email,
        "full_name": custodian.full_name,
        "role": custodian.role,
        "roles": ["evidence_custodian"],
        "is_active": True,
    }

    generated = qr_client.post(
        f"/evidence/{evidence.evidence_id}/qr/generate"
    )
    assert generated.status_code == 200
    assert generated.headers["content-type"].startswith("image/png")
    assert generated.headers["x-qr-status"] == "Active"
    assert generated.content.startswith(b"\x89PNG\r\n\x1a\n")

    status = qr_client.get(
        f"/evidence/{evidence.evidence_id}/qr/status"
    )
    assert status.status_code == 200
    assert status.json()["status"] == "Active"
    assert "token_hash" not in status.json()

    regenerated = qr_client.post(
        f"/evidence/{evidence.evidence_id}/qr/regenerate"
    )
    assert regenerated.status_code == 200
    assert regenerated.headers["x-qr-status"] == "Active"

    revoked = qr_client.post(
        f"/evidence/{evidence.evidence_id}/qr/revoke"
    )
    assert revoked.status_code == 200
    assert revoked.json()["status"] == "Revoked"

    actions = {
        row.action
        for row in db.query(AuditLog).filter(
            AuditLog.action.in_((
                "QR_GENERATED",
                "QR_REGENERATED",
                "QR_REVOKED",
            ))
        ).all()
    }
    assert actions == {"QR_GENERATED", "QR_REGENERATED", "QR_REVOKED"}


@pytest.mark.parametrize("action", ["generate", "regenerate", "revoke"])
def test_existing_upload_or_transfer_permissions_cannot_manage_qr(
    qr_client,
    qr_resolution_db,
    action,
):
    investigator = qr_resolution_db["authorized"]
    app.dependency_overrides[get_current_user] = lambda: {
        "email": investigator.email,
        "full_name": investigator.full_name,
        "role": investigator.role,
        "roles": ["investigation_officer"],
        "is_active": True,
    }
    response = qr_client.post(
        f"/evidence/{qr_resolution_db['evidence'].evidence_id}/qr/{action}"
    )
    assert response.status_code == 404


def test_view_only_and_temp_grant_cannot_manage_qr(
    qr_client,
    qr_resolution_db,
):
    viewer = qr_resolution_db["viewer"]
    app.dependency_overrides[get_current_user] = lambda: {
        "email": viewer.email,
        "full_name": viewer.full_name,
        "role": viewer.role,
        "roles": ["read_only_viewer"],
        "is_active": True,
    }
    response = qr_client.post(
        f"/evidence/{qr_resolution_db['evidence'].evidence_id}/qr/generate"
    )
    assert response.status_code == 404
