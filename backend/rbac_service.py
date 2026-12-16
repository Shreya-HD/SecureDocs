
"""RBAC permission and resource-scope evaluation for SecureDocs.

Provides:
1. Active-user and role checks.
2. Role-based permission evaluation.
3. Exact temporary-access grant evaluation.
4. Department membership and case-scope evaluation.
5. Departmental approval-authority validation.
6. Exact evidence-level authorization.
"""

from datetime import datetime, timezone

from sqlalchemy.orm import Session

from db_models import Case, CaseAssignment, User
from rbac_models import (
    AccessRequest,
    Department,
    DepartmentApprovalAuthority,
    Permission,
    Role,
    RolePermission,
    TemporaryAccessGrant,
    UserDepartment,
    UserRole,
)


# =======================================
# LEGACY ROLE COMPATIBILITY
# =======================================

LEGACY_ROLE_TO_SLUG = {
    "administrator": "system_administrator",
    "auditor": "external_auditor",
    "investigator": "investigation_officer",
    "authorized_officer": "evidence_collection_officer",
    "viewer": "read_only_viewer",
}


# =======================================
# TIME HELPER
# =======================================

def current_utc_time() -> datetime:
    return datetime.now(timezone.utc)


# =======================================
# ACTIVE USER CHECK
# =======================================

def is_user_active(db: Session, user_email: str) -> bool:
    """Return True only when the account exists and is active."""

    if not user_email:
        return False

    user = (
        db.query(User)
        .filter(
            User.email == user_email,
            User.is_active.is_(True),
        )
        .first()
    )

    return user is not None


# =======================================
# ACTIVE DEPARTMENT CHECK
# =======================================

def is_department_active(
    db: Session,
    department_id: str,
) -> bool:
    """Check whether a department exists and is active."""

    if not department_id:
        return False

    department = (
        db.query(Department.department_id)
        .filter(
            Department.department_id == department_id,
            Department.is_active.is_(True),
        )
        .first()
    )

    return department is not None


# =======================================
# USER ROLE HELPERS
# =======================================

def get_user_role_slugs(
    db: Session,
    user_email: str,
) -> list[str]:
    """Return active role slugs assigned to an active user."""

    if not is_user_active(db, user_email):
        return []

    rows = (
        db.query(Role.slug)
        .join(
            UserRole,
            UserRole.role_id == Role.role_id,
        )
        .filter(
            UserRole.user_email == user_email,
            Role.is_active.is_(True),
        )
        .order_by(Role.slug.asc())
        .all()
    )

    if rows:
        return [row[0] for row in rows]

    # Legacy fallback during migration compatibility.
    user = (
        db.query(User)
        .filter(User.email == user_email)
        .first()
    )

    if user and user.role in LEGACY_ROLE_TO_SLUG:
        return [LEGACY_ROLE_TO_SLUG[user.role]]

    return []


# =======================================
# ROLE PERMISSION CHECK
# =======================================

def user_has_role_permission(
    db: Session,
    user_email: str,
    permission_key: str,
) -> bool:
    """Check whether an active assigned role grants a permission."""

    if not is_user_active(db, user_email):
        return False

    result = (
        db.query(RolePermission.role_id)
        .join(
            UserRole,
            UserRole.role_id == RolePermission.role_id,
        )
        .join(
            Permission,
            Permission.permission_id == RolePermission.permission_id,
        )
        .join(
            Role,
            Role.role_id == UserRole.role_id,
        )
        .filter(
            UserRole.user_email == user_email,
            Role.is_active.is_(True),
            Permission.permission_key == permission_key,
        )
        .first()
    )

    return result is not None


# =======================================
# TEMPORARY ACCESS GRANT CHECK
# =======================================

def has_active_temporary_grant(
    db: Session,
    user_email: str,
    permission_key: str,
    scope_type: str,
    scope_id: str,
) -> bool:
    """Check an exact, unexpired and unrevoked temporary grant."""

    if not all((user_email, permission_key, scope_type, scope_id)):
        return False

    if not is_user_active(db, user_email):
        return False

    now = current_utc_time()

    grant = (
        db.query(TemporaryAccessGrant.grant_id)
        .join(
            Permission,
            Permission.permission_id
            == TemporaryAccessGrant.permission_id,
        )
        .filter(
            TemporaryAccessGrant.user_email == user_email,
            Permission.permission_key == permission_key,
            TemporaryAccessGrant.scope_type == scope_type,
            TemporaryAccessGrant.scope_id == str(scope_id),
            TemporaryAccessGrant.starts_at <= now,
            TemporaryAccessGrant.expires_at > now,
            TemporaryAccessGrant.revoked_at.is_(None),
        )
        .first()
    )

    return grant is not None


