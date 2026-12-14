
import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from database import get_db
from db_models import User, AuditLog
from rbac_models import (
    Role,
    UserRole,
    Department,
    UserDepartment,
)
from dependencies import get_current_user
from rbac_service import user_has_role_permission


router = APIRouter(
    prefix="/users",
    tags=["User Management"],
)


LEGACY_ROLE_MAP = {
    "investigation_officer": "investigator",
    "evidence_collection_officer": "authorized_officer",
    "external_auditor": "auditor",
    "read_only_viewer": "viewer",
}


def require_permission(db: Session, current_user: dict, permission_key: str):
    """P1: enforce seeded users.* RBAC permissions (not role slugs).

    Super Administrator holds all 34 permissions, System Administrator
    holds users.* by seed; everyone else is denied here. Existing
    safety rails inside the routes (never grant/remove the last
    Super Administrator, never deactivate your own account) are kept.
    """
    email = current_user.get("email")
    if not email or not user_has_role_permission(db, email, permission_key):
        raise HTTPException(
            status_code=403,
            detail=f"Permission required: {permission_key}",
        )


def write_audit(
    db: Session,
    actor_email: str,
    action: str,
    details: dict,
    ip_address: str | None = None,
):
    db.add(
        AuditLog(
            actor_email=actor_email,
            action=action,
            details=json.dumps(details),
            ip_address=ip_address,
        )
    )


class UserStatusUpdate(BaseModel):
    is_active: bool


class UserRolesUpdate(BaseModel):
    role_slugs: list[str] = Field(min_length=1)


# ==========================================================
# LIST USERS
# ==========================================================

