
"""SecureDocs access-request and departmental approval service.

Responsibilities:
- Create scoped case/evidence access requests.
- Resolve the department responsible for each resource.
- Validate explicitly configured departmental approvers.
- Prevent self-approval.
- Record departmental approval/rejection decisions.
- Create exact, expiring temporary permission grants.
- Support requester cancellation and authorized revocation.
- Record workflow events in the existing audit_logs table.

Transaction policy:
This service flushes changes but does not commit. The calling API
route must commit the complete operation in one transaction.
"""

import json
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from db_models import AuditLog, Case, Evidence, User
from rbac_models import (
    AccessRequest,
    AccessRequestApproval,
    Department,
    DepartmentApprovalAuthority,
    Permission,
    TemporaryAccessGrant,
    UserDepartment,
)
from rbac_service import (
    get_user_role_slugs,
    has_active_temporary_grant,
    user_can_access_case,
    user_has_role_permission,
    user_has_case_scope,
)


# Only these narrowly scoped permissions can initially be requested.
ALLOWED_REQUEST_PERMISSIONS = {
    "case": {
        "cases.view",
    },
    "evidence": {
        "evidence.view",
        "evidence.download",
    },
}


def utc_now():
    return datetime.now(timezone.utc)


def _ensure_active_user(db: Session, email: str):
    user = (
        db.query(User)
        .filter(User.email == email)
        .first()
    )

    if not user or not user.is_active:
        raise PermissionError("User is missing or inactive.")

    return user


def _require_permission(
    db: Session,
    email: str,
    permission_key: str,
):
    _ensure_active_user(db, email)

    if not user_has_role_permission(
        db,
        email,
        permission_key,
    ):
        raise PermissionError(
            f"Missing required permission: {permission_key}"
        )


def _write_audit(
    db: Session,
    actor_email: str,
    action: str,
    details: dict,
    case_id: str | None = None,
    evidence_id: str | None = None,
    ip_address: str | None = None,
):
    """Add an audit event to the current database transaction."""

    audit = AuditLog(
        evidence_id=evidence_id,
        case_id=case_id,
        actor_email=actor_email,
        action=action,
        details=json.dumps(details, default=str),
        ip_address=ip_address,
        created_at=utc_now(),
    )

    db.add(audit)
    db.flush()

    return audit


def _resolve_resource(
    db: Session,
    scope_type: str,
    scope_id: str,
):
    """Resolve a case/evidence resource and its responsible department."""

    if scope_type == "case":
        case = (
            db.query(Case)
            .filter(Case.case_id == str(scope_id))
            .first()
        )

        if not case:
            raise ValueError("Case not found.")

        evidence = None

    elif scope_type == "evidence":
        evidence = (
            db.query(Evidence)
            .filter(Evidence.evidence_id == str(scope_id))
            .first()
        )

        if not evidence:
            raise ValueError("Evidence not found.")

        case = (
            db.query(Case)
            .filter(Case.case_id == evidence.case_id)
            .first()
        )

        if not case:
            raise ValueError("Associated case not found.")

    else:
        raise ValueError("Scope must be 'case' or 'evidence'.")

    if not case.department_id:
        raise ValueError(
            "This resource has no assigned department. "
            "Assign it to a department before requesting temporary access."
        )

    department = (
        db.query(Department)
        .filter(
            Department.department_id == case.department_id,
            Department.is_active.is_(True),
        )
        .first()
    )

    if not department:
        raise ValueError(
            "The resource's department is missing or inactive."
        )

    return case, evidence, department


def _requester_already_has_access(
    db: Session,
    email: str,
    permission_key: str,
    scope_type: str,
    scope_id: str,
    case: Case,
):
    """Avoid creating unnecessary requests for existing access."""

    if scope_type == "case":
        return user_can_access_case(
            db,
            email,
            permission_key,
            case,
        )

    if has_active_temporary_grant(
        db,
        email,
        permission_key,
        "evidence",
        scope_id,
    ):
        return True

    return (
        user_has_role_permission(
            db,
            email,
            permission_key,
        )
        and user_has_case_scope(db, email, case)
    )


