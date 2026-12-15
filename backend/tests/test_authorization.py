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

import json
import os
import re
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from auth import create_access_token, hash_password
from database import SessionLocal
from db_models import AuditLog, Case, CaseAssignment, Evidence, User
from main import app
from rbac_models import (
    AccessRequest,
    AccessRequestApproval,
    Department,
    EmailVerificationCode,
    Permission,
    RegistrationRequest,
    Role,
    TemporaryAccessGrant,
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
        self.access_request_ids = []

    def make(self, role_slug, with_inv_department=False, department_code=None):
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
            if with_inv_department or department_code:
                dept = (
                    db.query(Department)
                    .filter(
                        Department.code
                        == (department_code or "INV")
                    )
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
            if self.access_request_ids:
                for request_id in self.access_request_ids:
                    db.query(AuditLog).filter(
                        AuditLog.details.contains(request_id)
                    ).delete(synchronize_session=False)
                db.query(TemporaryAccessGrant).filter(
                    TemporaryAccessGrant.access_request_id.in_(
                        self.access_request_ids
                    )
                ).delete(synchronize_session=False)
                db.query(AccessRequestApproval).filter(
                    AccessRequestApproval.request_id.in_(
                        self.access_request_ids
                    )
                ).delete(synchronize_session=False)
                db.query(AccessRequest).filter(
                    AccessRequest.request_id.in_(self.access_request_ids)
                ).delete(synchronize_session=False)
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
                db.query(EmailVerificationCode).filter(
                    EmailVerificationCode.email.in_(self.emails)
                ).delete(synchronize_session=False)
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


def capture_otp_delivery(monkeypatch):
    import email_verification_service

    delivered = []

    def capture_email(recipient, subject, html_content, text_content=None):
        delivered.append(
            {
                "recipient": recipient,
                "text": text_content or "",
            }
        )
        return {"provider": "test", "status": "accepted"}

    monkeypatch.setattr(email_verification_service, "send_email", capture_email)
    return delivered


def delivered_code(delivered):
    assert delivered
    match = re.search(r"\b\d{6}\b", delivered[-1]["text"])
    assert match
    return match.group(0)


def create_registration_request(user_email, role_slug, department_code):
    with SessionLocal() as db:
        role = db.query(Role).filter(Role.slug == role_slug).one()
        department = db.query(Department).filter(
            Department.code == department_code
        ).one()
        registration = RegistrationRequest(
            user_email=user_email,
            employee_id=f"EMP-{uuid4().hex[:8]}",
            requested_role_id=role.role_id,
            requested_department_id=department.department_id,
            status="pending",
            email_verified_at=datetime.now(timezone.utc),
        )
        db.add(registration)
        db.commit()
        return registration.request_id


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


def test_system_status_requires_settings_view(factory):
    department_head = factory.make("department_head", with_inv_department=True)
    denied = client.get(
        "/settings/system-status",
        headers=factory.headers(department_head),
    )
    assert denied.status_code == 403

    system_admin = factory.make("system_administrator")
    allowed = client.get(
        "/settings/system-status",
        headers=factory.headers(system_admin),
    )
    assert allowed.status_code == 200
    data = allowed.json()
    assert data["encryption_enabled"] is True
    assert data["storage"]["backend"] == "local"
    assert data["retention_enforcement_active"] is True
    assert data["counts"]["roles"] > 0
    assert "secret" not in str(data).lower()


def test_profile_includes_role_details_departments_and_permissions(factory):
    user = factory.make("investigation_officer", with_inv_department=True)
    response = client.get("/profile", headers=factory.headers(user))
    assert response.status_code == 200
    profile = response.json()["user"]
    assert profile["role_details"][0]["slug"] == "investigation_officer"
    assert profile["departments"][0]["code"] == "INV"
    assert "settings.view" in profile["permissions"]


def test_authenticated_user_can_change_password(factory, monkeypatch):
    capture_otp_delivery(monkeypatch)
    user = factory.make("investigation_officer")
    previous_session = factory.headers(user)
    changed_password = "Updated-P4-Password-2026!"
    wrong_current_password = client.post(
        "/auth/change-password",
        headers=factory.headers(user),
        json={
            "current_password": "Wrong-Password-2026!",
            "new_password": changed_password,
        },
    )
    assert wrong_current_password.status_code == 400
    weak_password = client.post(
        "/auth/change-password",
        headers=factory.headers(user),
        json={
            "current_password": PASSWORD,
            "new_password": "weakpasswordonly",
        },
    )
    assert weak_password.status_code == 422

    response = client.post(
        "/auth/change-password",
        headers=previous_session,
        json={
            "current_password": PASSWORD,
            "new_password": changed_password,
        },
    )
    assert response.status_code == 200
    assert response.json()["access_token"]
    assert client.get("/profile", headers=previous_session).status_code == 401
    refreshed_session = {
        "Authorization": f"Bearer {response.json()['access_token']}"
    }
    assert client.get("/profile", headers=refreshed_session).status_code == 200
    invalidated_password_login = client.post(
        "/login",
        json={"email": user, "password": PASSWORD},
    )
    assert invalidated_password_login.status_code == 401
    new_password_login = client.post(
        "/login",
        json={"email": user, "password": changed_password},
    )
    assert new_password_login.status_code == 200
    assert new_password_login.json()["challenge_required"] is True
    assert "access_token" not in new_password_login.json()

    with SessionLocal() as db:
        assert db.query(AuditLog).filter(
            AuditLog.actor_email == user,
            AuditLog.action == "PASSWORD_CHANGED",
        ).count() == 1


def test_forgot_password_otp_resets_password_without_email_enumeration(
    factory,
    monkeypatch,
):
    import email_verification_service

    user = factory.make("investigation_officer")
    previous_session = factory.headers(user)
    delivered = {}

    def capture_email(recipient, subject, html_content, text_content=None):
        delivered["recipient"] = recipient
        delivered["text"] = text_content
        return {"provider": "test", "status": "accepted"}

    monkeypatch.setattr(email_verification_service, "send_email", capture_email)

    known_response = client.post(
        "/auth/forgot-password",
        json={"email": user},
    )
    unknown_email = f"unknown-{uuid4().hex[:8]}@example.com"
    unknown_response = client.post(
        "/auth/forgot-password",
        json={"email": unknown_email},
    )
    assert known_response.status_code == 200
    assert unknown_response.status_code == 200
    assert known_response.json() == unknown_response.json()
    assert delivered["recipient"] == user

    code = re.search(r"\b\d{6}\b", delivered["text"]).group(0)
    new_password = "Reset-P4-Password-2026!"
    reset_response = client.post(
        "/auth/reset-password",
        json={
            "email": user,
            "code": code,
            "new_password": new_password,
        },
    )
    assert reset_response.status_code == 200
    assert client.get("/profile", headers=previous_session).status_code == 401
    assert client.post(
        "/login",
        json={"email": user, "password": new_password},
    ).json()["challenge_required"] is True
    assert client.post(
        "/auth/reset-password",
        json={
            "email": user,
            "code": code,
            "new_password": "Another-P4-Password-2026!",
        },
    ).status_code == 400

    with SessionLocal() as db:
        assert db.query(AuditLog).filter(
            AuditLog.actor_email == user,
            AuditLog.action == "PASSWORD_RESET",
        ).count() == 1


def test_login_rate_limit_returns_retry_after_and_audits_lockout(
    factory,
    monkeypatch,
):
    capture_otp_delivery(monkeypatch)
    user = factory.make("investigation_officer")
    failed = client.post(
        "/auth/login",
        json={"email": user, "password": "Incorrect-Password-2026!"},
    )
    assert failed.status_code == 401
    successful = client.post(
        "/auth/login",
        json={"email": user, "password": PASSWORD},
    )
    assert successful.status_code == 200

    for _ in range(5):
        response = client.post(
            "/auth/login",
            json={"email": user, "password": "Incorrect-Password-2026!"},
        )
        assert response.status_code == 401

    limited = client.post(
        "/login",
        json={"email": user, "password": "Incorrect-Password-2026!"},
    )
    assert limited.status_code == 429
    assert int(limited.headers["retry-after"]) > 0
    assert "try again in" in limited.json()["detail"].lower()

    with SessionLocal() as db:
        assert db.query(AuditLog).filter(
            AuditLog.actor_email == user,
            AuditLog.action == "AUTH_RATE_LIMITED",
        ).count() == 1


def test_registration_requires_employee_id_and_returns_proof_to_approvers(
    factory,
    monkeypatch,
):
    delivered = capture_otp_delivery(monkeypatch)
    invalid = client.post(
        "/registration/submit",
        json={
            "full_name": "Employee Applicant",
            "email": "employee-required@example.com",
            "password": PASSWORD,
            "requested_role_slug": "investigation_officer",
            "requested_department_id": "unused",
        },
    )
    assert invalid.status_code == 422
    invalid_format = client.post(
        "/registration/submit",
        json={
            "full_name": "Employee Applicant",
            "email": "employee-invalid-id@example.com",
            "password": PASSWORD,
            "employee_id": "EMP 42",
            "requested_role_slug": "investigation_officer",
            "requested_department_id": "unused",
        },
    )
    assert invalid_format.status_code == 422

    with SessionLocal() as db:
        department = db.query(Department).filter(
            Department.code == "INV"
        ).first()
        assert department is not None
        department_id = department.department_id

    email = f"pytest-registration-{uuid4().hex[:8]}@test.com"
    factory.emails.append(email)
    submitted = client.post(
        "/registration/submit",
        json={
            "full_name": "Employee Applicant",
            "email": email,
            "password": PASSWORD,
            "employee_id": "EMP-42/INV",
            "proof_reference": "HR verification ticket HR-123",
            "requested_role_slug": "investigation_officer",
            "requested_department_id": department_id,
        },
    )
    assert submitted.status_code == 201
    assert delivered[-1]["recipient"] == email

    approver = factory.make("system_administrator")
    pending = client.get(
        "/registration-requests/pending",
        headers=factory.headers(approver),
    )
    assert pending.status_code == 200
    request_data = next(
        request
        for request in pending.json()["requests"]
        if request["email"] == email
    )
    assert request_data["employee_id"] == "EMP-42/INV"
    assert request_data["proof_reference"] == "HR verification ticket HR-123"

    verified = client.post(
        "/registration/verify-email",
        json={"email": email, "code": delivered_code(delivered)},
    )
    assert verified.status_code == 200
    approved = client.post(
        f"/registration-requests/{request_data['request_id']}/approve",
        headers=factory.headers(approver),
    )
    assert approved.status_code == 200

    with SessionLocal() as db:
        user = db.query(User).filter(User.email == email).one()
        assert user.employee_id == "EMP-42/INV"
        assert user.is_active is True


def test_department_head_manages_registrations_and_officers_in_department(
    factory,
):
    department_head = factory.make(
        "department_head",
        department_code="INV",
    )
    officer = factory.make(
        "read_only_viewer",
        department_code="INV",
    )
    request_id = create_registration_request(
        officer,
        "investigation_officer",
        "INV",
    )
    headers = factory.headers(department_head)

    pending = client.get("/registration-requests/pending", headers=headers)
    assert pending.status_code == 200
    own_request = next(
        item
        for item in pending.json()["requests"]
        if item["request_id"] == request_id
    )
    assert own_request["requested_department"]["code"] == "INV"

    approved = client.post(
        f"/registration-requests/{request_id}/approve",
        headers=headers,
    )
    assert approved.status_code == 200
    assert approved.json()["role"] == "investigation_officer"

    role_options = client.get("/users/roles", headers=headers)
    assert role_options.status_code == 200
    role_slugs = {item["slug"] for item in role_options.json()["roles"]}
    assert "evidence_custodian" in role_slugs
    assert not role_slugs.intersection(
        {
            "super_administrator",
            "system_administrator",
            "department_head",
        }
    )

    listed = client.get("/users/", headers=headers)
    assert listed.status_code == 200
    listed_officer = next(
        item for item in listed.json()["users"] if item["email"] == officer
    )
    assert listed_officer["managed_by_current_user"] is True
    assert {item["code"] for item in listed_officer["departments"]} == {"INV"}

    assigned = client.put(
        f"/users/{officer}/roles",
        json={"role_slugs": ["evidence_custodian"]},
        headers=headers,
    )
    assert assigned.status_code == 200
    assert assigned.json()["roles"] == ["evidence_custodian"]

    deactivated = client.patch(
        f"/users/{officer}/status",
        json={"is_active": False},
        headers=headers,
    )
    assert deactivated.status_code == 200
    activated = client.patch(
        f"/users/{officer}/status",
        json={"is_active": True},
        headers=headers,
    )
    assert activated.status_code == 200

    with SessionLocal() as db:
        events = db.query(AuditLog).filter(
            AuditLog.actor_email == department_head,
            AuditLog.action.in_(
                [
                    "REGISTRATION_APPROVED",
                    "USER_ROLES_UPDATED",
                    "USER_STATUS_UPDATED",
                ]
            ),
        ).all()
    assert len(events) == 4
    assert all(officer in event.details for event in events)
    assert all("INV" in event.details for event in events)


def test_department_head_cannot_cross_departments_or_grant_privileged_roles(
    factory,
):
    department_head = factory.make(
        "department_head",
        department_code="INV",
    )
    local_officer = factory.make(
        "investigation_officer",
        department_code="INV",
    )
    other_officer = factory.make(
        "investigation_officer",
        department_code="DFD",
    )
    other_request_user = factory.make(
        "read_only_viewer",
        department_code="DFD",
    )
    other_request_id = create_registration_request(
        other_request_user,
        "investigation_officer",
        "DFD",
    )
    head_request_user = factory.make(
        "read_only_viewer",
        department_code="INV",
    )
    head_request_id = create_registration_request(
        head_request_user,
        "department_head",
        "INV",
    )
    headers = factory.headers(department_head)

    pending = client.get("/registration-requests/pending", headers=headers)
    assert pending.status_code == 200
    visible_ids = {
        item["request_id"] for item in pending.json()["requests"]
    }
    assert other_request_id not in visible_ids

    assert client.post(
        f"/registration-requests/{other_request_id}/approve",
        headers=headers,
    ).status_code == 403
    assert client.post(
        f"/registration-requests/{head_request_id}/approve",
        headers=headers,
    ).status_code == 403
    assert client.post(
        f"/registration-requests/{head_request_id}/reject",
        json={"comments": "Reserved for Super Admin."},
        headers=headers,
    ).status_code == 403

    assert client.patch(
        f"/users/{other_officer}/status",
        json={"is_active": False},
        headers=headers,
    ).status_code == 403
    assert client.put(
        f"/users/{other_officer}/roles",
        json={"role_slugs": ["evidence_custodian"]},
        headers=headers,
    ).status_code == 403

    for privileged_role in (
        "super_administrator",
        "system_administrator",
        "department_head",
    ):
        response = client.put(
            f"/users/{local_officer}/roles",
            json={"role_slugs": [privileged_role]},
            headers=headers,
        )
        assert response.status_code == 403


def test_login_requires_otp_before_issuing_access_token(factory, monkeypatch):
    delivered = capture_otp_delivery(monkeypatch)
    user = factory.make("investigation_officer")

    challenge_response = client.post(
        "/auth/login",
        json={"email": user, "password": PASSWORD},
    )
    assert challenge_response.status_code == 200
    challenge = challenge_response.json()
    assert challenge["challenge_required"] is True
    assert challenge["challenge_token"]
    assert "access_token" not in challenge
    assert client.get(
        "/profile",
        headers={
            "Authorization": f"Bearer {challenge['challenge_token']}",
        },
    ).status_code == 401
    assert delivered[-1]["recipient"] == user

    code = delivered_code(delivered)
    invalid_code = str((int(code) + 1) % 1_000_000).zfill(6)
    invalid = client.post(
        "/auth/login/verify-otp",
        json={
            "challenge_token": challenge["challenge_token"],
            "code": invalid_code,
        },
    )
    assert invalid.status_code == 400

    verified = client.post(
        "/auth/login/verify-otp",
        json={
            "challenge_token": challenge["challenge_token"],
            "code": code,
        },
    )
    assert verified.status_code == 200
    assert verified.json()["access_token"]
    assert client.get(
        "/profile",
        headers={"Authorization": f"Bearer {verified.json()['access_token']}"},
    ).status_code == 200

    with SessionLocal() as db:
        actions = {
            entry.action
            for entry in db.query(AuditLog).filter(
                AuditLog.actor_email == user,
                AuditLog.action.in_(
                    ["LOGIN_OTP_SENT", "LOGIN_OTP_FAILED", "LOGIN_OTP_VERIFIED"]
                ),
            )
        }
    assert actions == {
        "LOGIN_OTP_SENT",
        "LOGIN_OTP_FAILED",
        "LOGIN_OTP_VERIFIED",
    }


def test_registration_login_and_password_reset_use_mocked_smtp(
    factory, monkeypatch
):
    import email_service

    messages = []

    class SMTPRecorder:
        def __init__(self, host, port, timeout, context=None):
            pass

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc_value, traceback):
            return False

        def ehlo(self):
            return None

        def starttls(self, context=None):
            return None

        def login(self, username, password):
            return None

        def send_message(self, message):
            messages.append(message)
            return {}

    monkeypatch.setattr(email_service.smtplib, "SMTP", SMTPRecorder)
    monkeypatch.setenv("EMAIL_PROVIDER", "smtp")
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("SMTP_HOST", "smtp.example.invalid")
    monkeypatch.setenv("SMTP_PORT", "587")
    monkeypatch.setenv("SMTP_USERNAME", "pytest-user")
    monkeypatch.setenv("SMTP_PASSWORD", "pytest-secret")
    monkeypatch.setenv("SMTP_FROM_EMAIL", "no-reply@example.invalid")
    monkeypatch.setenv("SMTP_USE_TLS", "true")
    monkeypatch.setenv("SMTP_USE_SSL", "false")
    monkeypatch.setenv("EMAIL_OTP_SECRET", "pytest-otp-secret-" + "x" * 40)

    def last_code():
        body = messages[-1].get_body(
            preferencelist=("plain",)
        ).get_content()
        match = re.search(r"\b\d{6}\b", body)
        assert match
        return match.group(0)

    with SessionLocal() as db:
        department_id = (
            db.query(Department)
            .filter(Department.code == "INV")
            .one()
            .department_id
        )

    applicant_email = f"pytest-smtp-registration-{uuid4().hex}@test.com"
    factory.emails.append(applicant_email)
    submitted = client.post(
        "/registration/submit",
        json={
            "full_name": "SMTP Applicant",
            "email": applicant_email,
            "employee_id": f"EMP-{uuid4().hex[:8]}",
            "password": PASSWORD,
            "requested_role_slug": "investigation_officer",
            "requested_department_id": department_id,
        },
    )
    assert submitted.status_code == 201
    assert messages[-1]["To"] == applicant_email
    registration_code = last_code()
    invalid_registration_code = str(
        (int(registration_code) + 1) % 1_000_000
    ).zfill(6)
    assert client.post(
        "/registration/verify-email",
        json={
            "email": applicant_email,
            "code": invalid_registration_code,
        },
    ).status_code == 400
    assert client.post(
        "/registration/verify-email",
        json={"email": applicant_email, "code": registration_code},
    ).status_code == 200

    user_email = factory.make("investigation_officer")
    login_challenge = client.post(
        "/auth/login",
        json={"email": user_email, "password": PASSWORD},
    )
    assert login_challenge.status_code == 200
    assert messages[-1]["To"] == user_email
    login_verified = client.post(
        "/auth/login/verify-otp",
        json={
            "challenge_token": login_challenge.json()["challenge_token"],
            "code": last_code(),
        },
    )
    assert login_verified.status_code == 200

    reset_requested = client.post(
        "/auth/forgot-password",
        json={"email": user_email},
    )
    assert reset_requested.status_code == 200
    assert messages[-1]["To"] == user_email
    reset = client.post(
        "/auth/reset-password",
        json={
            "email": user_email,
            "code": last_code(),
            "new_password": "SMTP-Reset-Password-2026!",
        },
    )
    assert reset.status_code == 200


def test_login_otp_verification_rate_limit_returns_retry_after(
    factory,
    monkeypatch,
):
    delivered = capture_otp_delivery(monkeypatch)
    user = factory.make("investigation_officer")
    challenge_response = client.post(
        "/auth/login",
        json={"email": user, "password": PASSWORD},
    )
    assert challenge_response.status_code == 200
    challenge_token = challenge_response.json()["challenge_token"]
    code = delivered_code(delivered)
    invalid_code = str((int(code) + 1) % 1_000_000).zfill(6)

    for _ in range(5):
        failed = client.post(
            "/auth/login/verify-otp",
            json={
                "challenge_token": challenge_token,
                "code": invalid_code,
            },
        )
        assert failed.status_code == 400

    limited = client.post(
        "/auth/login/verify-otp",
        json={
            "challenge_token": challenge_token,
            "code": invalid_code,
        },
    )
    assert limited.status_code == 429
    assert int(limited.headers["retry-after"]) > 0


def test_login_otp_resend_observes_cooldown(factory, monkeypatch):
    capture_otp_delivery(monkeypatch)
    user = factory.make("investigation_officer")
    challenge_response = client.post(
        "/auth/login",
        json={"email": user, "password": PASSWORD},
    )
    assert challenge_response.status_code == 200

    resend = client.post(
        "/auth/login/resend-otp",
        json={"challenge_token": challenge_response.json()["challenge_token"]},
    )
    assert resend.status_code == 429
    assert int(resend.headers["retry-after"]) > 0


def test_password_reset_otp_rate_limit_returns_429(factory):
    user = factory.make("investigation_officer")
    payload = {
        "email": user,
        "code": "000000",
        "new_password": "Rate-Limited-Password-2026!",
    }
    for _ in range(5):
        response = client.post("/auth/reset-password", json=payload)
        assert response.status_code == 400

    limited = client.post("/auth/reset-password", json=payload)
    assert limited.status_code == 429
    assert int(limited.headers["retry-after"]) > 0
    assert "password reset attempts" in limited.json()["detail"].lower()

    with SessionLocal() as db:
        assert db.query(AuditLog).filter(
            AuditLog.actor_email == user,
            AuditLog.action == "AUTH_RATE_LIMITED",
        ).count() == 1


def test_revoke_sessions_invalidates_previous_token_and_audits(factory):
    user = factory.make("investigation_officer")
    previous_session = factory.headers(user)

    response = client.post(
        "/auth/revoke-sessions",
        headers=previous_session,
    )
    assert response.status_code == 200
    assert response.json()["requires_relogin"] is True
    assert client.get("/profile", headers=previous_session).status_code == 401

    with SessionLocal() as db:
        assert db.query(AuditLog).filter(
            AuditLog.actor_email == user,
            AuditLog.action == "SESSIONS_REVOKED",
        ).count() == 1


def test_logout_records_current_session_audit(factory):
    user = factory.make("investigation_officer")
    response = client.post(
        "/auth/logout",
        headers=factory.headers(user),
    )
    assert response.status_code == 200
    with SessionLocal() as db:
        assert db.query(AuditLog).filter(
            AuditLog.actor_email == user,
            AuditLog.action == "AUTH_LOGOUT",
        ).count() == 1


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


def test_super_administrator_can_approve_cross_department_evidence_access(
    factory,
):
    requester = factory.make(
        "investigation_officer",
        department_code="LAD",
    )
    request_id = str(uuid4())

    with SessionLocal() as db:
        evidence = db.query(Evidence).filter(
            Evidence.evidence_id == "DEMO-EVD-CID-001"
        ).one()
        case = db.query(Case).filter(Case.case_id == evidence.case_id).one()
        permission = db.query(Permission).filter(
            Permission.permission_key == "evidence.view"
        ).one()
        now = datetime.now(timezone.utc)
        db.add(
            AccessRequest(
                request_id=request_id,
                requester_email=requester,
                permission_id=permission.permission_id,
                scope_type="evidence",
                scope_id=evidence.evidence_id,
                reason="Fictional cross-department evidence review.",
                requested_starts_at=now,
                requested_expires_at=now + timedelta(days=365),
                status="pending",
                created_at=now,
                updated_at=now,
            )
        )
        db.add(
            AccessRequestApproval(
                request_id=request_id,
                department_id=case.department_id,
                decision="pending",
                created_at=now,
            )
        )
        db.commit()
    factory.access_request_ids.append(request_id)

    headers = super_headers()
    queue = client.get(
        "/access-requests/review-queue",
        headers=headers,
    )
    assert queue.status_code == 200
    assert request_id in {
        item["request_id"] for item in queue.json()
    }

    approved = client.post(
        f"/access-requests/{request_id}/approve",
        json={"comments": "Super Administrator cross-department override."},
        headers=headers,
    )
    assert approved.status_code == 200
    assert approved.json()["status"] == "approved"

    issued_grants = client.get(
        "/access-requests/grants",
        headers=headers,
    )
    assert issued_grants.status_code == 200
    with SessionLocal() as db:
        grant = db.query(TemporaryAccessGrant).filter(
            TemporaryAccessGrant.access_request_id == request_id
        ).one()
        request_record = db.query(AccessRequest).filter(
            AccessRequest.request_id == request_id
        ).one()
        audit_events = db.query(AuditLog).filter(
            AuditLog.actor_email == os.getenv("DEV_SUPER_ADMIN_EMAIL"),
            AuditLog.action.in_(
                ["ACCESS_REQUEST_APPROVED", "TEMPORARY_ACCESS_GRANTED"]
            ),
            AuditLog.details.contains(request_id),
        ).all()

    assert request_record.status == "approved"
    assert grant.user_email == requester
    assert grant.scope_id == "DEMO-EVD-CID-001"
    assert grant.grant_id in {
        item["grant_id"] for item in issued_grants.json()["items"]
    }
    assert {
        json.loads(event.details)["approver_role"]
        for event in audit_events
    } == {"super_administrator"}


def test_notification_summary_scopes_registration_approvals_by_permission(factory):
    administrator = factory.make("system_administrator")
    investigator = factory.make("investigation_officer")
    applicant = factory.make("read_only_viewer")

    with SessionLocal() as db:
        requested_role = (
            db.query(Role)
            .filter(Role.slug == "read_only_viewer")
            .one()
        )
        department = (
            db.query(Department)
            .filter(Department.code == "INV")
            .one()
        )
        registration = RegistrationRequest(
            user_email=applicant,
            requested_role_id=requested_role.role_id,
            requested_department_id=department.department_id,
            status="pending",
            email_verified_at=datetime.now(timezone.utc),
        )
        db.add(registration)
        db.commit()
        registration_id = registration.request_id

    admin_summary = client.get(
        "/notifications/summary",
        headers=factory.headers(administrator),
    )
    investigator_summary = client.get(
        "/notifications/summary",
        headers=factory.headers(investigator),
    )

    assert admin_summary.status_code == 200
    assert investigator_summary.status_code == 200
    admin_items = admin_summary.json()["items"]
    investigator_items = investigator_summary.json()["items"]
    target_id = f"registration:{registration_id}"
    assert target_id in {item["id"] for item in admin_items}
    assert target_id not in {item["id"] for item in investigator_items}
    assert admin_summary.json()["actionable_count"] >= 1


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


def test_case_status_transitions_are_scoped_and_audited(factory):
    officer = factory.make("senior_investigation_officer", with_inv_department=True)
    outsider = factory.make("investigation_officer")
    created = client.post(
        "/cases/",
        json=CASE_PAYLOAD,
        headers=factory.headers(officer),
    )
    assert created.status_code == 200
    case_id = created.json()["case_id"]
    factory.case_ids.append(case_id)

    denied = client.patch(
        f"/cases/{case_id}/status",
        json={"status": "Under Investigation"},
        headers=factory.headers(outsider),
    )
    assert denied.status_code == 403

    current_status = "Open"
    for next_status in ("Under Investigation", "Closed", "Archived"):
        response = client.patch(
            f"/cases/{case_id}/status",
            json={"status": next_status},
            headers=factory.headers(officer),
        )
        assert response.status_code == 200
        assert response.json()["case"]["status"] == next_status
        current_status = next_status

    invalid_transition = client.patch(
        f"/cases/{case_id}/status",
        json={"status": "Active"},
        headers=factory.headers(officer),
    )
    assert invalid_transition.status_code == 409
    assert current_status == "Archived"

    with SessionLocal() as db:
        audit_details = [
            row.details
            for row in db.query(AuditLog)
            .filter(
                AuditLog.case_id == case_id,
                AuditLog.action == "CASE_STATUS_CHANGED",
            )
            .all()
        ]
    assert len(audit_details) == 3


def test_closing_case_requires_cases_close_permission(factory):
    officer = factory.make("investigation_officer", with_inv_department=True)
    created = client.post(
        "/cases/",
        json=CASE_PAYLOAD,
        headers=factory.headers(officer),
    )
    assert created.status_code == 200
    case_id = created.json()["case_id"]
    factory.case_ids.append(case_id)

    response = client.patch(
        f"/cases/{case_id}/status",
        json={"status": "Closed"},
        headers=factory.headers(officer),
    )
    assert response.status_code == 403
