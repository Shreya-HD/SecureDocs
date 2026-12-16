"""Local-dev seed: departments, default approvers, Super Admin, and demo cases.

Idempotent: safe to run repeatedly against the local scratch database.
Existing rows are reused and never duplicated; an existing Super Admin
password is never reset by rerunning this script.

Credentials come from the environment (see backend/.env):
  DEV_SUPER_ADMIN_EMAIL, DEV_SUPER_ADMIN_PASSWORD, DEV_SUPER_ADMIN_NAME
"""

import hashlib
import json
import os
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

from database import SessionLocal
from db_models import (
    AuditLog,
    Case,
    CaseAssignment,
    Evidence,
    EvidenceCustody,
    EvidenceStorageReference,
    User,
)
from rbac_models import (
    AccessRequest,
    AccessRequestApproval,
    Department,
    DepartmentApprovalAuthority,
    Permission,
    Role,
    RolePermission,
    UserDepartment,
    UserRole,
)
from auth import hash_password
from evidence_encryption_service import decrypt_evidence, encrypt_evidence
from evidence_storage_service import STORAGE_DIR


DEPARTMENTS = [
    ("ADM", "Administration", "Platform and department administration."),
    ("INV", "Investigation", "Investigation cases and officers."),
    ("ECD", "Evidence Collection", "Evidence collection officers."),
    ("ECSD", "Evidence Custody & Storage", "Evidence custody and storage."),
    ("DFD", "Digital Forensics", "Digital forensic examination."),
    ("CID", "Cybercrime Investigation", "Cybercrime investigation."),
    ("IRD", "Incident Response", "Incident response coordination."),
    ("LAD", "Legal Affairs", "Legal affairs and prosecution liaison."),
    ("JRD", "Judicial Review", "Judicial review."),
    ("ACD", "Audit & Compliance", "Audit and compliance."),
    ("DPD", "Data Protection & Privacy", "Data protection and privacy."),
    ("ERVD", "Evidence Review & Verification", "Evidence review and verification."),
    ("FIV", "Financial Integrity & Vigilance", "Fictional financial fraud and vigilance investigations."),
    ("HRD", "Human Resources Investigations", "Fictional internal workplace investigations."),
]

ROLE_ACCOUNT_DEPARTMENTS = {
    "super_administrator": "ADM",
    "system_administrator": "ADM",
    "department_head": "INV",
    "investigation_officer": "FIV",
    "senior_investigation_officer": "CID",
    "evidence_collection_officer": "ECD",
    "evidence_custodian": "ECSD",
    "forensic_examiner": "DFD",
    "digital_forensic_analyst": "DFD",
    "cybercrime_analyst": "CID",
    "incident_response_officer": "IRD",
    "prosecutor_legal_officer": "LAD",
    "legal_advisor": "LAD",
    "judge_judicial_reviewer": "JRD",
    "external_auditor": "ACD",
    "data_protection_officer": "DPD",
    "evidence_review_officer": "ERVD",
    "read_only_viewer": "HRD",
}

DEPARTMENT_HEAD_ACCOUNTS = tuple(
    (
        code,
        f"demo.{code.lower()}.head@securedocs.dev",
        f"DEV-{code}-DEPARTMENT-HEAD",
    )
    for code, _, _ in DEPARTMENTS
)


