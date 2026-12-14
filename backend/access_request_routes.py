
"""SecureDocs - Access Request API Routes.

Provides authenticated endpoints for:
- Creating access requests.
- Listing the current user's requests.
- Listing requests awaiting the current user's authorized review.
- Approving or rejecting requests.
- Cancelling pending requests.
- Revoking temporary access grants.

All service operations are committed as one database transaction.
"""

from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from database import get_db
from db_models import Case, Evidence
from dependencies import get_current_user
from rbac_models import (
    AccessRequest,
    AccessRequestApproval,
    Permission,
    TemporaryAccessGrant,
)
from rbac_service import (
    user_has_role_permission,
    user_is_department_approver,
)
from access_request_service import (
    create_access_request,
    decide_access_request,
    cancel_access_request,
    revoke_temporary_access,
)


router = APIRouter(
    prefix="/access-requests",
    tags=["Access Requests"],
)


# ==========================================================
# REQUEST SCHEMAS
# ==========================================================

class AccessRequestCreate(BaseModel):
    permission_key: str = Field(min_length=1, max_length=100)
    scope_type: Literal["case", "evidence"]
    scope_id: str = Field(min_length=1, max_length=100)
    reason: str = Field(min_length=1, max_length=2000)
    requested_starts_at: datetime
    requested_expires_at: datetime


class AccessRequestDecision(BaseModel):
    comments: str | None = Field(default=None, max_length=2000)


class TemporaryGrantRevocation(BaseModel):
    reason: str = Field(min_length=1, max_length=2000)


# ==========================================================
# HELPERS
# ==========================================================

def get_actor_email(current_user: dict) -> str:
    email = current_user.get("email")

    if not email:
        raise HTTPException(
            status_code=401,
            detail="Authenticated user email is unavailable.",
        )

    return email


def get_client_ip(request: Request) -> str | None:
    if request.client:
        return request.client.host

    return None


def require_permission(
    db: Session,
    email: str,
    permission_key: str,
):
    if not user_has_role_permission(
        db,
        email,
        permission_key,
    ):
        raise HTTPException(
            status_code=403,
            detail=f"Missing required permission: {permission_key}",
        )


def handle_service_error(exc: Exception):
    """Convert service exceptions into safe HTTP responses."""

    if isinstance(exc, PermissionError):
        raise HTTPException(
            status_code=403,
            detail=str(exc),
        )

    if isinstance(exc, ValueError):
        message = str(exc)

        if (
            "not found" in message.lower()
            or "does not exist" in message.lower()
        ):
            raise HTTPException(
                status_code=404,
                detail=message,
            )

        raise HTTPException(
            status_code=400,
            detail=message,
        )

    raise exc


def serialize_access_request(
    db: Session,
    access_request: AccessRequest,
):
    permission = (
        db.query(Permission)
        .filter(
            Permission.permission_id == access_request.permission_id
        )
        .first()
    )

    approvals = (
        db.query(AccessRequestApproval)
        .filter(
            AccessRequestApproval.request_id
            == access_request.request_id
        )
        .all()
    )

    return {
        "request_id": access_request.request_id,
        "requester_email": access_request.requester_email,
        "permission_key": (
            permission.permission_key if permission else None
        ),
        "scope_type": access_request.scope_type,
        "scope_id": access_request.scope_id,
        "reason": access_request.reason,
        "requested_starts_at": (
            access_request.requested_starts_at.isoformat()
        ),
        "requested_expires_at": (
            access_request.requested_expires_at.isoformat()
        ),
        "status": access_request.status,
        "created_at": (
            access_request.created_at.isoformat()
            if access_request.created_at else None
        ),
        "updated_at": (
            access_request.updated_at.isoformat()
            if access_request.updated_at else None
        ),
        "decided_at": (
            access_request.decided_at.isoformat()
            if access_request.decided_at else None
        ),
        "approvals": [
            {
                "approval_id": item.approval_id,
                "department_id": item.department_id,
                "decision": item.decision,
                "decided_by_email": item.decided_by_email,
                "comments": item.comments,
                "decided_at": (
                    item.decided_at.isoformat()
                    if item.decided_at else None
                ),
            }
            for item in approvals
        ],
    }


