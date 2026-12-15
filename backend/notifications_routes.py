from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from database import get_db
from db_models import AuditLog, Case, Evidence
from dependencies import get_current_user
from rbac_models import (
    AccessRequest,
    AccessRequestApproval,
    Department,
    RegistrationRequest,
    Role,
    TemporaryAccessGrant,
    UserDepartment,
    UserRole,
)
from rbac_service import (
    user_can_access_evidence,
    user_has_role_permission,
    user_is_department_approver,
)


router = APIRouter(prefix="/notifications", tags=["Notifications"])


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _isoformat(value: datetime | None) -> str | None:
    return _as_utc(value).isoformat() if value else None


@router.get("/summary")
def get_notification_summary(
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    email = current_user["email"]
    now = datetime.now(timezone.utc)
    recent_cutoff = now - timedelta(days=7)
    retention_deadline = now + timedelta(days=7)
    notifications = []

    def add_notification(
        notification_id: str,
        category: str,
        title: str,
        message: str,
        target: str,
        actionable: bool,
        created_at: datetime | None,
    ):
        notifications.append(
            {
                "id": notification_id,
                "category": category,
                "title": title,
                "message": message,
                "target": target,
                "actionable": actionable,
                "created_at": _isoformat(created_at),
                "_sort_at": _as_utc(created_at) if created_at else now,
            }
        )

    can_review_registrations = (
        user_has_role_permission(db, email, "users.view")
        and user_has_role_permission(db, email, "users.create")
    )
    if can_review_registrations:
        actor_roles = {
            row[0]
            for row in (
                db.query(Role.slug)
                .join(UserRole, UserRole.role_id == Role.role_id)
                .filter(
                    UserRole.user_email == email,
                    Role.is_active.is_(True),
                )
                .all()
            )
        }
        registrations_query = (
            db.query(RegistrationRequest, Role, Department)
            .join(Role, Role.role_id == RegistrationRequest.requested_role_id)
            .join(
                Department,
                Department.department_id
                == RegistrationRequest.requested_department_id,
            )
            .filter(
                RegistrationRequest.status == "pending",
                RegistrationRequest.email_verified_at.isnot(None),
            )
        )
        if "super_administrator" in actor_roles:
            registrations_query = registrations_query.filter(
                Role.slug == "department_head"
            )
        elif "system_administrator" in actor_roles:
            registrations_query = registrations_query.filter(
                ~Role.slug.in_(
                    {
                        "super_administrator",
                        "system_administrator",
                        "department_head",
                    }
                )
            )
        elif "department_head" in actor_roles:
            department_ids = {
                row[0]
                for row in (
                    db.query(UserDepartment.department_id)
                    .join(
                        Department,
                        Department.department_id
                        == UserDepartment.department_id,
                    )
                    .filter(
                        UserDepartment.user_email == email,
                        Department.is_active.is_(True),
                    )
                    .all()
                )
            }
            registrations_query = registrations_query.filter(
                RegistrationRequest.requested_department_id.in_(
                    department_ids or {""}
                ),
                ~Role.slug.in_(
                    {
                        "super_administrator",
                        "system_administrator",
                        "department_head",
                    }
                ),
            )
        registrations = (
            registrations_query
            .order_by(RegistrationRequest.created_at.desc())
            .limit(50)
            .all()
        )
        for registration, role, department in registrations:
            add_notification(
                notification_id=f"registration:{registration.request_id}",
                category="registration_approval",
                title="Registration approval pending",
                message=(
                    f"{registration.user_email} requested the {role.name} "
                    f"role in {department.name}."
                ),
                target="Registration Approvals",
                actionable=True,
                created_at=registration.created_at,
            )

    if user_has_role_permission(db, email, "access_requests.review"):
        pending_approvals = (
            db.query(AccessRequestApproval, AccessRequest)
            .join(
                AccessRequest,
                AccessRequest.request_id == AccessRequestApproval.request_id,
            )
            .filter(
                AccessRequest.status == "pending",
                AccessRequestApproval.decision == "pending",
                AccessRequest.requester_email != email,
            )
            .order_by(AccessRequest.created_at.desc())
            .all()
        )
        seen_requests = set()
        for approval, access_request in pending_approvals:
            if access_request.request_id in seen_requests:
                continue
            if not user_is_department_approver(
                db,
                email,
                approval.department_id,
                access_request.scope_type,
                access_request.requester_email,
            ):
                continue
            seen_requests.add(access_request.request_id)
            add_notification(
                notification_id=f"access-review:{access_request.request_id}",
                category="access_request_review",
                title="Access request awaiting review",
                message=(
                    f"{access_request.requester_email} requested "
                    f"{access_request.scope_type} access to "
                    f"{access_request.scope_id}."
                ),
                target="Access Requests",
                actionable=True,
                created_at=access_request.created_at,
            )

    if user_has_role_permission(
        db,
        email,
        "evidence.manage_retention",
    ):
        evidence_rows = (
            db.query(Evidence)
            .join(Case, Case.case_id == Evidence.case_id)
            .filter(
                Evidence.retention_until.isnot(None),
                Evidence.retention_until <= retention_deadline,
                Evidence.legal_hold.is_(False),
                func.lower(Evidence.status).notin_(
                    ("disposed", "disposal pending")
                ),
            )
            .order_by(Evidence.retention_until.asc())
            .limit(500)
            .all()
        )
        for evidence in evidence_rows:
            if not user_can_access_evidence(
                db,
                email,
                "evidence.manage_retention",
                evidence,
            ):
                continue
            expired = _as_utc(evidence.retention_until) <= now
            add_notification(
                notification_id=f"retention:{evidence.evidence_id}",
                category=(
                    "evidence.retention_expired"
                    if expired
                    else "evidence.retention_expiring"
                ),
                title=(
                    "Evidence eligible for disposition"
                    if expired
                    else "Evidence retention expiring"
                ),
                message=(
                    f"{evidence.original_filename} in case "
                    f"{evidence.case_id} "
                    + (
                        "has passed its retention date."
                        if expired
                        else "reaches its retention date within 7 days."
                    )
                ),
                target="Evidence Management",
                actionable=expired,
                created_at=evidence.retention_until,
            )

    recent_decisions = (
        db.query(AccessRequestApproval, AccessRequest)
        .join(
            AccessRequest,
            AccessRequest.request_id == AccessRequestApproval.request_id,
        )
        .filter(
            AccessRequestApproval.decision.in_(("approved", "rejected")),
            AccessRequestApproval.decided_at >= recent_cutoff,
            or_(
                AccessRequest.requester_email == email,
                AccessRequestApproval.decided_by_email == email,
            ),
        )
        .order_by(AccessRequestApproval.decided_at.desc())
        .limit(30)
        .all()
    )
    for approval, access_request in recent_decisions:
        decision = approval.decision
        add_notification(
            notification_id=f"access-decision:{approval.approval_id}",
            category="access_request_decision",
            title="Access request decision",
            message=(
                f"A reviewer {decision} your request for "
                f"{access_request.scope_type} {access_request.scope_id}."
                if access_request.requester_email == email
                else (
                    f"You {decision} an access request for "
                    f"{access_request.scope_type} {access_request.scope_id}."
                )
            ),
            target="Access Requests",
            actionable=False,
            created_at=approval.decided_at,
        )

    revoked_grants = (
        db.query(TemporaryAccessGrant)
        .filter(
            TemporaryAccessGrant.user_email == email,
            TemporaryAccessGrant.revoked_at.isnot(None),
            TemporaryAccessGrant.revoked_at >= recent_cutoff,
        )
        .order_by(TemporaryAccessGrant.revoked_at.desc())
        .limit(20)
        .all()
    )
    for grant in revoked_grants:
        add_notification(
            notification_id=f"grant-revoked:{grant.grant_id}",
            category="access_grant_revoked",
            title="Temporary access revoked",
            message=(
                f"Your {grant.scope_type} access to {grant.scope_id} "
                "was revoked."
            ),
            target="Access Requests",
            actionable=False,
            created_at=grant.revoked_at,
        )

    revocation_events = (
        db.query(AuditLog)
        .filter(
            AuditLog.actor_email == email,
            AuditLog.action == "TEMPORARY_ACCESS_REVOKED",
            AuditLog.created_at >= recent_cutoff,
        )
        .order_by(AuditLog.created_at.desc())
        .limit(20)
        .all()
    )
    for event in revocation_events:
        add_notification(
            notification_id=f"grant-revoked-by:{event.audit_id}",
            category="access_grant_revoked",
            title="Temporary access revoked",
            message="You revoked temporary evidence access.",
            target="Access Requests",
            actionable=False,
            created_at=event.created_at,
        )

    notifications.sort(key=lambda item: item["_sort_at"], reverse=True)
    notifications = notifications[:100]
    for notification in notifications:
        notification.pop("_sort_at")

    actionable_count = sum(
        1 for notification in notifications if notification["actionable"]
    )
    return {
        "items": notifications,
        "actionable_count": actionable_count,
        "total_count": len(notifications),
    }
