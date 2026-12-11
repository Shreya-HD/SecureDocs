
"""SecureDocs - Department Management API Routes.

Provides:
- Department creation, listing, viewing and updating.
- Department membership management.
- Primary department assignment.
- Department-specific case/evidence approval authority configuration.
- Audit logging for all management operations.

All write operations use one database transaction.
"""

import json
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, EmailStr
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from database import get_db
from db_models import AuditLog, User
from dependencies import get_current_user
from rbac_models import (
    Department,
    DepartmentApprovalAuthority,
    UserDepartment,
)
from rbac_service import user_has_role_permission


router = APIRouter(
    prefix="/departments",
    tags=["Departments"],
)


# ==========================================================
# REQUEST SCHEMAS
# ==========================================================

class DepartmentCreate(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    code: str = Field(min_length=2, max_length=40)
    description: str | None = Field(default=None, max_length=2000)


class DepartmentUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=150)
    code: str | None = Field(default=None, min_length=2, max_length=40)
    description: str | None = Field(default=None, max_length=2000)
    is_active: bool | None = None


class MembershipCreate(BaseModel):
    user_email: EmailStr
    is_primary: bool = False


class ApprovalAuthorityCreate(BaseModel):
    user_email: EmailStr
    resource_type: Literal["case", "evidence"]
    valid_from: datetime | None = None
    valid_until: datetime | None = None


# ==========================================================
# COMMON HELPERS
# ==========================================================

def utc_now():
    return datetime.now(timezone.utc)


def actor_email(current_user: dict) -> str:
    email = current_user.get("email")
    if not email:
        raise HTTPException(
            status_code=401,
            detail="Authenticated user email is unavailable.",
        )
    return email


def client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def require_department_permission(
    db: Session,
    email: str,
    permission: str,
):
    if not user_has_role_permission(db, email, permission):
        raise HTTPException(
            status_code=403,
            detail="You do not have permission to perform this operation.",
        )


def write_audit(
    db: Session,
    email: str,
    action: str,
    details: dict,
    ip_address: str | None,
):
    db.add(
        AuditLog(
            evidence_id=None,
            case_id=None,
            actor_email=email,
            action=action,
            details=json.dumps(details, default=str),
            ip_address=ip_address,
            created_at=utc_now(),
        )
    )
    db.flush()


def commit_or_rollback(db: Session):
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="The operation conflicts with existing database records.",
        )
    except Exception:
        db.rollback()
        raise


def get_department_or_404(db: Session, department_id: str):
    department = db.query(Department).filter(
        Department.department_id == department_id
    ).first()

    if not department:
        raise HTTPException(
            status_code=404,
            detail="Department not found.",
        )

    return department


def department_response(department: Department):
    return {
        "department_id": department.department_id,
        "name": department.name,
        "code": department.code,
        "description": department.description,
        "is_active": department.is_active,
        "created_at": department.created_at,
    }


# ==========================================================
# DEPARTMENT CREATION
# ==========================================================

@router.post("/", status_code=201)
def create_department(
    payload: DepartmentCreate,
    request: Request,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    email = actor_email(current_user)
    require_department_permission(db, email, "departments.manage")

    department = Department(
        name=payload.name.strip(),
        code=payload.code.strip().upper(),
        description=payload.description.strip() if payload.description else None,
        is_active=True,
        created_at=utc_now(),
    )

    try:
        db.add(department)
        db.flush()

        write_audit(
            db,
            email,
            "DEPARTMENT_CREATED",
            {
                "department_id": department.department_id,
                "name": department.name,
                "code": department.code,
            },
            client_ip(request),
        )

        db.commit()
        db.refresh(department)

    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="A department with this name or code already exists.",
        )
    except Exception:
        db.rollback()
        raise

    return {
        "message": "Department created successfully.",
        "department": department_response(department),
    }


# ==========================================================
# LIST DEPARTMENTS
# ==========================================================