DEMO_CASES = (
    {
        "case_id": "DEMO-CID-2026-001",
        "department_code": "CID",
        "case_title": "Project Glass Finch - Phishing Infrastructure Review",
        "description": (
            "Fictional investigation into a credential-harvesting campaign "
            "using reserved example domains and synthetic indicators."
        ),
        "case_type": "Cybercrime / Phishing",
        "status": "Under Investigation",
        "incident_date": date(2026, 9, 11),
        "created_at": datetime(2026, 9, 12, 9, 0, tzinfo=timezone.utc),
        "owner_role": "cybercrime_analyst",
        "owner_name": "Demo Cyber Analyst",
        "owner_employee_id": "DEMO-CID-ANALYST",
        "custodian_employee_id": "DEMO-CID-CUSTODIAN",
        "evidence": (
            {
                "evidence_id": "DEMO-EVD-CID-001",
                "original_filename": "glass-finch-ioc-review.json",
                "file_type": "application/json",
                "uploaded_at": datetime(2026, 9, 12, 10, 0, tzinfo=timezone.utc),
                "retention_until": datetime(2028, 9, 12, tzinfo=timezone.utc),
                "legal_hold": False,
                "content": (
                    '{\n  "case": "DEMO-CID-2026-001",\n'
                    '  "source": "synthetic triage exercise",\n'
                    '  "indicators": [\n'
                    '    {"kind": "domain", "value": "login.glass-finch.example"},\n'
                    '    {"kind": "ipv4", "value": "192.0.2.44"}\n'
                    "  ]\n}\n"
                ),
            },
            {
                "evidence_id": "DEMO-EVD-CID-002",
                "original_filename": "glass-finch-mail-header-sample.csv",
                "file_type": "text/csv",
                "uploaded_at": datetime(2026, 9, 12, 10, 15, tzinfo=timezone.utc),
                "retention_until": datetime(2028, 9, 12, tzinfo=timezone.utc),
                "legal_hold": False,
                "content": (
                    "message_ref,from_domain,route_note\n"
                    "MSG-DEMO-001,mail.glass-finch.example,synthetic sample\n"
                    "MSG-DEMO-002,relay.glass-finch.example,synthetic sample\n"
                ),
            },
        ),
    },
    {
        "case_id": "DEMO-DFD-2026-001",
        "department_code": "DFD",
        "case_title": "Project Lantern - Workstation Artifact Examination",
        "description": (
            "Fictional forensic examination of a training workstation image; "
            "all hostnames and artifact values are synthetic."
        ),
        "case_type": "Digital Forensics",
        "status": "Active",
        "incident_date": date(2026, 8, 4),
        "created_at": datetime(2026, 8, 5, 8, 30, tzinfo=timezone.utc),
        "owner_role": "digital_forensic_analyst",
        "owner_name": "Demo Digital Forensic Analyst",
        "owner_employee_id": "DEMO-DFD-ANALYST",
        "custodian_employee_id": "DEMO-DFD-CUSTODIAN",
        "evidence": (
            {
                "evidence_id": "DEMO-EVD-DFD-001",
                "original_filename": "lantern-artifact-notes.txt",
                "file_type": "text/plain",
                "uploaded_at": datetime(2026, 8, 5, 9, 0, tzinfo=timezone.utc),
                "retention_until": datetime(2028, 8, 5, tzinfo=timezone.utc),
                "legal_hold": False,
                "content": (
                    "TRAINING EXHIBIT - PROJECT LANTERN\n"
                    "Image label: WS-TRAINING-07\n"
                    "Observed artifact: synthetic scheduled task entry.\n"
                    "Analyst note: preserve the source image and validate "
                    "timestamps against the exercise timeline.\n"
                ),
            },
            {
                "evidence_id": "DEMO-EVD-DFD-002",
                "original_filename": "lantern-timeline.csv",
                "file_type": "text/csv",
                "uploaded_at": datetime(2026, 8, 5, 9, 20, tzinfo=timezone.utc),
                "retention_until": datetime(2028, 8, 5, tzinfo=timezone.utc),
                "legal_hold": False,
                "content": (
                    "event_ref,utc_time,description\n"
                    "EVT-TRAIN-01,2026-08-04T13:02:00Z,synthetic logon event\n"
                    "EVT-TRAIN-02,2026-08-04T13:16:00Z,synthetic task creation\n"
                ),
            },
        ),
    },
    {
        "case_id": "DEMO-FIV-2026-001",
        "department_code": "FIV",
        "case_title": "Project Ledger Kite - Invoice Anomaly Review",
        "description": (
            "Fictional vigilance review of duplicate invoice references "
            "between synthetic vendors and a training procurement ledger."
        ),
        "case_type": "Financial Fraud / Vigilance",
        "status": "Open",
        "incident_date": date(2026, 10, 2),
        "created_at": datetime(2026, 10, 3, 9, 15, tzinfo=timezone.utc),
        "owner_role": "investigation_officer",
        "owner_name": "Demo Vigilance Investigator",
        "owner_employee_id": "DEMO-FIV-INVESTIGATOR",
        "custodian_employee_id": "DEMO-FIV-CUSTODIAN",
        "evidence": (
            {
                "evidence_id": "DEMO-EVD-FIV-001",
                "original_filename": "ledger-kite-invoice-crosscheck.csv",
                "file_type": "text/csv",
                "uploaded_at": datetime(2026, 10, 3, 10, 0, tzinfo=timezone.utc),
                "retention_until": datetime(2028, 10, 3, tzinfo=timezone.utc),
                "legal_hold": False,
                "content": (
                    "invoice_ref,vendor_ref,amount_usd,review_flag\n"
                    "INV-DEMO-041,VND-EXAMPLE-07,1840.00,reference overlap\n"
                    "INV-DEMO-042,VND-EXAMPLE-12,960.00,synthetic control sample\n"
                ),
            },
            {
                "evidence_id": "DEMO-EVD-FIV-002",
                "original_filename": "ledger-kite-preservation-notice.txt",
                "file_type": "text/plain",
                "uploaded_at": datetime(2026, 10, 3, 10, 25, tzinfo=timezone.utc),
                "retention_until": datetime(2029, 10, 3, tzinfo=timezone.utc),
                "legal_hold": True,
                "content": (
                    "SYNTHETIC PRESERVATION NOTICE\n"
                    "Matter: DEMO-FIV-2026-001\n"
                    "Preserve the training ledger extract and related "
                    "invoice cross-reference until the fictional review "
                    "authority releases the hold.\n"
                ),
            },
        ),
    },
    {
        "case_id": "DEMO-LAD-2026-001",
        "department_code": "LAD",
        "case_title": "Project Charter Vale - Contract Disclosure Review",
        "description": (
            "Fictional legal and compliance review of a redacted training "
            "contract and its disclosure checklist."
        ),
        "case_type": "Legal & Compliance",
        "status": "Closed",
        "incident_date": date(2026, 6, 16),
        "created_at": datetime(2026, 6, 17, 11, 0, tzinfo=timezone.utc),
        "owner_role": "legal_advisor",
        "owner_name": "Demo Legal Reviewer",
        "owner_employee_id": "DEMO-LAD-REVIEWER",
        "owner_email": "demo.lad.legal-reviewer@securedocs.dev",
        "custodian_employee_id": "DEMO-LAD-CUSTODIAN",
        "evidence": (
            {
                "evidence_id": "DEMO-EVD-LAD-001",
                "original_filename": "charter-vale-disclosure-checklist.txt",
                "file_type": "text/plain",
                "uploaded_at": datetime(2026, 6, 17, 12, 0, tzinfo=timezone.utc),
                "retention_until": datetime(2029, 6, 17, tzinfo=timezone.utc),
                "legal_hold": False,
                "content": (
                    "SYNTHETIC LEGAL REVIEW EXHIBIT\n"
                    "Matter: DEMO-LAD-2026-001\n"
                    "Checklist: scope confirmed; fictional schedules "
                    "redacted; disclosure decision recorded in the "
                    "training matter file.\n"
                ),
            },
            {
                "evidence_id": "DEMO-EVD-LAD-002",
                "original_filename": "charter-vale-clause-index.csv",
                "file_type": "text/csv",
                "uploaded_at": datetime(2026, 6, 17, 12, 30, tzinfo=timezone.utc),
                "retention_until": datetime(2029, 6, 17, tzinfo=timezone.utc),
                "legal_hold": False,
                "content": (
                    "clause_ref,review_topic,outcome\n"
                    "CL-DEMO-01,synthetic retention language,reviewed\n"
                    "CL-DEMO-02,fictional disclosure schedule,closed\n"
                ),
            },
        ),
    },
    {
        "case_id": "DEMO-ACD-2026-001",
        "department_code": "ACD",
        "case_title": "Project Clear Ledger - Expense Control Audit",
        "description": (
            "Fictional internal audit of duplicate training expense claims "
            "and approval-control evidence."
        ),
        "case_type": "Internal Audit",
        "status": "Active",
        "incident_date": date(2026, 11, 1),
        "created_at": datetime(2026, 11, 2, 8, 0, tzinfo=timezone.utc),
        "owner_role": "investigation_officer",
        "owner_name": "Demo Internal Audit Investigator",
        "owner_employee_id": "DEMO-ACD-INVESTIGATOR",
        "custodian_employee_id": "DEMO-ACD-CUSTODIAN",
        "evidence": (
            {
                "evidence_id": "DEMO-EVD-ACD-001",
                "original_filename": "clear-ledger-control-sample.csv",
                "file_type": "text/csv",
                "uploaded_at": datetime(2026, 11, 2, 9, 0, tzinfo=timezone.utc),
                "retention_until": datetime(2028, 11, 2, tzinfo=timezone.utc),
                "legal_hold": False,
                "content": (
                    "claim_ref,control_ref,review_note\n"
                    "CLM-DEMO-11,CTRL-AP-04,synthetic duplicate marker\n"
                    "CLM-DEMO-12,CTRL-AP-04,control evidence retained\n"
                ),
            },
            {
                "evidence_id": "DEMO-EVD-ACD-002",
                "original_filename": "clear-ledger-audit-summary.json",
                "file_type": "application/json",
                "uploaded_at": datetime(2026, 11, 2, 9, 20, tzinfo=timezone.utc),
                "retention_until": datetime(2028, 11, 2, tzinfo=timezone.utc),
                "legal_hold": False,
                "content": (
                    '{\n  "case": "DEMO-ACD-2026-001",\n'
                    '  "sample": true,\n'
                    '  "finding": "training-only approval-control gap",\n'
                    '  "record_count": 2\n}\n'
                ),
            },
        ),
    },
    {
        "case_id": "DEMO-HRD-2026-001",
        "department_code": "HRD",
        "case_title": "Project Quiet Harbor - Workplace Access Review",
        "description": (
            "Fictional internal investigation of a training access-control "
            "exception; no real employee information is included."
        ),
        "case_type": "Human Resources Investigation",
        "status": "Under Investigation",
        "incident_date": date(2026, 11, 19),
        "created_at": datetime(2026, 11, 20, 10, 0, tzinfo=timezone.utc),
        "owner_role": "investigation_officer",
        "owner_name": "Demo HR Investigator",
        "owner_employee_id": "DEMO-HRD-INVESTIGATOR",
        "custodian_employee_id": "DEMO-HRD-CUSTODIAN",
        "evidence": (
            {
                "evidence_id": "DEMO-EVD-HRD-001",
                "original_filename": "quiet-harbor-access-review.txt",
                "file_type": "text/plain",
                "uploaded_at": datetime(2026, 11, 20, 11, 0, tzinfo=timezone.utc),
                "retention_until": datetime(2028, 11, 20, tzinfo=timezone.utc),
                "legal_hold": False,
                "content": (
                    "SYNTHETIC HR INVESTIGATION EXHIBIT\n"
                    "Matter: DEMO-HRD-2026-001\n"
                    "Training account: ACCT-DEMO-009\n"
                    "Finding: access exception was reproduced in a sandbox "
                    "and referred for policy review.\n"
                ),
            },
            {
                "evidence_id": "DEMO-EVD-HRD-002",
                "original_filename": "quiet-harbor-preservation-note.txt",
                "file_type": "text/plain",
                "uploaded_at": datetime(2026, 11, 20, 11, 20, tzinfo=timezone.utc),
                "retention_until": datetime(2029, 11, 20, tzinfo=timezone.utc),
                "legal_hold": True,
                "content": (
                    "SYNTHETIC PRESERVATION NOTE\n"
                    "Matter: DEMO-HRD-2026-001\n"
                    "Retain the training access log and review notes while "
                    "the fictional internal review remains open.\n"
                ),
            },
        ),
    },
)


