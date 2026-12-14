import hashlib
import uuid

from auth import hash_password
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
from rbac_models import AccessRequest, AccessRequestApproval
from seed_p0_dev import (
    DEMO_ACCESS_REQUESTS,
    DEMO_CASES,
    _stable_id,
    seed_demo_data,
)


def test_demo_seed_is_idempotent_and_writes_encrypted_evidence(tmp_path):
    db = SessionLocal()
    actor_email = f"pytest-demo-seed-{uuid.uuid4().hex}@samples.invalid"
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

        result = seed_demo_data(db, actor_email, storage_dir=tmp_path)
        first_snapshot = snapshot()
        second_result = seed_demo_data(db, actor_email, storage_dir=tmp_path)
        second_snapshot = snapshot()

        assert result == second_result
        assert first_snapshot == second_snapshot
        assert first_snapshot["cases"] == len(DEMO_CASES)
        assert first_snapshot["evidence"] == len(evidence_records)
        assert first_snapshot["storage"] == len(evidence_records)
        assert first_snapshot["custody"] == len(evidence_records)
        assert first_snapshot["requests"] == len(DEMO_ACCESS_REQUESTS)
        assert first_snapshot["approvals"] == len(DEMO_ACCESS_REQUESTS)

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