# =======================================
# COMBINED PERMISSION CHECK
# =======================================

def user_has_permission(
    db: Session,
    user_email: str,
    permission_key: str,
    *,
    scope_type: str | None = None,
    scope_id: str | None = None,
) -> bool:
    """
    Check role permission or an exact temporary grant.

    Resource-specific authorization must additionally verify scope.
    """

    if user_has_role_permission(
        db,
        user_email,
        permission_key,
    ):
        return True

    if not scope_type or not scope_id:
        return False

    return has_active_temporary_grant(
        db,
        user_email,
        permission_key,
        scope_type,
        scope_id,
    )


# =======================================
# DEPARTMENT MEMBERSHIP CHECK
# =======================================

def user_belongs_to_department(
    db: Session,
    user_email: str,
    department_id: str,
) -> bool:
    """Check active user membership in an active department."""

    if not user_email or not department_id:
        return False

    if not is_user_active(db, user_email):
        return False

    if not is_department_active(db, department_id):
        return False

    membership = (
        db.query(UserDepartment.user_email)
        .filter(
            UserDepartment.user_email == user_email,
            UserDepartment.department_id == department_id,
        )
        .first()
    )

    return membership is not None


# =======================================
# CASE SCOPE CHECK
# =======================================

def user_has_case_scope(
    db: Session,
    user_email: str,
    case: Case,
) -> bool:
    """
    Check whether an active user has a normal relationship with a case.

    Valid relationships:
    1. Case creator.
    2. Explicit case assignment.
    3. Membership in the case's active department.
    """

    if not case or not is_user_active(db, user_email):
        return False

    if case.created_by == user_email:
        return True

    assignment = (
        db.query(CaseAssignment.case_id)
        .filter(
            CaseAssignment.case_id == case.case_id,
            CaseAssignment.user_email == user_email,
        )
        .first()
    )

    if assignment is not None:
        return True

    if case.department_id:
        return user_belongs_to_department(
            db,
            user_email,
            case.department_id,
        )

    return False


# =======================================
# COMPLETE CASE AUTHORIZATION
# =======================================

def user_can_access_case(
    db: Session,
    user_email: str,
    permission_key: str,
    case: Case,
) -> bool:
    """
    Check permission and case scope.

    Access is allowed through:
    1. Super Administrator with the requested role permission.
    2. Normal role permission AND case relationship.
    3. Exact active temporary grant for this case and permission.
    """

    if not case or not is_user_active(db, user_email):
        return False

    roles = get_user_role_slugs(db, user_email)

    has_permission = user_has_role_permission(
        db,
        user_email,
        permission_key,
    )

    # Super Administrator has global access only to operations
    # explicitly granted to that role.
    if "super_administrator" in roles and has_permission:
        return True

    # Normal users must have both permission and case scope.
    if (
        has_permission
        and user_has_case_scope(db, user_email, case)
    ):
        return True

    # Authorized users may have an exact temporary case grant.
    return has_active_temporary_grant(
        db,
        user_email,
        permission_key,
        "case",
        case.case_id,
    )


# =======================================
# DEPARTMENT APPROVAL AUTHORITY CHECK
# =======================================