DEMO_ACCESS_REQUESTS = (
    {
        "request_key": "demo-access-fiv-ledger-from-legal",
        "requester_email": "demo.lad.investigator@securedocs.dev",
        "requester_name": "Demo Legal Department Investigator",
        "requester_employee_id": "DEMO-LAD-INVESTIGATOR",
        "requester_role": "investigation_officer",
        "requester_department": "LAD",
        "evidence_id": "DEMO-EVD-FIV-001",
        "permission_key": "evidence.download",
        "reason": (
            "Requesting scoped review of synthetic invoice-trail evidence "
            "for the fictional compliance exercise."
        ),
    },
    {
        "request_key": "demo-access-lad-checklist-from-vigilance",
        "requester_email": "demo.fiv.investigator@securedocs.dev",
        "requester_name": "Demo Vigilance Investigator",
        "requester_employee_id": "DEMO-FIV-INVESTIGATOR",
        "requester_role": "investigation_officer",
        "requester_department": "FIV",
        "evidence_id": "DEMO-EVD-LAD-001",
        "permission_key": "evidence.view",
        "reason": (
            "Requesting scoped access to the fictional disclosure checklist "
            "to coordinate the cross-department sample review."
        ),
    },
    {
        "request_key": "demo-access-cid-indicators-from-hr",
        "requester_email": "demo.hrd.investigator@securedocs.dev",
        "requester_name": "Demo HR Investigator",
        "requester_employee_id": "DEMO-HRD-INVESTIGATOR",
        "requester_role": "investigation_officer",
        "requester_department": "HRD",
        "evidence_id": "DEMO-EVD-CID-001",
        "permission_key": "evidence.view",
        "reason": (
            "Requesting a limited view of synthetic indicators for a "
            "cross-department security awareness exercise."
        ),
    },
)

