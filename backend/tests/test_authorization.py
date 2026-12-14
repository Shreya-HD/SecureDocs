"""P1 authorization tests.

Throwaway users are created directly in the local scratch database
(backend/.env -> securedocs_dev), exercised through the real FastAPI
app via TestClient, and deleted afterwards. Covers HTTP 401/403
denials and authorized 200s across roles for the P1 gates:

- /database-test requires security.manage
- /users/* requires users.view / roles.view / users.assign_roles /
  users.deactivate (no longer slug-only)
- /registration-requests/pending requires users.view
- custody timeline requires custody.view (+ evidence scope)
- /audit-logs/ is department-scoped for non-Super-Admins
- /access-requests/mine requires access_requests.create
- case creation requires cases.create + a primary department
"""

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from auth import create_access_token, hash_password
from database import SessionLocal
from db_models import AuditLog, Case, CaseAssignment, User
from main import app
from rbac_models import (
    Department,
    RegistrationRequest,
    Role,
    UserDepartment,
    UserRole,
)

client = TestClient(app)
PASSWORD = "PytestUser-2026!"
PASSWORD_HASH = hash_password(PASSWORD)

LEGACY_ROLE_MAP = {
    "investigation_officer": "investigator",
    "evidence_collection_officer": "authorized_officer",
    "external_auditor": "auditor",
    "read_only_viewer": "viewer",
}


class UserFactory:
    def __init__(self):
        self.emails = []
        self.case_ids = []

    def make(self, role_slug, with_inv_department=False):
        email = f"pytest-{role_slug}-{uuid4().hex[:8]}@test.com"
        with SessionLocal() as db:
            role = db.query(Role).filter(Role.slug == role_slug).first()
            assert role is not None, f"role not seeded: {role_slug}"
            db.add(
                User(
                    email=email,
                    full_name=f"Pytest {role_slug}",
                    password=PASSWORD_HASH,
                    role=LEGACY_ROLE_MAP.get(role_slug, role_slug),
                    is_active=True,
                )
            )
            db.flush()
            db.add(UserRole(user_email=email, role_id=role.role_id))
            if with_inv_department:
                dept = (
                    db.query(Department)
                    .filter(Department.code == "INV")
                    .first()
                )
                assert dept is not None, "INV department not seeded"
                db.add(
                    UserDepartment(
                        user_email=email,
                        department_id=dept.department_id,
                        is_primary=True,
                    )
                )
            db.commit()
        self.emails.append(email)
        return email

    def headers(self, email):
        return {"Authorization": f"Bearer {create_access_token({'sub': email})}"}

    def cleanup(self):
        with SessionLocal() as db:
            if self.case_ids:
                db.query(AuditLog).filter(
                    AuditLog.case_id.in_(self.case_ids)
                ).delete(synchronize_session=False)
                db.query(CaseAssignment).filter(
                    CaseAssignment.case_id.in_(self.case_ids)
                ).delete(synchronize_session=False)
                db.query(Case).filter(
                    Case.case_id.in_(self.case_ids)
                ).delete(synchronize_session=False)
            if self.emails:
                db.query(AuditLog).filter(
                    AuditLog.actor_email.in_(self.emails)
                ).delete(synchronize_session=False)
                db.query(RegistrationRequest).filter(
                    RegistrationRequest.user_email.in_(self.emails)
                ).delete(synchronize_session=False)
                db.query(UserDepartment).filter(
                    UserDepartment.user_email.in_(self.emails)
                ).delete(synchronize_session=False)
                db.query(UserRole).filter(
                    UserRole.user_email.in_(self.emails)
                ).delete(synchronize_session=False)
                db.query(User).filter(
                    User.email.in_(self.emails)
                ).delete(synchronize_session=False)
            db.commit()


@pytest.fixture
def factory():
    f = UserFactory()
    yield f
    f.cleanup()


def super_headers():
    import os

    email = os.getenv("DEV_SUPER_ADMIN_EMAIL")
    return {
        "Authorization": f"Bearer {create_access_token({'sub': email})}"
    }


# ----------------------------------------------------------------------
# /database-test lockdown
# ----------------------------------------------------------------------

def test_database_test_requires_authentication():
    response = client.get("/database-test")
    assert response.status_code == 401


def test_database_test_forbidden_without_security_manage(factory):
    email = factory.make("read_only_viewer")
    response = client.get("/database-test", headers=factory.headers(email))
    assert response.status_code == 403


def test_database_test_allowed_for_super_admin():
    response = client.get("/database-test", headers=super_headers())
    assert response.status_code == 200


# ----------------------------------------------------------------------
# /users permission enforcement (users.* replacing slug-only gate)
# ----------------------------------------------------------------------

def test_users_view_permission(factory):
    sysadmin = factory.make("system_administrator")
    viewer = factory.make("read_only_viewer")

    ok = client.get("/users/", headers=factory.headers(sysadmin))
    assert ok.status_code == 200

    denied = client.get("/users/", headers=factory.headers(viewer))
    assert denied.status_code == 403


def test_roles_view_permission(factory):
    sysadmin = factory.make("system_administrator")
    viewer = factory.make("read_only_viewer")

    assert client.get(
        "/users/roles", headers=factory.headers(sysadmin)
    ).status_code == 200
    assert client.get(
        "/users/roles", headers=factory.headers(viewer)
    ).status_code == 403


