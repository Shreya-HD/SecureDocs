"""P0 local-dev seed: 12 departments, default approvers, Super Admin.

Idempotent: safe to run repeatedly against the local scratch database.
Existing rows are reused and never duplicated; an existing Super Admin
password is never reset by rerunning this script.

Department names/codes are taken verbatim from PROJECT_HANDOFF.md section 6.
Credentials come from the environment (see backend/.env):
  DEV_SUPER_ADMIN_EMAIL, DEV_SUPER_ADMIN_PASSWORD, DEV_SUPER_ADMIN_NAME
"""

import os
import uuid
from datetime import datetime, timezone

from dotenv import load_dotenv

load_dotenv()

from database import SessionLocal
from db_models import User
from rbac_models import (
    Department,
    DepartmentApprovalAuthority,
    Role,
    RolePermission,
    UserDepartment,
    UserRole,
)
from auth import hash_password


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
]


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


def main():
    admin_email = (
        os.getenv("DEV_SUPER_ADMIN_EMAIL", "superadmin@securedocs.dev")
        .strip()
        .lower()
    )
    admin_name = os.getenv("DEV_SUPER_ADMIN_NAME", "Dev Super Admin").strip()
    admin_password = os.getenv("DEV_SUPER_ADMIN_PASSWORD", "")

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
        if permission_count != 34:
            raise RuntimeError(
                f"Expected 34 Super Admin permissions, found {permission_count}."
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
        print(f"  super admin email: {admin_email}")
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    main()