def get_or_create_department(db, code, name, description):
    dept = db.query(Department).filter(Department.code == code).first()
    if dept:
        print(f"department exists: {code}")
        return dept
    dept = Department(
        department_id=str(uuid.uuid4()),
        code=code,
        name=name,
        description=description,
        is_active=True,
        created_at=datetime.now(timezone.utc),
    )
    db.add(dept)
    db.flush()
    print(f"department created: {code}")
    return dept


def get_or_create_membership(db, email, department_id, is_primary):
    row = (
        db.query(UserDepartment)
        .filter(
            UserDepartment.user_email == email,
            UserDepartment.department_id == department_id,
        )
        .first()
    )
    if row:
        print(f"membership exists: {email} -> dept {department_id} primary={row.is_primary}")
        return row
    row = UserDepartment(
        user_email=email,
        department_id=department_id,
        is_primary=is_primary,
        assigned_at=datetime.now(timezone.utc),
    )
    db.add(row)
    db.flush()
    print(f"membership created: {email} -> dept {department_id} primary={is_primary}")
    return row


def get_or_create_authority(db, department_id, email, resource_type):
    row = (
        db.query(DepartmentApprovalAuthority)
        .filter(
            DepartmentApprovalAuthority.department_id == department_id,
            DepartmentApprovalAuthority.user_email == email,
            DepartmentApprovalAuthority.resource_type == resource_type,
        )
        .first()
    )
    if row:
        print(f"approver exists: dept {department_id} {resource_type}")
        return row
    row = DepartmentApprovalAuthority(
        authority_id=str(uuid.uuid4()),
        department_id=department_id,
        user_email=email,
        resource_type=resource_type,
        is_active=True,
        configured_by_email=email,
        valid_from=datetime.now(timezone.utc),
        valid_until=None,
        revoked_at=None,
        created_at=datetime.now(timezone.utc),
    )
    db.add(row)
    db.flush()
    print(f"approver created: dept {department_id} {resource_type}")
    return row


def _stable_id(key):
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"securedocs-demo:{key}"))


def _validate_demo_password(password):
    if not password or len(password) < 12 or len(password) > 128:
        raise RuntimeError(
            "DEV_DEMO_ACCOUNT_PASSWORD must be set in backend/.env "
            "(12-128 characters)."
        )
    if not (
        any(char.islower() for char in password)
        and any(char.isupper() for char in password)
        and any(char.isdigit() for char in password)
        and any(not char.isalnum() for char in password)
    ):
        raise RuntimeError(
            "DEV_DEMO_ACCOUNT_PASSWORD must include lowercase and uppercase "
            "letters, a number, and a special character."
        )
    return password