def user_is_department_approver(
    db: Session,
    approver_email: str,
    department_id: str,
    resource_type: str,
    requester_email: str | None = None,
) -> bool:
    """
    Check explicit departmental approval authority.

    Requirements:
    - Approver account must be active.
    - Department must be active.
    - Authority must be explicitly configured.
    - Authority must match the requested resource type.
    - Authority must be within its validity period.
    - Authority must not be revoked.
    - Approver cannot approve their own request.
    - Super Administrators may override departmental authority.
    """

    if not all(
        (approver_email, department_id, resource_type)
    ):
        return False

    if resource_type not in ("case", "evidence"):
        return False

    if requester_email and approver_email == requester_email:
        return False

    if not is_user_active(db, approver_email):
        return False

    if not is_department_active(db, department_id):
        return False

    if "super_administrator" in get_user_role_slugs(db, approver_email):
        return user_has_role_permission(
            db,
            approver_email,
            "access_requests.review",
        )

    now = current_utc_time()

    authority = (
        db.query(DepartmentApprovalAuthority.authority_id)
        .filter(
            DepartmentApprovalAuthority.department_id == department_id,
            DepartmentApprovalAuthority.user_email == approver_email,
            DepartmentApprovalAuthority.resource_type == resource_type,
            DepartmentApprovalAuthority.is_active.is_(True),
            DepartmentApprovalAuthority.valid_from <= now,
            DepartmentApprovalAuthority.revoked_at.is_(None),
            (
                DepartmentApprovalAuthority.valid_until.is_(None)
                | (DepartmentApprovalAuthority.valid_until > now)
            ),
        )
        .first()
    )

    return authority is not None


# =======================================
# ACCESS REQUEST LOOKUP
# =======================================

def get_access_request(
    db: Session,
    request_id: str,
) -> AccessRequest | None:
    """Retrieve an access request by its identifier."""

    if not request_id:
        return None

    return (
        db.query(AccessRequest)
        .filter(AccessRequest.request_id == request_id)
        .first()
    )


# =======================================
# USER PERMISSION LIST
# =======================================

def get_user_permission_keys(
    db: Session,
    user_email: str,
) -> list[str]:
    """Return permissions granted by the user's active roles."""

    if not is_user_active(db, user_email):
        return []

    rows = (
        db.query(Permission.permission_key)
        .join(
            RolePermission,
            RolePermission.permission_id == Permission.permission_id,
        )
        .join(
            Role,
            Role.role_id == RolePermission.role_id,
        )
        .join(
            UserRole,
            UserRole.role_id == Role.role_id,
        )
        .filter(
            UserRole.user_email == user_email,
            Role.is_active.is_(True),
        )
        .distinct()
        .order_by(Permission.permission_key.asc())
        .all()
    )

    return [row[0] for row in rows]


# =======================================
# COMPLETE EVIDENCE AUTHORIZATION
# =======================================

def user_can_access_evidence(
    db: Session,
    user_email: str,
    permission_key: str,
    evidence,
) -> bool:
    """
    Check authorization for one exact evidence record.

    Access is allowed through:
    1. Super Administrator with the requested role permission.
    2. Normal users with required permission AND case scope.
    3. Active temporary grant for the exact evidence or parent case.

    Each operation requires its own permission.
    """

    if not evidence or not is_user_active(db, user_email):
        return False

    case = (
        db.query(Case)
        .filter(Case.case_id == evidence.case_id)
        .first()
    )

    if not case:
        return False

    roles = get_user_role_slugs(db, user_email)

    has_permission = user_has_role_permission(
        db,
        user_email,
        permission_key,
    )

    # Super Administrator can operate globally when the role
    # explicitly grants the requested permission.
    if "super_administrator" in roles and has_permission:
        return True

    # Normal department, creator, and assigned-case authorization.
    if (
        has_permission
        and user_has_case_scope(db, user_email, case)
    ):
        return True

    # Approved temporary access can target either one evidence
    # record or its parent case.
    evidence_grant = has_active_temporary_grant(
        db,
        user_email,
        permission_key,
        "evidence",
        evidence.evidence_id,
    )

    case_grant = has_active_temporary_grant(
        db,
        user_email,
        permission_key,
        "case",
        case.case_id,
    )

    return evidence_grant or case_grant


def user_can_manage_evidence_qr(
    db: Session,
    user_email: str,
    evidence,
) -> bool:
    """Require a role-held QR permission plus exact evidence case scope.

    Temporary grants are intentionally not accepted for QR lifecycle
    management. This permission is role-governed because it controls issuance
    and invalidation of bearer-resolution credentials.
    """
    if not evidence or not is_user_active(db, user_email):
        return False

    if not user_has_role_permission(
        db,
        user_email,
        "evidence.qr.manage",
    ):
        return False

    case = (
        db.query(Case)
        .filter(Case.case_id == evidence.case_id)
        .first()
    )
    if not case:
        return False

    roles = get_user_role_slugs(db, user_email)
    if "super_administrator" in roles:
        return True

    return user_has_case_scope(db, user_email, case)