@router.get("/")
def list_users(
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_permission(db, current_user, "users.view")

    users = (
        db.query(User)
        .order_by(User.created_at.desc())
        .all()
    )

    result = []

    for user in users:
        role_rows = (
            db.query(Role.slug, Role.name)
            .join(UserRole, UserRole.role_id == Role.role_id)
            .filter(
                UserRole.user_email == user.email,
                Role.is_active.is_(True),
            )
            .order_by(Role.name)
            .all()
        )

        department_rows = (
            db.query(
                Department.department_id,
                Department.name,
                Department.code,
                UserDepartment.is_primary,
            )
            .join(
                UserDepartment,
                UserDepartment.department_id == Department.department_id,
            )
            .filter(
                UserDepartment.user_email == user.email,
                Department.is_active.is_(True),
            )
            .order_by(Department.name)
            .all()
        )

        result.append({
            "email": user.email,
            "full_name": user.full_name,
            "legacy_role": user.role,
            "is_active": user.is_active,
            "created_at": user.created_at,
            "roles": [
                {"slug": row.slug, "name": row.name}
                for row in role_rows
            ],
            "departments": [
                {
                    "department_id": row.department_id,
                    "name": row.name,
                    "code": row.code,
                    "is_primary": row.is_primary,
                }
                for row in department_rows
            ],
        })

    return {
        "total": len(result),
        "users": result,
    }


# ==========================================================
# AVAILABLE ROLES
# ==========================================================

@router.get("/roles")
def list_available_roles(
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_permission(db, current_user, "roles.view")

    roles = (
        db.query(Role)
        .filter(Role.is_active.is_(True))
        .order_by(Role.name)
        .all()
    )

    return {
        "roles": [
            {
                "role_id": role.role_id,
                "slug": role.slug,
                "name": role.name,
                "description": role.description,
            }
            for role in roles
        ]
    }


# ==========================================================
# ACTIVATE / DEACTIVATE USER
# ==========================================================

@router.patch("/{email}/status")
def update_user_status(
    email: str,
    payload: UserStatusUpdate,
    request: Request,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_permission(db, current_user, "users.deactivate")

    target_email = email.strip().lower()
    actor_email = current_user["email"].lower()

    if target_email == actor_email and not payload.is_active:
        raise HTTPException(
            status_code=400,
            detail="You cannot deactivate your own account.",
        )

    user = (
        db.query(User)
        .filter(User.email == target_email)
        .with_for_update()
        .first()
    )

    if not user:
        raise HTTPException(status_code=404, detail="User not found.")

    if user.is_active == payload.is_active:
        return {
            "message": "User status is already set to the requested value.",
            "email": user.email,
            "is_active": user.is_active,
        }

    target_roles = [
        row[0]
        for row in (
            db.query(Role.slug)
            .join(UserRole, UserRole.role_id == Role.role_id)
            .filter(
                UserRole.user_email == target_email,
                Role.is_active.is_(True),
            )
            .all()
        )
    ]

    if (
        not payload.is_active
        and "super_administrator" in target_roles
    ):
        active_super_admins = (
            db.query(User.email)
            .join(UserRole, UserRole.user_email == User.email)
            .join(Role, Role.role_id == UserRole.role_id)
            .filter(
                User.is_active.is_(True),
                Role.slug == "super_administrator",
                Role.is_active.is_(True),
            )
            .count()
        )

        if active_super_admins <= 1:
            raise HTTPException(
                status_code=400,
                detail="The last active Super Administrator cannot be deactivated.",
            )

    old_status = user.is_active
    user.is_active = payload.is_active

    client_ip = request.client.host if request.client else None

    write_audit(
        db,
        actor_email,
        "USER_STATUS_UPDATED",
        {
            "target_email": target_email,
            "old_is_active": old_status,
            "new_is_active": payload.is_active,
        },
        client_ip,
    )

    try:
        db.commit()
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Could not update user status.",
        )

    return {
        "message": "User status updated successfully.",
        "email": user.email,
        "is_active": user.is_active,
    }


# ==========================================================
# ASSIGN ROLES TO USER
# ==========================================================

@router.put("/{email}/roles")
def update_user_roles(
    email: str,
    payload: UserRolesUpdate,
    request: Request,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_permission(db, current_user, "users.assign_roles")

    target_email = email.strip().lower()
    actor_email = current_user["email"].lower()

    user = (
        db.query(User)
        .filter(User.email == target_email)
        .with_for_update()
        .first()
    )

    if not user:
        raise HTTPException(status_code=404, detail="User not found.")

    requested_slugs = [slug.strip() for slug in payload.role_slugs]

    if any(not slug for slug in requested_slugs):
        raise HTTPException(
            status_code=400,
            detail="Role slugs cannot be empty.",
        )

    if len(requested_slugs) != len(set(requested_slugs)):
        raise HTTPException(
            status_code=400,
            detail="Duplicate roles are not allowed.",
        )

    available_roles = (
        db.query(Role)
        .filter(
            Role.slug.in_(requested_slugs),
            Role.is_active.is_(True),
        )
        .all()
    )

    roles_by_slug = {role.slug: role for role in available_roles}

    missing_roles = [
        slug for slug in requested_slugs
        if slug not in roles_by_slug
    ]

    if missing_roles:
        raise HTTPException(
            status_code=400,
            detail={
                "message": "One or more requested roles are invalid or inactive.",
                "invalid_roles": missing_roles,
            },
        )

    existing_role_slugs = {
        row[0]
        for row in (
            db.query(Role.slug)
            .join(UserRole, UserRole.role_id == Role.role_id)
            .filter(
                UserRole.user_email == target_email,
                Role.is_active.is_(True),
            )
            .all()
        )
    }

    # Do not allow the UI to grant Super Administrator privileges
    # to another account.
    if (
        "super_administrator" in requested_slugs
        and "super_administrator" not in existing_role_slugs
    ):
        raise HTTPException(
            status_code=403,
            detail="Super Administrator privileges cannot be granted through User Management.",
        )

    # Protect existing Super Administrator accounts from accidental
    # removal of their highest-level role.
    if (
        "super_administrator" in existing_role_slugs
        and "super_administrator" not in requested_slugs
    ):
        raise HTTPException(
            status_code=400,
            detail="An existing Super Administrator role cannot be removed through this screen.",
        )

    # Replace role assignments while retaining the user's account.
    db.query(UserRole).filter(
        UserRole.user_email == target_email
    ).delete(synchronize_session=False)

    for slug in requested_slugs:
        db.add(
            UserRole(
                user_email=target_email,
                role_id=roles_by_slug[slug].role_id,
                assigned_by_email=actor_email,
                assigned_at=datetime.now(timezone.utc),
            )
        )

    # Preserve compatibility with existing legacy-role endpoints.
    primary_slug = requested_slugs[0]
    user.role = LEGACY_ROLE_MAP.get(primary_slug, primary_slug)

    client_ip = request.client.host if request.client else None

    write_audit(
        db,
        actor_email,
        "USER_ROLES_UPDATED",
        {
            "target_email": target_email,
            "old_roles": sorted(existing_role_slugs),
            "new_roles": requested_slugs,
        },
        client_ip,
    )

    try:
        db.commit()
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Could not update user roles.",
        )

    return {
        "message": "User roles updated successfully.",
        "email": user.email,
        "roles": requested_slugs,
        "legacy_role": user.role,
    }