def _get_or_create_demo_user(
    db,
    admin_email,
    email,
    full_name,
    employee_id,
    role_slug,
    department,
    password,
):
    role = (
        db.query(Role)
        .filter(Role.slug == role_slug, Role.is_active.is_(True))
        .first()
    )
    if not role:
        raise RuntimeError(f"Active demo role not found: {role_slug}")

    user = db.query(User).filter(User.email == email).first()
    if not user:
        user = User(
            email=email,
            full_name=full_name,
            password=hash_password(password),
            role=role_slug,
            is_active=True,
            employee_id=employee_id,
            created_at=datetime.now(timezone.utc),
        )
        db.add(user)
        db.flush()
        print(f"active demo account created: {email}")
    else:
        if not user.is_active:
            user.is_active = True
            user.password = hash_password(password)
        if not user.employee_id:
            user.employee_id = employee_id

    role_assignment = (
        db.query(UserRole)
        .filter(
            UserRole.user_email == email,
            UserRole.role_id == role.role_id,
        )
        .first()
    )
    if not role_assignment:
        db.add(
            UserRole(
                user_email=email,
                role_id=role.role_id,
                assigned_by_email=admin_email,
                assigned_at=datetime.now(timezone.utc),
            )
        )
        db.flush()

    get_or_create_membership(
        db,
        email,
        department.department_id,
        True,
    )
    return user


def _ensure_encrypted_demo_file(storage_dir, evidence_record):
    filename = f"{evidence_record['evidence_id']}.sdems"
    target = storage_dir / "demo" / filename
    target.parent.mkdir(parents=True, exist_ok=True)
    plaintext = evidence_record["content"].encode("utf-8")
    expected_hash = hashlib.sha256(plaintext).hexdigest()

    if target.exists():
        try:
            stored_plaintext = decrypt_evidence(target.read_bytes())
        except Exception as error:
            raise RuntimeError(
                f"Existing demo evidence file is not decryptable: {target}"
            ) from error
        if hashlib.sha256(stored_plaintext).hexdigest() != expected_hash:
            raise RuntimeError(
                f"Existing demo evidence file does not match its seed content: {target}"
            )
    else:
        encrypted = encrypt_evidence(plaintext)
        with target.open("xb") as stream:
            stream.write(encrypted)
            stream.flush()
            if os.name != "nt":
                os.fchmod(stream.fileno(), 0o600)

    return target, filename, len(plaintext), expected_hash


def _ensure_demo_audit_event(
    db,
    case_id,
    evidence_id,
    actor_email,
    action,
    details,
    created_at,
):
    serialized_details = json.dumps(
        details,
        sort_keys=True,
        separators=(",", ":"),
    )
    existing_actions = [action]
    if action == "case.created":
        existing_actions.append("CASE_CREATED")
    existing = (
        db.query(AuditLog)
        .filter(
            AuditLog.case_id == case_id,
            AuditLog.evidence_id == evidence_id,
            AuditLog.action.in_(existing_actions),
            AuditLog.details == serialized_details,
        )
        .first()
    )
    if existing:
        return existing

    record = AuditLog(
        case_id=case_id,
        evidence_id=evidence_id,
        actor_email=actor_email,
        action=action,
        details=serialized_details,
        created_at=created_at,
    )
    db.add(record)
    db.flush()
    return record


