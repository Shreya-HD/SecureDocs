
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

PRIVILEGED_ROLE_SLUGS = {
    "super_administrator",
    "system_administrator",
    "department_head",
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


def get_role_slugs(db: Session, email: str) -> set[str]:
    return {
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


def get_department_ids(db: Session, email: str) -> set[str]:
    return {
        row[0]
        for row in (
            db.query(UserDepartment.department_id)
            .join(
                Department,
                Department.department_id == UserDepartment.department_id,
            )
            .filter(
                UserDepartment.user_email == email,
                Department.is_active.is_(True),
            )
            .all()
        )
    }


def get_management_scope(
    db: Session,
    actor_email: str,
    target_email: str,
    target_roles: set[str],
    target_department_ids: set[str],
) -> str:
    actor_roles = get_role_slugs(db, actor_email)

    if "super_administrator" in actor_roles:
        if target_roles & {"super_administrator", "system_administrator"}:
            raise HTTPException(
                status_code=403,
                detail="Only Department Head accounts can be managed here.",
            )
        return "super_administrator"

    if "system_administrator" in actor_roles:
        if "department_head" in target_roles:
            raise HTTPException(
                status_code=403,
                detail="Department Head accounts are appointed by the Super Administrator.",
            )
        return "system_administrator"

    if "department_head" in actor_roles:
        if target_roles & PRIVILEGED_ROLE_SLUGS:
            raise HTTPException(
                status_code=403,
                detail="Department Heads cannot manage administrator or Department Head accounts.",
            )
        actor_department_ids = get_department_ids(db, actor_email)
        if (
            not actor_department_ids
            or not target_department_ids
            or not target_department_ids.issubset(actor_department_ids)
        ):
            raise HTTPException(
                status_code=403,
                detail="User management is limited to your assigned department.",
            )
        return "department_head"

    raise HTTPException(
        status_code=403,
        detail="Permission required: department-scoped user management",
    )


def department_audit_fields(db: Session, department_ids: set[str]) -> dict:
    departments = (
        db.query(Department.department_id, Department.code)
        .filter(Department.department_id.in_(department_ids))
        .all()
        if department_ids
        else []
    )
    return {
        "department_ids": sorted(row.department_id for row in departments),
        "department_codes": sorted(row.code for row in departments),
    }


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
    actor_email = current_user["email"].lower()
    actor_roles = get_role_slugs(db, actor_email)
    department_head_scope = None
    if (
        "department_head" in actor_roles
        and not actor_roles.intersection(
            {"super_administrator", "system_administrator"}
        )
    ):
        department_head_scope = get_department_ids(db, actor_email)
        if not department_head_scope:
            raise HTTPException(
                status_code=403,
                detail="Department Head account has no active department assignment.",
            )

    users_query = db.query(User)
    if department_head_scope is not None:
        users_query = users_query.filter(
            User.email.in_(
                db.query(UserDepartment.user_email).filter(
                    UserDepartment.department_id.in_(department_head_scope)
                )
            )
        )
    users = users_query.order_by(User.created_at.desc()).all()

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
        target_role_slugs = {row.slug for row in role_rows}
        all_target_department_ids = get_department_ids(db, user.email)

        if department_head_scope is not None:
            department_rows = [
                row
                for row in department_rows
                if row.department_id in department_head_scope
            ]
            can_manage_user = (
                not target_role_slugs.intersection(PRIVILEGED_ROLE_SLUGS)
                and all_target_department_ids.issubset(department_head_scope)
            )
        elif "super_administrator" in actor_roles:
            can_manage_user = "department_head" in target_role_slugs
        elif "system_administrator" in actor_roles:
            can_manage_user = "department_head" not in target_role_slugs
        else:
            can_manage_user = False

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
            "managed_by_current_user": can_manage_user,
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
    actor_roles = get_role_slugs(db, current_user["email"].lower())
    if "department_head" in actor_roles and not actor_roles.intersection(
        {"super_administrator", "system_administrator"}
    ):
        require_permission(db, current_user, "users.assign_roles")
    else:
        require_permission(db, current_user, "roles.view")

    roles_query = db.query(Role)
    if "super_administrator" in actor_roles:
        roles_query = roles_query.filter(Role.slug == "department_head")
    elif "system_administrator" in actor_roles:
        roles_query = roles_query.filter(Role.slug != "department_head")
    elif "department_head" in actor_roles:
        roles_query = roles_query.filter(~Role.slug.in_(PRIVILEGED_ROLE_SLUGS))
    roles = (
        roles_query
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

    target_roles = get_role_slugs(db, target_email)
    target_department_ids = get_department_ids(db, target_email)
    management_scope = get_management_scope(
        db,
        actor_email,
        target_email,
        target_roles,
        target_department_ids,
    )
    if (
        management_scope == "super_administrator"
        and "department_head" not in target_roles
    ):
        raise HTTPException(
            status_code=403,
            detail="The Super Administrator may manage Department Head accounts only.",
        )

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
    if not payload.is_active:
        user.token_version += 1

    client_ip = request.client.host if request.client else None

    audit_details = {
        "target_email": target_email,
        "old_is_active": old_status,
        "new_is_active": payload.is_active,
        **department_audit_fields(db, target_department_ids),
    }
    if management_scope == "department_head":
        audit_details["actor_role"] = "department_head"

    write_audit(
        db,
        actor_email,
        "USER_STATUS_UPDATED",
        audit_details,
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

    existing_role_slugs = get_role_slugs(db, target_email)
    target_department_ids = get_department_ids(db, target_email)
    management_scope = get_management_scope(
        db,
        actor_email,
        target_email,
        existing_role_slugs,
        target_department_ids,
    )
    if management_scope == "super_administrator":
        if set(requested_slugs) != {"department_head"}:
            raise HTTPException(
                status_code=403,
                detail="The Super Administrator may appoint Department Heads only.",
            )
        if len(target_department_ids) != 1:
            raise HTTPException(
                status_code=403,
                detail="A Department Head must be assigned to exactly one department.",
            )
    elif management_scope == "system_administrator":
        if "department_head" in requested_slugs:
            raise HTTPException(
                status_code=403,
                detail="Only the Super Administrator may appoint Department Heads.",
            )
    elif management_scope == "department_head":
        if set(requested_slugs).intersection(PRIVILEGED_ROLE_SLUGS):
            raise HTTPException(
                status_code=403,
                detail="Department Heads cannot assign administrator or Department Head roles.",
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
            **department_audit_fields(db, target_department_ids),
            **(
                {"actor_role": "department_head"}
                if management_scope == "department_head"
                else {}
            ),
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