@router.get("/")
def list_departments(
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    email = actor_email(current_user)
    require_department_permission(db, email, "departments.view")

    departments = (
        db.query(Department)
        .order_by(Department.name.asc())
        .all()
    )

    return {
        "total": len(departments),
        "departments": [
            department_response(item)
            for item in departments
        ],
    }


# ==========================================================
# DEPARTMENT DETAILS
# ==========================================================

@router.get("/{department_id}")
def get_department(
    department_id: str,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    email = actor_email(current_user)
    require_department_permission(db, email, "departments.view")

    department = get_department_or_404(db, department_id)

    memberships = (
        db.query(UserDepartment)
        .filter(UserDepartment.department_id == department_id)
        .all()
    )

    members = []
    for membership in memberships:
        user = db.query(User).filter(
            User.email == membership.user_email
        ).first()

        if user:
            members.append({
                "email": user.email,
                "full_name": user.full_name,
                "is_active": user.is_active,
                "is_primary": membership.is_primary,
                "assigned_at": membership.assigned_at,
            })

    authorities = (
        db.query(DepartmentApprovalAuthority)
        .filter(
            DepartmentApprovalAuthority.department_id == department_id
        )
        .all()
    )

    return {
        "department": department_response(department),
        "members": members,
        "approval_authorities": [
            {
                "authority_id": item.authority_id,
                "user_email": item.user_email,
                "resource_type": item.resource_type,
                "is_active": item.is_active,
                "valid_from": item.valid_from,
                "valid_until": item.valid_until,
                "revoked_at": item.revoked_at,
            }
            for item in authorities
        ],
    }


# ==========================================================
# UPDATE DEPARTMENT
# ==========================================================

@router.put("/{department_id}")
def update_department(
    department_id: str,
    payload: DepartmentUpdate,
    request: Request,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    email = actor_email(current_user)
    require_department_permission(db, email, "departments.manage")

    department = get_department_or_404(db, department_id)

    changes = payload.model_dump(exclude_unset=True)

    if not changes:
        raise HTTPException(
            status_code=400,
            detail="No department changes were supplied.",
        )

    for field, value in changes.items():
        if isinstance(value, str):
            value = value.strip()
        setattr(department, field, value)

    try:
        db.flush()

        write_audit(
            db,
            email,
            "DEPARTMENT_UPDATED",
            {
                "department_id": department_id,
                "changed_fields": list(changes.keys()),
            },
            client_ip(request),
        )

        commit_or_rollback(db)
        db.refresh(department)

    except Exception:
        db.rollback()
        raise

    return {
        "message": "Department updated successfully.",
        "department": department_response(department),
    }


# ==========================================================
# ADD DEPARTMENT MEMBER
# ==========================================================

@router.post("/{department_id}/members", status_code=201)
def add_department_member(
    department_id: str,
    payload: MembershipCreate,
    request: Request,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    email = actor_email(current_user)
    require_department_permission(db, email, "departments.manage")

    department = get_department_or_404(db, department_id)

    if not department.is_active:
        raise HTTPException(
            status_code=409,
            detail="Cannot add members to an inactive department.",
        )

    target_email = str(payload.user_email).strip().lower()

    user = db.query(User).filter(
        User.email == target_email
    ).first()

    if not user or not user.is_active:
        raise HTTPException(
            status_code=404,
            detail="Active user not found.",
        )

    existing = db.query(UserDepartment).filter(
        UserDepartment.user_email == target_email,
        UserDepartment.department_id == department_id,
    ).first()

    if existing:
        raise HTTPException(
            status_code=409,
            detail="User is already a member of this department.",
        )

    try:
        if payload.is_primary:
            db.query(UserDepartment).filter(
                UserDepartment.user_email == target_email
            ).update(
                {"is_primary": False},
                synchronize_session=False,
            )

        membership = UserDepartment(
            user_email=target_email,
            department_id=department_id,
            is_primary=payload.is_primary,
            assigned_at=utc_now(),
        )

        db.add(membership)
        db.flush()

        write_audit(
            db,
            email,
            "DEPARTMENT_MEMBER_ADDED",
            {
                "department_id": department_id,
                "user_email": target_email,
                "is_primary": payload.is_primary,
            },
            client_ip(request),
        )

        commit_or_rollback(db)

    except Exception:
        db.rollback()
        raise

    return {
        "message": "User added to department successfully.",
        "department_id": department_id,
        "user_email": target_email,
        "is_primary": payload.is_primary,
    }


# ==========================================================
# REMOVE DEPARTMENT MEMBER
# ==========================================================

@router.delete("/{department_id}/members/{user_email}")
def remove_department_member(
    department_id: str,
    user_email: EmailStr,
    request: Request,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    email = actor_email(current_user)
    require_department_permission(db, email, "departments.manage")

    get_department_or_404(db, department_id)

    target_email = str(user_email).strip().lower()

    membership = db.query(UserDepartment).filter(
        UserDepartment.department_id == department_id,
        UserDepartment.user_email == target_email,
    ).first()

    if not membership:
        raise HTTPException(
            status_code=404,
            detail="Department membership not found.",
        )

    try:
        db.delete(membership)
        db.flush()

        write_audit(
            db,
            email,
            "DEPARTMENT_MEMBER_REMOVED",
            {
                "department_id": department_id,
                "user_email": target_email,
            },
            client_ip(request),
        )

        commit_or_rollback(db)

    except Exception:
        db.rollback()
        raise

    return {
        "message": "Department membership removed successfully.",
        "department_id": department_id,
        "user_email": target_email,
    }


# ==========================================================
# CONFIGURE APPROVAL AUTHORITY
# ==========================================================

@router.post("/{department_id}/approvers", status_code=201)
def configure_approval_authority(
    department_id: str,
    payload: ApprovalAuthorityCreate,
    request: Request,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    email = actor_email(current_user)
    require_department_permission(db, email, "departments.manage")

    department = get_department_or_404(db, department_id)

    if not department.is_active:
        raise HTTPException(
            status_code=409,
            detail="Cannot configure approvers for an inactive department.",
        )

    target_email = str(payload.user_email).strip().lower()

    user = db.query(User).filter(
        User.email == target_email
    ).first()

    if not user or not user.is_active:
        raise HTTPException(
            status_code=404,
            detail="Active approver account not found.",
        )

    membership = db.query(UserDepartment).filter(
        UserDepartment.user_email == target_email,
        UserDepartment.department_id == department_id,
    ).first()

    if not membership:
        raise HTTPException(
            status_code=400,
            detail="Approver must first be a member of this department.",
        )

    now = utc_now()
    valid_from = payload.valid_from or now
    valid_until = payload.valid_until

    if valid_from.tzinfo is None:
        valid_from = valid_from.replace(tzinfo=timezone.utc)

    if valid_until is not None and valid_until.tzinfo is None:
        valid_until = valid_until.replace(tzinfo=timezone.utc)

    if valid_until is not None and valid_until <= valid_from:
        raise HTTPException(
            status_code=400,
            detail="valid_until must be later than valid_from.",
        )

    existing = db.query(DepartmentApprovalAuthority).filter(
        DepartmentApprovalAuthority.department_id == department_id,
        DepartmentApprovalAuthority.user_email == target_email,
        DepartmentApprovalAuthority.resource_type == payload.resource_type,
    ).first()

    if existing and existing.is_active and existing.revoked_at is None:
        raise HTTPException(
            status_code=409,
            detail="An active authority already exists for this user and resource type.",
        )

    try:
        if existing:
            existing.is_active = True
            existing.configured_by_email = email
            existing.valid_from = valid_from
            existing.valid_until = valid_until
            existing.revoked_at = None
            authority = existing
        else:
            authority = DepartmentApprovalAuthority(
                department_id=department_id,
                user_email=target_email,
                resource_type=payload.resource_type,
                is_active=True,
                configured_by_email=email,
                valid_from=valid_from,
                valid_until=valid_until,
                revoked_at=None,
                created_at=now,
            )
            db.add(authority)

        db.flush()

        write_audit(
            db,
            email,
            "DEPARTMENT_APPROVER_CONFIGURED",
            {
                "department_id": department_id,
                "user_email": target_email,
                "resource_type": payload.resource_type,
                "valid_from": valid_from,
                "valid_until": valid_until,
            },
            client_ip(request),
        )

        commit_or_rollback(db)
        db.refresh(authority)

    except Exception:
        db.rollback()
        raise

    return {
        "message": "Department approval authority configured successfully.",
        "authority": {
            "authority_id": authority.authority_id,
            "department_id": authority.department_id,
            "user_email": authority.user_email,
            "resource_type": authority.resource_type,
            "is_active": authority.is_active,
            "valid_from": authority.valid_from,
            "valid_until": authority.valid_until,
        },
    }


# ==========================================================
# REVOKE APPROVAL AUTHORITY
# ==========================================================

@router.delete("/{department_id}/approvers/{authority_id}")
def revoke_approval_authority(
    department_id: str,
    authority_id: str,
    request: Request,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    email = actor_email(current_user)
    require_department_permission(db, email, "departments.manage")

    get_department_or_404(db, department_id)

    authority = db.query(DepartmentApprovalAuthority).filter(
        DepartmentApprovalAuthority.authority_id == authority_id,
        DepartmentApprovalAuthority.department_id == department_id,
    ).first()

    if not authority:
        raise HTTPException(
            status_code=404,
            detail="Approval authority not found.",
        )

    if not authority.is_active or authority.revoked_at is not None:
        raise HTTPException(
            status_code=409,
            detail="Approval authority is already inactive.",
        )

    try:
        authority.is_active = False
        authority.revoked_at = utc_now()

        db.flush()

        write_audit(
            db,
            email,
            "DEPARTMENT_APPROVER_REVOKED",
            {
                "department_id": department_id,
                "authority_id": authority_id,
                "user_email": authority.user_email,
                "resource_type": authority.resource_type,
            },
            client_ip(request),
        )

        commit_or_rollback(db)

    except Exception:
        db.rollback()
        raise

    return {
        "message": "Department approval authority revoked successfully.",
        "authority_id": authority_id,
    }