def seed_demo_data(
    db,
    admin_email,
    storage_dir=STORAGE_DIR,
    departments=None,
    demo_password=None,
):
    """Create the deterministic, fictional case/evidence sample set."""
    admin_email = admin_email.strip().lower()
    qr_permission = db.query(Permission).filter(
        Permission.permission_key == "evidence.qr.manage"
    ).first()
    if qr_permission is None:
        qr_permission = Permission(
            permission_key="evidence.qr.manage",
            resource="evidence",
            action="qr_manage",
            description=(
                "Generate, regenerate, revoke and view evidence QR "
                "lifecycle status."
            ),
        )
        db.add(qr_permission)
        db.flush()

    qr_manage_role_slugs = (
        "super_administrator",
        "senior_investigation_officer",
        "evidence_custodian",
        "forensic_examiner",
        "digital_forensic_analyst",
        "incident_response_officer",
        "evidence_review_officer",
    )
    for role_slug in qr_manage_role_slugs:
        role = db.query(Role).filter(Role.slug == role_slug).first()
        if role is None:
            continue
        assignment = db.query(RolePermission).filter(
            RolePermission.role_id == role.role_id,
            RolePermission.permission_id == qr_permission.permission_id,
        ).first()
        if assignment is None:
            db.add(
                RolePermission(
                    role_id=role.role_id,
                    permission_id=qr_permission.permission_id,
                )
            )

    demo_password = _validate_demo_password(
        demo_password or os.getenv("DEV_DEMO_ACCOUNT_PASSWORD", "")
    )
    if departments is None:
        departments = {
            code: get_or_create_department(db, code, name, description)
            for code, name, description in DEPARTMENTS
        }

    active_roles = (
        db.query(Role)
        .filter(Role.is_active.is_(True))
        .order_by(Role.role_id)
        .all()
    )
    missing_role_departments = {
        role.slug
        for role in active_roles
        if role.slug not in ROLE_ACCOUNT_DEPARTMENTS
    }
    if missing_role_departments:
        raise RuntimeError(
            "No development account department configured for active roles: "
            + ", ".join(sorted(missing_role_departments))
        )

    for role in active_roles:
        department_code = ROLE_ACCOUNT_DEPARTMENTS[role.slug]
        department = departments.get(department_code)
        if not department:
            raise RuntimeError(
                f"Demo department not found for role {role.slug}: "
                f"{department_code}"
            )
        _get_or_create_demo_user(
            db=db,
            admin_email=admin_email,
            email=f"demo.role.{role.slug}@securedocs.dev",
            full_name=f"Demo {role.name}",
            employee_id=f"DEV-{department_code}-{role.slug.upper()}",
            role_slug=role.slug,
            department=department,
            password=demo_password,
        )

    for department_code, email, employee_id in DEPARTMENT_HEAD_ACCOUNTS:
        department = departments.get(department_code)
        if not department:
            raise RuntimeError(
                f"Demo department not found for department head: "
                f"{department_code}"
            )
        _get_or_create_demo_user(
            db=db,
            admin_email=admin_email,
            email=email,
            full_name=f"Demo {department_code} Department Head",
            employee_id=employee_id,
            role_slug="department_head",
            department=department,
            password=demo_password,
        )

    for sample in DEMO_ACCESS_REQUESTS:
        department = departments[sample["requester_department"]]
        _get_or_create_demo_user(
            db=db,
            admin_email=admin_email,
            email=sample["requester_email"],
            full_name=sample["requester_name"],
            employee_id=sample["requester_employee_id"],
            role_slug=sample["requester_role"],
            department=department,
            password=demo_password,
        )
        legacy_email = sample["requester_email"].replace(
            "@securedocs.dev", "@samples.invalid"
        )
        legacy_user = (
            db.query(User)
            .filter(User.email == legacy_email)
            .first()
        )
        if legacy_user and legacy_user.is_active:
            legacy_user.is_active = False

    owners = {}
    custodians = {}
    cases_by_id = {}

    for sample in DEMO_CASES:
        department = departments[sample["department_code"]]
        if not department.is_active:
            raise RuntimeError(
                f"Demo department is inactive: {sample['department_code']}"
            )

        code = sample["department_code"].lower()
        owner_email = sample.get(
            "owner_email",
            f"demo.{code}.investigator@securedocs.dev",
        )
        custodian_email = f"demo.custodian.{code}@securedocs.dev"
        legacy_owner_email = f"demo.{code}.investigator@samples.invalid"
        legacy_custodian_email = (
            f"demo.custodian.{code}@samples.invalid"
        )
        owners[sample["case_id"]] = _get_or_create_demo_user(
            db=db,
            admin_email=admin_email,
            email=owner_email,
            full_name=sample["owner_name"],
            employee_id=sample["owner_employee_id"],
            role_slug=sample["owner_role"],
            department=department,
            password=demo_password,
        )
        custodians[sample["case_id"]] = _get_or_create_demo_user(
            db=db,
            admin_email=admin_email,
            email=custodian_email,
            full_name=f"Demo {sample['department_code']} Evidence Custodian",
            employee_id=sample["custodian_employee_id"],
            role_slug="evidence_custodian",
            department=department,
            password=demo_password,
        )

        case = db.query(Case).filter(Case.case_id == sample["case_id"]).first()
        if not case:
            case = Case(
                case_id=sample["case_id"],
                case_title=sample["case_title"],
                description=sample["description"],
                case_type=sample["case_type"],
                incident_date=sample["incident_date"],
                department_id=department.department_id,
                created_by=owner_email,
                status=sample["status"],
                created_at=sample["created_at"],
            )
            db.add(case)
            db.flush()
        elif case.department_id != department.department_id:
            raise RuntimeError(
                f"Demo case identifier is already used by another department: "
                f"{sample['case_id']}"
            )
        elif case.created_by == legacy_owner_email:
            case.created_by = owner_email

        cases_by_id[sample["case_id"]] = case
        legacy_assignment = (
            db.query(CaseAssignment)
            .filter(
                CaseAssignment.case_id == sample["case_id"],
                CaseAssignment.user_email == legacy_owner_email,
            )
            .first()
        )
        assignment = (
            db.query(CaseAssignment)
            .filter(
                CaseAssignment.case_id == sample["case_id"],
                CaseAssignment.user_email == owner_email,
            )
            .first()
        )
        if legacy_assignment and not assignment:
            legacy_assignment.user_email = owner_email
            db.flush()
        elif legacy_assignment and assignment:
            db.delete(legacy_assignment)
            db.flush()
        elif not assignment:
            db.add(
                CaseAssignment(
                    case_id=sample["case_id"],
                    user_email=owner_email,
                )
            )
            db.flush()

        for legacy_email in (legacy_owner_email, legacy_custodian_email):
            legacy_user = (
                db.query(User)
                .filter(User.email == legacy_email)
                .first()
            )
            if legacy_user and legacy_user.is_active:
                legacy_user.is_active = False

        _ensure_demo_audit_event(
            db=db,
            case_id=sample["case_id"],
            evidence_id=None,
            actor_email=admin_email,
            action="case.created",
            details={
                "case_number": sample["case_id"],
                "source": "demo_seed",
            },
            created_at=sample["created_at"],
        )

    for sample in DEMO_CASES:
        owner_email = owners[sample["case_id"]].email
        custodian_email = custodians[sample["case_id"]].email
        for evidence_record in sample["evidence"]:
            evidence_id = evidence_record["evidence_id"]
            plaintext = evidence_record["content"].encode("utf-8")
            expected_hash = hashlib.sha256(plaintext).hexdigest()
            evidence = (
                db.query(Evidence)
                .filter(Evidence.evidence_id == evidence_id)
                .first()
            )
            if evidence and (
                evidence.case_id != sample["case_id"]
                or evidence.sha256_hash != expected_hash
            ):
                raise RuntimeError(
                    f"Demo evidence identifier conflicts with existing data: {evidence_id}"
                )

            unavailable = bool(
                evidence
                and evidence.status in {"Disposal Pending", "Disposed"}
            )
            if unavailable:
                target = storage_dir / "demo" / f"{evidence_id}.sdems"
                filename = target.name
                file_size = len(plaintext)
                content_hash = expected_hash
            else:
                target, filename, file_size, content_hash = (
                    _ensure_encrypted_demo_file(storage_dir, evidence_record)
                )

            if not evidence:
                evidence = Evidence(
                    evidence_id=evidence_id,
                    case_id=sample["case_id"],
                    original_filename=evidence_record["original_filename"],
                    stored_filename=filename,
                    file_path=str(target.resolve()),
                    file_type=evidence_record["file_type"],
                    file_size=file_size,
                    sha256_hash=content_hash,
                    uploaded_by=owner_email,
                    status="Collected",
                    uploaded_at=evidence_record["uploaded_at"],
                    retention_until=evidence_record["retention_until"],
                    legal_hold=evidence_record["legal_hold"],
                )
                db.add(evidence)
                db.flush()
            elif evidence.uploaded_by == legacy_owner_email:
                evidence.uploaded_by = owner_email

            storage_key = f"demo/{filename}"
            storage_reference = (
                db.query(EvidenceStorageReference)
                .filter(
                    EvidenceStorageReference.evidence_id == evidence_id
                )
                .first()
            )
            if storage_reference:
                if (
                    storage_reference.storage_provider != "local"
                    or storage_reference.storage_key != storage_key
                ):
                    raise RuntimeError(
                        f"Demo evidence storage reference conflicts with existing data: {evidence_id}"
                    )
            else:
                db.add(
                    EvidenceStorageReference(
                        evidence_id=evidence_id,
                        storage_provider="local",
                        storage_key=storage_key,
                        storage_uri=None,
                        legacy_path=None,
                    )
                )
                db.flush()

            custody = (
                db.query(EvidenceCustody)
                .filter(EvidenceCustody.evidence_id == evidence_id)
                .first()
            )
            assigned_at = evidence_record["uploaded_at"] + timedelta(minutes=5)
            if not custody:
                db.add(
                    EvidenceCustody(
                        custody_id=_stable_id(f"custody:{evidence_id}"),
                        evidence_id=evidence_id,
                        current_custodian_email=custodian_email,
                        assigned_by_email=admin_email,
                        assigned_at=assigned_at,
                        updated_at=assigned_at,
                    )
                )
                db.flush()
            elif custody.current_custodian_email == legacy_custodian_email:
                custody.current_custodian_email = custodian_email

            _ensure_demo_audit_event(
                db=db,
                case_id=sample["case_id"],
                evidence_id=evidence_id,
                actor_email=admin_email,
                action="EVIDENCE_UPLOADED",
                details={
                    "filename": evidence_record["original_filename"],
                    "sha256": content_hash,
                    "source": "demo_seed",
                },
                created_at=evidence_record["uploaded_at"],
            )
            _ensure_demo_audit_event(
                db=db,
                case_id=sample["case_id"],
                evidence_id=evidence_id,
                actor_email=admin_email,
                action="CUSTODY_ASSIGNED",
                details={
                    "custodian_email": custodian_email,
                    "source": "demo_seed",
                },
                created_at=assigned_at,
            )
            if not unavailable:
                _ensure_demo_audit_event(
                    db=db,
                    case_id=sample["case_id"],
                    evidence_id=evidence_id,
                    actor_email=admin_email,
                    action="INTEGRITY_VERIFIED",
                    details={
                        "result": "verified",
                        "sha256": content_hash,
                        "source": "demo_seed",
                    },
                    created_at=assigned_at + timedelta(minutes=1),
                )

    permissions = {
        permission.permission_key: permission
        for permission in db.query(Permission).filter(
            Permission.permission_key.in_(
                {request["permission_key"] for request in DEMO_ACCESS_REQUESTS}
            )
        )
    }
    if len(permissions) != len(
        {request["permission_key"] for request in DEMO_ACCESS_REQUESTS}
    ):
        raise RuntimeError("Required access-request permission is not seeded.")

    now = datetime.now(timezone.utc)
    for sample in DEMO_ACCESS_REQUESTS:
        evidence = (
            db.query(Evidence)
            .filter(Evidence.evidence_id == sample["evidence_id"])
            .first()
        )
        case = cases_by_id[evidence.case_id]
        request_id = _stable_id(sample["request_key"])
        access_request = (
            db.query(AccessRequest)
            .filter(AccessRequest.request_id == request_id)
            .first()
        )
        if not access_request:
            access_request = AccessRequest(
                request_id=request_id,
                requester_email=sample["requester_email"],
                permission_id=permissions[sample["permission_key"]].permission_id,
                scope_type="evidence",
                scope_id=sample["evidence_id"],
                reason=sample["reason"],
                requested_starts_at=now + timedelta(minutes=1),
                requested_expires_at=now + timedelta(days=30),
                status="pending",
                created_at=now,
                updated_at=now,
            )
            db.add(access_request)
            db.flush()
        elif access_request.requester_email.endswith("@samples.invalid"):
            access_request.requester_email = sample["requester_email"]

        approval = (
            db.query(AccessRequestApproval)
            .filter(
                AccessRequestApproval.request_id == request_id,
                AccessRequestApproval.department_id == case.department_id,
            )
            .first()
        )
        if not approval:
            db.add(
                AccessRequestApproval(
                    approval_id=_stable_id(f"approval:{request_id}"),
                    request_id=request_id,
                    department_id=case.department_id,
                    decision="pending",
                    created_at=now,
                )
            )
            db.flush()

        _ensure_demo_audit_event(
            db=db,
            case_id=case.case_id,
            evidence_id=evidence.evidence_id,
            actor_email=sample["requester_email"],
            action="ACCESS_REQUEST_CREATED",
            details={
                "permission": sample["permission_key"],
                "request_id": request_id,
                "source": "demo_seed",
            },
            created_at=now,
        )

    return {
        "cases": len(DEMO_CASES),
        "evidence": sum(len(sample["evidence"]) for sample in DEMO_CASES),
        "access_requests": len(DEMO_ACCESS_REQUESTS),
    }