def test_assign_roles_requires_users_assign_roles(factory):
    sysadmin = factory.make("system_administrator")
    target = factory.make("read_only_viewer")
    viewer = factory.make("read_only_viewer")

    payload = {"role_slugs": ["evidence_custodian"]}
    allowed = client.put(
        f"/users/{target}/roles",
        json=payload,
        headers=factory.headers(sysadmin),
    )
    assert allowed.status_code == 200

    denied = client.put(
        f"/users/{target}/roles",
        json=payload,
        headers=factory.headers(viewer),
    )
    assert denied.status_code == 403


def test_registration_pending_requires_users_view(factory):
    sysadmin = factory.make("system_administrator")
    viewer = factory.make("read_only_viewer")

    assert client.get(
        "/registration-requests/pending",
        headers=factory.headers(sysadmin),
    ).status_code == 200
    assert client.get(
        "/registration-requests/pending",
        headers=factory.headers(viewer),
    ).status_code == 403


# ----------------------------------------------------------------------
# Custody timeline: custody.view gate before existence/scope (404)
# ----------------------------------------------------------------------

def test_custody_timeline_requires_custody_view(factory):
    # data_protection_officer has neither evidence.view nor custody.view.
    dpo = factory.make("data_protection_officer")
    response = client.get(
        "/chain-of-custody/EVD-DOES-NOT-EXIST",
        headers=factory.headers(dpo),
    )
    assert response.status_code == 403

    # read_only_viewer holds custody.view but has no scope -> hidden 404.
    viewer = factory.make("read_only_viewer")
    response = client.get(
        "/chain-of-custody/EVD-DOES-NOT-EXIST",
        headers=factory.headers(viewer),
    )
    assert response.status_code == 404


def test_custody_timeline_requires_authentication():
    response = client.get("/chain-of-custody/EVD-DOES-NOT-EXIST")
    assert response.status_code == 401


# ----------------------------------------------------------------------
# Audit log scoping
# ----------------------------------------------------------------------

def test_audit_logs_scoped_for_non_super_admin(factory):
    # Fresh DPO user: holds audit.view, no department, no actions yet.
    dpo = factory.make("data_protection_officer")
    response = client.get("/audit-logs/", headers=factory.headers(dpo))
    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] == 0
    assert payload["items"] == []

    # Super Administrator still sees the global log.
    response = client.get("/audit-logs/", headers=super_headers())
    assert response.status_code == 200
    assert response.json()["total"] > 0


def test_audit_logs_require_permission(factory):
    viewer = factory.make("read_only_viewer")
    response = client.get("/audit-logs/", headers=factory.headers(viewer))
    assert response.status_code == 403


# ----------------------------------------------------------------------
# Access requests: /mine requires access_requests.create
# ----------------------------------------------------------------------

def test_access_requests_mine_permission(factory):
    # forensic_examiner is not seeded with access_requests.create.
    examiner = factory.make("forensic_examiner")
    denied = client.get(
        "/access-requests/mine", headers=factory.headers(examiner)
    )
    assert denied.status_code == 403

    officer = factory.make("investigation_officer")
    allowed = client.get(
        "/access-requests/mine", headers=factory.headers(officer)
    )
    assert allowed.status_code == 200
    assert allowed.json() == []


def test_access_grant_listing_requires_review_permission(factory):
    viewer = factory.make("read_only_viewer")
    denied = client.get(
        "/access-requests/grants",
        headers=factory.headers(viewer),
    )
    assert denied.status_code == 403

    department_head = factory.make("department_head", with_inv_department=True)
    allowed = client.get(
        "/access-requests/grants",
        headers=factory.headers(department_head),
    )
    assert allowed.status_code == 200
    assert isinstance(allowed.json()["items"], list)


# ----------------------------------------------------------------------
# Case creation: permission + primary department
# ----------------------------------------------------------------------

CASE_PAYLOAD = {
    "case_title": "Pytest authorization case",
    "description": "Created by pytest authorization tests.",
    "case_type": "Cybercrime",
    "assigned_users": [],
}


def test_case_creation_denied_without_cases_create(factory):
    viewer = factory.make("read_only_viewer")
    response = client.post(
        "/cases/", json=CASE_PAYLOAD, headers=factory.headers(viewer)
    )
    assert response.status_code == 403


def test_case_creation_denied_without_primary_department(factory):
    officer = factory.make("investigation_officer")
    response = client.post(
        "/cases/", json=CASE_PAYLOAD, headers=factory.headers(officer)
    )
    assert response.status_code == 403


def test_case_creation_allowed_with_permission_and_department(factory):
    officer = factory.make("investigation_officer", with_inv_department=True)
    response = client.post(
        "/cases/", json=CASE_PAYLOAD, headers=factory.headers(officer)
    )
    assert response.status_code == 200
    case_id = response.json()["case_id"]
    factory.case_ids.append(case_id)

    listing = client.get("/cases/", headers=factory.headers(officer))
    assert listing.status_code == 200
    data = listing.json()
    cases = data["cases"] if isinstance(data, dict) else data
    assert case_id in [c["case_id"] for c in cases]