def _validate_approver(
    db: Session,
    approver_email: str,
    department_id: str,
    resource_type: str,
):
    """
    Require all of the following:
    - Active user.
    - access_requests.review permission.
    - Explicit active departmental approval authority.
    - Current authority validity period.
    - Membership in the relevant department.

    Super Administrators with access_requests.review use the global
    override and do not require a department membership or authority row.
    """

    _require_permission(
        db,
        approver_email,
        "access_requests.review",
    )

    if "super_administrator" in get_user_role_slugs(db, approver_email):
        return None

    now = utc_now()

    authority = (
        db.query(DepartmentApprovalAuthority)
        .filter(
            DepartmentApprovalAuthority.department_id
            == department_id,
            DepartmentApprovalAuthority.user_email
            == approver_email,
            DepartmentApprovalAuthority.resource_type
            == resource_type,
            DepartmentApprovalAuthority.is_active.is_(True),
            DepartmentApprovalAuthority.valid_from <= now,
            DepartmentApprovalAuthority.revoked_at.is_(None),
        )
        .first()
    )

    if not authority:
        raise PermissionError(
            "You are not configured as an active approver "
            "for this department and resource type."
        )

    if (
        authority.valid_until is not None
        and authority.valid_until <= now
    ):
        raise PermissionError(
            "Your departmental approval authority has expired."
        )

    membership = (
        db.query(UserDepartment)
        .filter(
            UserDepartment.user_email == approver_email,
            UserDepartment.department_id == department_id,
        )
        .first()
    )

    if not membership:
        raise PermissionError(
            "The approver is not a member of this department."
        )

    return authority


# ==========================================================
# CREATE ACCESS REQUEST
# ==========================================================

def create_access_request(
    db: Session,
    requester_email: str,
    permission_key: str,
    scope_type: str,
    scope_id: str,
    reason: str,
    requested_starts_at: datetime,
    requested_expires_at: datetime,
    ip_address: str | None = None,
):
    _require_permission(
        db,
        requester_email,
        "access_requests.create",
    )

    if not reason or not reason.strip():
        raise ValueError("A reason for requesting access is required.")

    if len(reason.strip()) > 2000:
        raise ValueError("The request reason is too long.")

    allowed = ALLOWED_REQUEST_PERMISSIONS.get(scope_type)

    if not allowed or permission_key not in allowed:
        raise ValueError(
            "The requested permission is not allowed for this resource type."
        )

    if (
        requested_starts_at.tzinfo is None
        or requested_expires_at.tzinfo is None
    ):
        raise ValueError(
            "Request start and expiry timestamps must include a timezone."
        )

    now = utc_now()

    if requested_starts_at < now:
        raise ValueError("The requested start time cannot be in the past.")

    if requested_expires_at <= requested_starts_at:
        raise ValueError(
            "The expiry time must be later than the start time."
        )

    case, evidence, department = _resolve_resource(
        db,
        scope_type,
        scope_id,
    )

    if _requester_already_has_access(
        db,
        requester_email,
        permission_key,
        scope_type,
        str(scope_id),
        case,
    ):
        raise ValueError(
            "You already have access to this resource with this permission."
        )

    permission = (
        db.query(Permission)
        .filter(Permission.permission_key == permission_key)
        .first()
    )

    if not permission:
        raise ValueError("Requested permission does not exist.")

    duplicate = (
        db.query(AccessRequest)
        .filter(
            AccessRequest.requester_email == requester_email,
            AccessRequest.permission_id == permission.permission_id,
            AccessRequest.scope_type == scope_type,
            AccessRequest.scope_id == str(scope_id),
            AccessRequest.status == "pending",
        )
        .first()
    )

    if duplicate:
        raise ValueError(
            "You already have a pending request for this permission and resource."
        )

    request = AccessRequest(
        requester_email=requester_email,
        permission_id=permission.permission_id,
        scope_type=scope_type,
        scope_id=str(scope_id),
        reason=reason.strip(),
        requested_starts_at=requested_starts_at,
        requested_expires_at=requested_expires_at,
        status="pending",
        created_at=now,
        updated_at=now,
    )

    db.add(request)
    db.flush()

    approval = AccessRequestApproval(
        request_id=request.request_id,
        department_id=department.department_id,
        decision="pending",
        created_at=now,
    )

    db.add(approval)
    db.flush()

    _write_audit(
        db=db,
        actor_email=requester_email,
        action="ACCESS_REQUEST_CREATED",
        case_id=case.case_id,
        evidence_id=evidence.evidence_id if evidence else None,
        ip_address=ip_address,
        details={
            "request_id": request.request_id,
            "permission": permission_key,
            "scope_type": scope_type,
            "scope_id": str(scope_id),
            "department_id": department.department_id,
            "requested_starts_at": requested_starts_at.isoformat(),
            "requested_expires_at": requested_expires_at.isoformat(),
        },
    )

    return request