def run_service_operation(db: Session, operation):
    """Commit a successful service operation or roll it back."""

    try:
        result = operation()
        db.commit()
        db.refresh(result)
        return result

    except HTTPException:
        db.rollback()
        raise

    except PermissionError as exc:
        db.rollback()
        handle_service_error(exc)

    except ValueError as exc:
        db.rollback()
        handle_service_error(exc)

    except Exception:
        db.rollback()
        raise


# ==========================================================
# 1. CREATE ACCESS REQUEST
# ==========================================================

@router.post("/", status_code=201)
def create_request(
    payload: AccessRequestCreate,
    request: Request,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    email = get_actor_email(current_user)

    try:
        require_permission(
            db,
            email,
            "access_requests.create",
        )

        result = run_service_operation(
            db,
            lambda: create_access_request(
                db=db,
                requester_email=email,
                permission_key=payload.permission_key,
                scope_type=payload.scope_type,
                scope_id=payload.scope_id,
                reason=payload.reason,
                requested_starts_at=payload.requested_starts_at,
                requested_expires_at=payload.requested_expires_at,
                ip_address=get_client_ip(request),
            ),
        )

        return serialize_access_request(db, result)

    except HTTPException:
        raise


# ==========================================================
# 2. LIST MY ACCESS REQUESTS
# ==========================================================

@router.get("/mine")
def list_my_requests(
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    email = get_actor_email(current_user)

    # P1: listing your own requests requires the same permission as
    # creating them (rows remain requester-scoped either way).
    require_permission(
        db,
        email,
        "access_requests.create",
    )

    requests = (
        db.query(AccessRequest)
        .filter(
            AccessRequest.requester_email == email
        )
        .order_by(AccessRequest.created_at.desc())
        .all()
    )

    return [
        serialize_access_request(db, item)
        for item in requests
    ]


# ==========================================================
# 3. LIST REQUESTS AWAITING MY AUTHORIZED REVIEW
# ==========================================================

@router.get("/review-queue")
def list_review_queue(
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    email = get_actor_email(current_user)

    require_permission(
        db,
        email,
        "access_requests.review",
    )

    approval_rows = (
        db.query(AccessRequestApproval, AccessRequest)
        .join(
            AccessRequest,
            AccessRequest.request_id
            == AccessRequestApproval.request_id,
        )
        .filter(
            AccessRequest.status == "pending",
            AccessRequestApproval.decision == "pending",
        )
        .order_by(AccessRequest.created_at.asc())
        .all()
    )

    visible_requests = []
    seen_ids = set()

    for approval, access_request in approval_rows:
        if access_request.requester_email == email:
            continue

        if access_request.request_id in seen_ids:
            continue

        authorized = user_is_department_approver(
            db,
            email,
            approval.department_id,
            access_request.scope_type,
        )

        if authorized:
            visible_requests.append(
                serialize_access_request(db, access_request)
            )
            seen_ids.add(access_request.request_id)

    return visible_requests


# ==========================================================
# 4. APPROVE ACCESS REQUEST
# ==========================================================

@router.post("/{request_id}/approve")
def approve_request(
    request_id: str,
    payload: AccessRequestDecision,
    request: Request,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    email = get_actor_email(current_user)

    try:
        require_permission(
            db,
            email,
            "access_requests.review",
        )

        result = run_service_operation(
            db,
            lambda: decide_access_request(
                db=db,
                request_id=request_id,
                approver_email=email,
                decision="approved",
                comments=payload.comments,
                ip_address=get_client_ip(request),
            ),
        )

        return serialize_access_request(db, result)

    except HTTPException:
        raise


# ==========================================================
# 5. REJECT ACCESS REQUEST
# ==========================================================

@router.post("/{request_id}/reject")
def reject_request(
    request_id: str,
    payload: AccessRequestDecision,
    request: Request,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    email = get_actor_email(current_user)

    try:
        require_permission(
            db,
            email,
            "access_requests.review",
        )

        result = run_service_operation(
            db,
            lambda: decide_access_request(
                db=db,
                request_id=request_id,
                approver_email=email,
                decision="rejected",
                comments=payload.comments,
                ip_address=get_client_ip(request),
            ),
        )

        return serialize_access_request(db, result)

    except HTTPException:
        raise


# ==========================================================
# 6. CANCEL MY PENDING REQUEST
# ==========================================================

@router.post("/{request_id}/cancel")
def cancel_request(
    request_id: str,
    request: Request,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    email = get_actor_email(current_user)

    try:
        result = run_service_operation(
            db,
            lambda: cancel_access_request(
                db=db,
                request_id=request_id,
                requester_email=email,
                ip_address=get_client_ip(request),
            ),
        )

        return serialize_access_request(db, result)

    except HTTPException:
        raise


# ==========================================================
# 7. REVOKE TEMPORARY ACCESS GRANT
# ==========================================================

@router.get("/grants")
def list_active_grants(
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    email = get_actor_email(current_user)
    require_permission(db, email, "access_requests.review")
    now = datetime.now(timezone.utc)
    grants = (
        db.query(TemporaryAccessGrant, Permission.permission_key)
        .join(
            Permission,
            Permission.permission_id == TemporaryAccessGrant.permission_id,
        )
        .filter(
            TemporaryAccessGrant.revoked_at.is_(None),
            TemporaryAccessGrant.expires_at > now,
            TemporaryAccessGrant.user_email != email,
            TemporaryAccessGrant.scope_type.in_(("case", "evidence")),
        )
        .order_by(TemporaryAccessGrant.created_at.desc())
        .all()
    )
    visible = []
    for grant, permission_key in grants:
        if grant.scope_type == "case":
            case = db.query(Case).filter(Case.case_id == grant.scope_id).first()
        else:
            evidence = (
                db.query(Evidence)
                .filter(Evidence.evidence_id == grant.scope_id)
                .first()
            )
            case = (
                db.query(Case)
                .filter(Case.case_id == evidence.case_id)
                .first()
                if evidence else None
            )
        if not case or not case.department_id:
            continue
        if not user_is_department_approver(
            db,
            email,
            case.department_id,
            grant.scope_type,
        ):
            continue
        visible.append({
            "grant_id": grant.grant_id,
            "user_email": grant.user_email,
            "permission_key": permission_key,
            "scope_type": grant.scope_type,
            "scope_id": grant.scope_id,
            "reason": grant.reason,
            "starts_at": grant.starts_at.isoformat(),
            "expires_at": grant.expires_at.isoformat(),
            "created_at": grant.created_at.isoformat(),
            "status": "active" if grant.starts_at <= now else "scheduled",
        })
    return {"items": visible, "total": len(visible)}


@router.post("/grants/{grant_id}/revoke")
def revoke_grant(
    grant_id: str,
    payload: TemporaryGrantRevocation,
    request: Request,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    email = get_actor_email(current_user)

    try:
        require_permission(
            db,
            email,
            "access_requests.review",
        )

        result = run_service_operation(
            db,
            lambda: revoke_temporary_access(
                db=db,
                grant_id=grant_id,
                approver_email=email,
                reason=payload.reason,
                ip_address=get_client_ip(request),
            ),
        )

        return {
            "message": "Temporary access revoked successfully.",
            "grant_id": result.grant_id,
            "user_email": result.user_email,
            "scope_type": result.scope_type,
            "scope_id": result.scope_id,
            "revoked_at": (
                result.revoked_at.isoformat()
                if result.revoked_at else None
            ),
        }

    except HTTPException:
        raise