def main():
    environment = os.getenv("APP_ENV", "development").strip().lower()
    if environment != "development":
        raise RuntimeError(
            "seed_p0_dev.py is restricted to APP_ENV=development."
        )

    admin_email = (
        os.getenv("DEV_SUPER_ADMIN_EMAIL", "superadmin@securedocs.dev")
        .strip()
        .lower()
    )
    admin_name = os.getenv("DEV_SUPER_ADMIN_NAME", "Dev Super Admin").strip()
    admin_password = os.getenv("DEV_SUPER_ADMIN_PASSWORD", "")
    demo_password = _validate_demo_password(
        os.getenv("DEV_DEMO_ACCOUNT_PASSWORD", "")
    )

    if len(admin_password) < 12 or len(admin_password) > 128:
        raise RuntimeError(
            "DEV_SUPER_ADMIN_PASSWORD must be set in backend/.env "
            "(12-128 characters) for the initial Super Admin bootstrap."
        )

    db = SessionLocal()
    try:
        role = (
            db.query(Role)
            .filter(Role.slug == "super_administrator", Role.is_active.is_(True))
            .first()
        )
        if not role:
            raise RuntimeError("Active super_administrator role not found.")
        permission_count = (
            db.query(RolePermission)
            .filter(RolePermission.role_id == role.role_id)
            .count()
        )
        total_permission_count = db.query(Permission).count()
        if (
            total_permission_count == 0
            or permission_count != total_permission_count
        ):
            raise RuntimeError(
                "Expected the Super Admin to have all seeded permissions, "
                f"found {permission_count} of {total_permission_count}."
            )

        departments = {}
        for code, name, description in DEPARTMENTS:
            departments[code] = get_or_create_department(
                db, code, name, description
            )

        user = db.query(User).filter(User.email == admin_email).first()
        if user:
            print(f"super admin exists: {admin_email} (password unchanged)")
            if not user.is_active:
                user.is_active = True
                print("super admin re-activated")
        else:
            user = User(
                email=admin_email,
                full_name=admin_name,
                password=hash_password(admin_password),
                role="administrator",
                is_active=True,
                created_at=datetime.now(timezone.utc),
            )
            db.add(user)
            db.flush()
            print(f"super admin created: {admin_email}")
        if not user.employee_id:
            user.employee_id = "DEV-ADM-SUPERADMIN"

        assignment = (
            db.query(UserRole)
            .filter(
                UserRole.user_email == admin_email,
                UserRole.role_id == role.role_id,
            )
            .first()
        )
        if not assignment:
            db.add(
                UserRole(
                    user_email=admin_email,
                    role_id=role.role_id,
                    assigned_by_email=None,
                    assigned_at=datetime.now(timezone.utc),
                )
            )
            db.flush()
            print("super admin role assigned")
        else:
            print("super admin role exists")

        # Dev convenience memberships: primary INV (smoke cases live there),
        # secondary ADM. Existing memberships are never altered.
        get_or_create_membership(
            db, admin_email, departments["INV"].department_id, True
        )
        get_or_create_membership(
            db, admin_email, departments["ADM"].department_id, False
        )

        # Default approver for every department/resource: the Super Admin.
        # Replace by department heads in real deployments (P1+ decision).
        for dept in departments.values():
            for resource_type in ("case", "evidence"):
                get_or_create_authority(db, dept.department_id, admin_email, resource_type)

        demo_summary = seed_demo_data(
            db,
            admin_email,
            departments=departments,
            demo_password=demo_password,
        )
        db.commit()

        print("\nSeed complete:")
        print(f"  departments: {db.query(Department).count()}")
        print(f"  users: {db.query(User).count()}")
        print(f"  user_roles: {db.query(UserRole).count()}")
        print(f"  user_departments: {db.query(UserDepartment).count()}")
        print(
            "  approval_authorities: "
            f"{db.query(DepartmentApprovalAuthority).count()}"
        )
        print(f"  demo_cases: {demo_summary['cases']}")
        print(f"  demo_evidence: {demo_summary['evidence']}")
        print(f"  demo_access_requests: {demo_summary['access_requests']}")
        print(f"  super admin email: {admin_email}")
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    main()