# ==========================================================
# APPROVE OR REJECT ACCESS REQUEST
# ==========================================================

def decide_access_request(
    db: Session,
    request_id: str,
    approver_email: str,
    decision: str,
    comments: str | None = None,
    ip_address: str | None = None,
):
    if decision not in {"approved", "rejected"}:
        raise ValueError("Decision must be 'approved' or 'rejected'.")

    if comments and len(comments) > 2000:
        raise ValueError("Approval comments are too long.")

    _require_permission(
        db,
        approver_email,
        "access_requests.review",
    )

    request = (
        db.query(AccessRequest)
        .filter(AccessRequest.request_id == request_id)
        .with_for_update()
        .first()
    )

    if not request:
        raise ValueError("Access request not found.")

    if request.status != "pending":
        raise ValueError(
            f"This request cannot be decided because its status is '{request.status}'."
        )

    now = utc_now()

    if request.requested_expires_at <= now:
        raise ValueError("This access request has expired.")

    case, evidence, department = _resolve_resource(
        db,
        request.scope_type,
        request.scope_id,
    )

    if approver_email == request.requester_email:
        raise PermissionError(
            "You cannot approve or reject your own access request."
        )

    _validate_approver(
        db,
        approver_email,
        department.department_id,
        request.scope_type,
    )
    is_super_admin_override = (
        "super_administrator" in get_user_role_slugs(db, approver_email)
    )
    approver_role = (
        "super_administrator"
        if is_super_admin_override
        else "department_approver"
    )

    approval = (
        db.query(AccessRequestApproval)
        .filter(
            AccessRequestApproval.request_id == request.request_id,
            AccessRequestApproval.department_id == department.department_id,
        )
        .with_for_update()
        .first()
    )

    if not approval:
        raise ValueError(
            "No departmental approval record exists for this request."
        )

    if approval.decision != "pending":
        raise ValueError("This department has already decided this request.")

    approval.decision = decision
    approval.decided_by_email = approver_email
    approval.comments = comments.strip() if comments else None
    approval.decided_at = now

    # Important: flush the approval decision before querying all
    # approval records to determine whether the request is fully approved.
    # This does not commit the transaction.
    db.flush()

    request.updated_at = now

    if decision == "rejected":
        request.status = "rejected"
        request.decided_at = now

    else:
        approvals = (
            db.query(AccessRequestApproval)
            .filter(
                AccessRequestApproval.request_id == request.request_id
            )
            .all()
        )

        if any(item.decision == "rejected" for item in approvals):
            request.status = "rejected"
            request.decided_at = now

        elif all(item.decision == "approved" for item in approvals):
            request.status = "approved"
            request.decided_at = now

            permission = (
                db.query(Permission)
                .filter(
                    Permission.permission_id == request.permission_id
                )
                .first()
            )

            if not permission:
                raise ValueError("The requested permission no longer exists.")

            existing_grant = (
                db.query(TemporaryAccessGrant)
                .filter(
                    TemporaryAccessGrant.access_request_id
                    == request.request_id
                )
                .first()
            )

            if existing_grant:
                raise ValueError(
                    "A temporary grant already exists for this request."
                )

            grant = TemporaryAccessGrant(
                user_email=request.requester_email,
                granted_by_email=approver_email,
                permission_id=permission.permission_id,
                scope_type=request.scope_type,
                scope_id=request.scope_id,
                reason=request.reason,
                starts_at=request.requested_starts_at,
                expires_at=request.requested_expires_at,
                revoked_at=None,
                access_request_id=request.request_id,
                created_at=now,
            )

            db.add(grant)
            db.flush()

            _write_audit(
                db=db,
                actor_email=approver_email,
                action="TEMPORARY_ACCESS_GRANTED",
                case_id=case.case_id,
                evidence_id=evidence.evidence_id if evidence else None,
                ip_address=ip_address,
                details={
                    "request_id": request.request_id,
                    "grant_id": grant.grant_id,
                    "user_email": request.requester_email,
                    "permission": permission.permission_key,
                    "scope_type": request.scope_type,
                    "scope_id": request.scope_id,
                    "starts_at": grant.starts_at.isoformat(),
                    "expires_at": grant.expires_at.isoformat(),
                    "approver_role": approver_role,
                },
            )

    _write_audit(
        db=db,
        actor_email=approver_email,
        action=(
            "ACCESS_REQUEST_APPROVED"
            if decision == "approved"
            else "ACCESS_REQUEST_REJECTED"
        ),
        case_id=case.case_id,
        evidence_id=evidence.evidence_id if evidence else None,
        ip_address=ip_address,
        details={
            "request_id": request.request_id,
            "department_id": department.department_id,
            "decision": decision,
            "comments": comments,
            "final_request_status": request.status,
            "approver_role": approver_role,
            "super_administrator_override": is_super_admin_override,
        },
    )

    db.flush()

    return request


