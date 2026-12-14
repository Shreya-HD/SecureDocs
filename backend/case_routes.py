
"""
SecureDocs - Case Management Routes

Provides:
1. Investigation case creation with department assignment
2. Case listing with resource-level access control
3. Individual case retrieval with resource-level access control
4. Transactional case creation audit logging

Access is controlled through RBAC permissions and case scope.
"""

import json

from datetime import datetime, timezone
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from database import get_db
from db_models import User, Case, CaseAssignment, AuditLog
from rbac_models import Department, UserDepartment

from models import CaseCreate
from dependencies import get_current_user

from rbac_service import (
    user_has_role_permission,
    user_can_access_case
)
from case_lifecycle_service import CASE_STATUS_TRANSITIONS


router = APIRouter(
    prefix="/cases",
    tags=["Case Management"]
)


class CaseStatusUpdate(BaseModel):
    status: Literal[
        "Open",
        "Active",
        "Under Investigation",
        "Closed",
        "Archived",
    ]


# ==========================================================
# HELPER: CHECK ROLE PERMISSION
# ==========================================================

def check_role_permission(
    db: Session,
    user_email: str,
    permission_key: str
):
    allowed = user_has_role_permission(
        db=db,
        user_email=user_email,
        permission_key=permission_key
    )

    if not allowed:
        raise HTTPException(
            status_code=403,
            detail="Missing required permission: " + permission_key
        )


# ==========================================================
# HELPER: GET CREATOR'S PRIMARY ACTIVE DEPARTMENT
# ==========================================================

def get_primary_department(
    db: Session,
    user_email: str
):
    departments = (
        db.query(Department)
        .join(
            UserDepartment,
            UserDepartment.department_id == Department.department_id
        )
        .filter(
            UserDepartment.user_email == user_email,
            UserDepartment.is_primary.is_(True),
            Department.is_active.is_(True)
        )
        .all()
    )

    if not departments:
        raise HTTPException(
            status_code=403,
            detail=(
                "You cannot create an investigation case because "
                "you do not have an active primary department. "
                "Contact the Super Administrator."
            )
        )

    if len(departments) > 1:
        raise HTTPException(
            status_code=409,
            detail=(
                "Multiple primary departments are assigned to your "
                "account. Contact the Super Administrator to correct "
                "your department assignment."
            )
        )

    return departments[0]


# ==========================================================
# HELPER: FORMAT CASE RESPONSE
# ==========================================================

def serialize_case(db: Session, case: Case):
    assigned_users = (
        db.query(CaseAssignment.user_email)
        .filter(CaseAssignment.case_id == case.case_id)
        .order_by(CaseAssignment.user_email)
        .all()
    )

    department = None

    if case.department_id:
        department = (
            db.query(Department)
            .filter(
                Department.department_id == case.department_id
            )
            .first()
        )

    return {
        "case_id": case.case_id,
        "case_title": case.case_title,
        "description": case.description,
        "case_type": case.case_type,
        "incident_date": (
            case.incident_date.isoformat()
            if case.incident_date
            else None
        ),
        "department_id": case.department_id,
        "department_name": (
            department.name if department else None
        ),
        "department_code": (
            department.code if department else None
        ),
        "created_by": case.created_by,
        "assigned_users": [
            row[0] for row in assigned_users
        ],
        "status": case.status,
        "created_at": (
            case.created_at.isoformat()
            if case.created_at
            else None
        )
    }


# ==========================================================
# 1. CREATE INVESTIGATION CASE
# ==========================================================

