import hashlib
import uuid

from auth import hash_password, verify_password
from database import SessionLocal
from db_models import (
    AuditLog,
    Case,
    Evidence,
    EvidenceCustody,
    EvidenceStorageReference,
    User,
)
from evidence_encryption_service import decrypt_evidence
from rbac_models import (
    AccessRequest,
    AccessRequestApproval,
    Department,
    Role,
    UserDepartment,
    UserRole,
)
from seed_p0_dev import (
    DEMO_ACCESS_REQUESTS,
    DEMO_CASES,
    DEPARTMENTS,
    DEPARTMENT_HEAD_ACCOUNTS,
    ROLE_ACCOUNT_DEPARTMENTS,
    _stable_id,
    seed_demo_data,
)


def test_demo_seed_is_idempotent_and_writes_encrypted_evidence(tmp_path):
    db = SessionLocal()
    actor_email = f"pytest-demo-seed-{uuid.uuid4().hex}@samples.invalid"
    demo_password = "Seed-Demo-Password-2026!"
    account_emails = {
        f"demo.role.{slug}@securedocs.dev"
        for slug in ROLE_ACCOUNT_DEPARTMENTS
    }
    account_emails.update(email for _, email, _ in DEPARTMENT_HEAD_ACCOUNTS)
    account_emails.update(
        sample.get(
            "owner_email",
            f"demo.{sample['department_code'].lower()}.investigator@securedocs.dev",
        )
        for sample in DEMO_CASES
    )
    account_emails.update(
        f"demo.custodian.{sample['department_code'].lower()}@securedocs.dev"
        for sample in DEMO_CASES
    )
    account_emails.update(
        sample["requester_email"] for sample in DEMO_ACCESS_REQUESTS
    )
    case_ids = [sample["case_id"] for sample in DEMO_CASES]
    evidence_records = [
        evidence
        for sample in DEMO_CASES
        for evidence in sample["evidence"]
    ]
    evidence_ids = [sample["evidence_id"] for sample in evidence_records]
    access_request_ids = {
        _stable_id(request["request_key"])
        for request in DEMO_ACCESS_REQUESTS
    }
    preexisting_users = {
        user.email: (user.password, user.is_active)
        for user in db.query(User).filter(User.email.in_(account_emails))
    }

    def snapshot():
        return {
            "cases": db.query(Case).filter(Case.case_id.in_(case_ids)).count(),
            "evidence": db.query(Evidence).filter(
                Evidence.evidence_id.in_(evidence_ids)
            ).count(),
            "storage": db.query(EvidenceStorageReference).filter(
                EvidenceStorageReference.evidence_id.in_(evidence_ids)
            ).count(),
            "custody": db.query(EvidenceCustody).filter(
                EvidenceCustody.evidence_id.in_(evidence_ids)
            ).count(),
            "requests": db.query(AccessRequest).filter(
                AccessRequest.request_id.in_(access_request_ids)
            ).count(),
            "approvals": db.query(AccessRequestApproval).filter(
                AccessRequestApproval.request_id.in_(access_request_ids)
            ).count(),
            "active_demo_users": db.query(User).filter(
                User.email.in_(account_emails),
                User.is_active.is_(True),
            ).count(),
            "audit": db.query(AuditLog).filter(
                AuditLog.case_id.in_(case_ids),
                AuditLog.action.in_(
                    [
                        "case.created",
                        "EVIDENCE_UPLOADED",
                        "CUSTODY_ASSIGNED",
                        "INTEGRITY_VERIFIED",
                        "ACCESS_REQUEST_CREATED",
                    ]
                ),
            ).count(),
        }

    try:
        db.add(
            User(
                email=actor_email,
                full_name="Demo Seed Test Actor",
                password=hash_password("Seed-Test-Only-Password-2026!"),
                role="system_administrator",
                is_active=False,
            )
        )
        db.flush()

        result = seed_demo_data(
            db,
            actor_email,
            storage_dir=tmp_path,
            demo_password=demo_password,
        )
        first_snapshot = snapshot()
        first_password_hashes = {
            user.email: user.password
            for user in db.query(User).filter(User.email.in_(account_emails))
        }
        second_result = seed_demo_data(
            db,
            actor_email,
            storage_dir=tmp_path,
            demo_password=demo_password,
        )
        second_snapshot = snapshot()

        assert result == second_result
        assert first_snapshot == second_snapshot
        assert first_snapshot["cases"] == len(DEMO_CASES)
        assert first_snapshot["evidence"] == len(evidence_records)
        assert first_snapshot["storage"] == len(evidence_records)
        assert first_snapshot["custody"] == len(evidence_records)
        assert first_snapshot["requests"] == len(DEMO_ACCESS_REQUESTS)
        assert first_snapshot["approvals"] == len(DEMO_ACCESS_REQUESTS)
        assert first_snapshot["active_demo_users"] == len(account_emails)

        seeded_users = {
            user.email: user
            for user in db.query(User).filter(User.email.in_(account_emails))
        }
        assert set(seeded_users) == account_emails
        assert all(user.is_active and user.employee_id for user in seeded_users.values())
        for email, user in seeded_users.items():
            previous = preexisting_users.get(email)
            if previous and previous[1]:
                assert user.password == previous[0]
            else:
                assert verify_password(demo_password, user.password)
            assert db.query(UserRole).filter(
                UserRole.user_email == email
            ).count() >= 1
            assert db.query(UserDepartment).filter(
                UserDepartment.user_email == email
            ).count() >= 1
        assert {
            membership.code
            for membership in db.query(Department)
            .join(UserDepartment)
            .filter(
                UserDepartment.user_email.in_(
                    [
                        f"demo.role.{slug}@securedocs.dev"
                        for slug in ROLE_ACCOUNT_DEPARTMENTS
                    ]
                )
            )
        } == {code for code, _, _ in DEPARTMENTS}
        for role_slug in ROLE_ACCOUNT_DEPARTMENTS:
            email = f"demo.role.{role_slug}@securedocs.dev"
            role = db.query(Role).filter(Role.slug == role_slug).one()
            assert db.query(UserRole).filter(
                UserRole.user_email == email,
                UserRole.role_id == role.role_id,
            ).count() == 1
        department_head_role = db.query(Role).filter(
            Role.slug == "department_head"
        ).one()
        for department_code, email, employee_id in DEPARTMENT_HEAD_ACCOUNTS:
            department = db.query(Department).filter(
                Department.code == department_code
            ).one()
            head = seeded_users[email]
            assert head.is_active
            assert head.employee_id == employee_id
            assert db.query(UserRole).filter(
                UserRole.user_email == email,
                UserRole.role_id == department_head_role.role_id,
            ).count() == 1
            assert db.query(UserDepartment).filter(
                UserDepartment.user_email == email,
                UserDepartment.department_id == department.department_id,
            ).count() == 1
        assert first_password_hashes == {
            user.email: user.password
            for user in db.query(User).filter(User.email.in_(account_emails))
        }

        cases = db.query(Case).filter(Case.case_id.in_(case_ids)).all()
        assert {case.status for case in cases} >= {
            "Open",
            "Active",
            "Under Investigation",
            "Closed",
        }
        evidence_by_id = {
            evidence.evidence_id: evidence
            for evidence in db.query(Evidence).filter(
                Evidence.evidence_id.in_(evidence_ids)
            )
        }
        assert any(evidence.legal_hold for evidence in evidence_by_id.values())

        for sample in evidence_records:
            evidence = evidence_by_id[sample["evidence_id"]]
            assert evidence.retention_until is not None
            if evidence.status in {"Disposal Pending", "Disposed"}:
                continue
            encrypted_path = (
                tmp_path / "demo" / f"{sample['evidence_id']}.sdems"
            )
            plaintext = decrypt_evidence(encrypted_path.read_bytes())
            assert hashlib.sha256(plaintext).hexdigest() == evidence.sha256_hash
            assert plaintext == sample["content"].encode("utf-8")
    finally:
        db.rollback()
        db.close()