# ==========================================================
# CANCEL ACCESS REQUEST
# ==========================================================

def cancel_access_request(
    db: Session,
    request_id: str,
    requester_email: str,
    ip_address: str | None = None,
):
    _ensure_active_user(db, requester_email)

    request = (
        db.query(AccessRequest)
        .filter(AccessRequest.request_id == request_id)
        .with_for_update()
        .first()
    )

    if not request:
        raise ValueError("Access request not found.")

    if request.requester_email != requester_email:
        raise PermissionError(
            "You can cancel only your own access requests."
        )

    if request.status != "pending":
        raise ValueError("Only pending requests can be cancelled.")

    case, evidence, _department = _resolve_resource(
        db,
        request.scope_type,
        request.scope_id,
    )

    now = utc_now()

    request.status = "cancelled"
    request.updated_at = now
    request.decided_at = now

    _write_audit(
        db=db,
        actor_email=requester_email,
        action="ACCESS_REQUEST_CANCELLED",
        case_id=case.case_id,
        evidence_id=evidence.evidence_id if evidence else None,
        ip_address=ip_address,
        details={
            "request_id": request.request_id,
            "scope_type": request.scope_type,
            "scope_id": request.scope_id,
        },
    )

    db.flush()

    return request


# ==========================================================
# REVOKE TEMPORARY ACCESS
# ==========================================================

def revoke_temporary_access(
    db: Session,
    grant_id: str,
    approver_email: str,
    reason: str,
    ip_address: str | None = None,
):
    if not reason or not reason.strip():
        raise ValueError("A revocation reason is required.")

    if len(reason.strip()) > 2000:
        raise ValueError("The revocation reason is too long.")

    _require_permission(
        db,
        approver_email,
        "access_requests.review",
    )

    grant = (
        db.query(TemporaryAccessGrant)
        .filter(TemporaryAccessGrant.grant_id == grant_id)
        .with_for_update()
        .first()
    )

    if not grant:
        raise ValueError("Temporary access grant not found.")

    if grant.revoked_at is not None:
        raise ValueError("This temporary grant has already been revoked.")

    if grant.scope_type not in {"case", "evidence"}:
        raise ValueError("This grant has an unsupported resource scope.")

    case, evidence, department = _resolve_resource(
        db,
        grant.scope_type,
        grant.scope_id,
    )

    if approver_email == grant.user_email:
        raise PermissionError(
            "You cannot revoke your own temporary access through this workflow."
        )

    _validate_approver(
        db,
        approver_email,
        department.department_id,
        grant.scope_type,
    )

    now = utc_now()
    grant.revoked_at = now

    _write_audit(
        db=db,
        actor_email=approver_email,
        action="TEMPORARY_ACCESS_REVOKED",
        case_id=case.case_id,
        evidence_id=evidence.evidence_id if evidence else None,
        ip_address=ip_address,
        details={
            "grant_id": grant.grant_id,
            "access_request_id": grant.access_request_id,
            "user_email": grant.user_email,
            "scope_type": grant.scope_type,
            "scope_id": grant.scope_id,
            "reason": reason.strip(),
            "revoked_at": now.isoformat(),
        },
    )

    db.flush()

    return grant