@router.post("/")
def create_case(
    case: CaseCreate,
    request: Request,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    user_email = current_user["email"]

    # The creator must have cases.create.
    check_role_permission(
        db,
        user_email,
        "cases.create"
    )

    # Automatically determine the creator's primary department.
    department = get_primary_department(
        db=db,
        user_email=user_email
    )

    assigned_users = sorted(
        set(
            str(email).strip().lower()
            for email in case.assigned_users
        )
    )

    # Assigning other users gives them case access.
    # Therefore, a separate permission is required.
    if assigned_users:
        check_role_permission(
            db,
            user_email,
            "cases.assign"
        )

        active_users = (
            db.query(User.email)
            .filter(
                User.email.in_(assigned_users),
                User.is_active.is_(True)
            )
            .all()
        )

        active_emails = {
            row[0].lower()
            for row in active_users
        }

        invalid_users = [
            email
            for email in assigned_users
            if email not in active_emails
        ]

        if invalid_users:
            raise HTTPException(
                status_code=400,
                detail=(
                    "One or more assigned users do not exist "
                    "or are inactive"
                )
            )

    case_id = "CASE-" + uuid4().hex[:10].upper()
    created_at = datetime.now(timezone.utc)

    new_case = Case(
        case_id=case_id,
        case_title=case.case_title,
        description=case.description,
        case_type=case.case_type,
        incident_date=case.incident_date,
        department_id=department.department_id,
        created_by=user_email,
        status="Open",
        created_at=created_at
    )

    try:
        # Add the case.
        db.add(new_case)
        db.flush()

        # Add assigned investigators.
        for email in assigned_users:
            db.add(
                CaseAssignment(
                    case_id=case_id,
                    user_email=email
                )
            )

        # Add an audit event in the same transaction.
        client_ip = (
            request.client.host
            if request.client
            else None
        )

        audit = AuditLog(
            case_id=case_id,
            actor_email=user_email,
            action="case.created",
            details=json.dumps({
                "case_title": case.case_title,
                "case_type": case.case_type,
                "department_id": department.department_id,
                "department_name": department.name,
                "department_code": department.code,
                "assigned_users": assigned_users
            }, default=str),
            ip_address=client_ip,
            created_at=created_at
        )

        db.add(audit)

        # Commit case, assignments and audit together.
        db.commit()
        db.refresh(new_case)

    except Exception:
        db.rollback()

        raise HTTPException(
            status_code=500,
            detail="Could not create investigation case"
        )

    return {
        "message": "Investigation case created successfully",
        "case_id": case_id,
        "case_title": new_case.case_title,
        "department_id": department.department_id,
        "department_name": department.name,
        "department_code": department.code,
        "status": new_case.status
    }


# ==========================================================
# 2. LIST ACCESSIBLE INVESTIGATION CASES
# ==========================================================

@router.get("/")
def get_cases(
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    user_email = current_user["email"]

    check_role_permission(
        db,
        user_email,
        "cases.view"
    )

    all_cases = (
        db.query(Case)
        .order_by(Case.created_at.desc())
        .all()
    )

    # Only return cases for which the user has both:
    # 1. The required permission
    # 2. An appropriate resource-level scope
    accessible_cases = [
        item
        for item in all_cases
        if user_can_access_case(
            db=db,
            user_email=user_email,
            permission_key="cases.view",
            case=item
        )
    ]

    case_list = [
        serialize_case(db, item)
        for item in accessible_cases
    ]

    return {
        "total_cases": len(case_list),
        "cases": case_list
    }


# ==========================================================
# 3. GET ONE INVESTIGATION CASE
# ==========================================================

@router.get("/{case_id}")
def get_case(
    case_id: str,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    user_email = current_user["email"]

    case = (
        db.query(Case)
        .filter(Case.case_id == case_id)
        .first()
    )

    if not case:
        raise HTTPException(
            status_code=404,
            detail="Investigation case not found"
        )

    allowed = user_can_access_case(
        db=db,
        user_email=user_email,
        permission_key="cases.view",
        case=case
    )

    if not allowed:
        raise HTTPException(
            status_code=403,
            detail="You do not have access to this investigation case"
        )

    return serialize_case(db, case)


@router.patch("/{case_id}/status")
def update_case_status(
    case_id: str,
    payload: CaseStatusUpdate,
    request: Request,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user_email = current_user["email"]
    check_role_permission(db, user_email, "cases.update")

    case = (
        db.query(Case)
        .filter(Case.case_id == case_id)
        .with_for_update()
        .first()
    )
    if not case:
        raise HTTPException(
            status_code=404,
            detail="Investigation case not found",
        )

    if not user_can_access_case(
        db,
        user_email,
        "cases.update",
        case,
    ):
        raise HTTPException(
            status_code=403,
            detail="You do not have access to update this investigation case",
        )

    if payload.status not in CASE_STATUS_TRANSITIONS.get(case.status, set()):
        raise HTTPException(
            status_code=409,
            detail=f"Transition from {case.status} to {payload.status} is not allowed.",
        )

    if payload.status in {"Closed", "Archived"}:
        check_role_permission(db, user_email, "cases.close")
        if not user_can_access_case(
            db,
            user_email,
            "cases.close",
            case,
        ):
            raise HTTPException(
                status_code=403,
                detail="You do not have authority to close or archive this case.",
            )

    previous_status = case.status
    case.status = payload.status
    db.add(
        AuditLog(
            case_id=case.case_id,
            actor_email=user_email,
            action="CASE_STATUS_CHANGED",
            details=json.dumps({
                "previous_status": previous_status,
                "new_status": payload.status,
            }),
            ip_address=request.client.host if request.client else None,
            created_at=datetime.now(timezone.utc),
        )
    )

    try:
        db.commit()
        db.refresh(case)
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Could not update investigation case status.",
        )

    return {
        "message": "Investigation case status updated successfully.",
        "case": serialize_case(db, case),
    }
