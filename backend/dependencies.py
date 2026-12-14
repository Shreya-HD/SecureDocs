
"""
SecureDocs - Authentication and RBAC Dependencies

Provides:
1. JWT authentication
2. Active-user verification
3. Legacy role-based authorization
4. RBAC role-permission authorization
5. Exact-scope temporary grant authorization

Resource-level access must still be checked inside the
relevant case, evidence or department route.
"""

from fastapi import Depends, HTTPException, Request
from fastapi.security import (
    HTTPBearer,
    HTTPAuthorizationCredentials
)
from sqlalchemy.orm import Session

from database import get_db
from db_models import User
from auth import verify_access_token

from rbac_service import (
    user_has_role_permission,
    has_active_temporary_grant,
    get_user_role_slugs,
    get_user_permission_keys
)


security = HTTPBearer(auto_error=False)


# ==========================================================
# 1. AUTHENTICATION
# ==========================================================

def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db)
):
    """Validate JWT and return safe information about the user."""

    if credentials is None:
        raise HTTPException(
            status_code=401,
            detail="Authentication required"
        )

    token_data = verify_access_token(credentials.credentials)

    if not token_data:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired token"
        )

    if token_data.get("token_type", "access") != "access":
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired token"
        )

    email = token_data.get("sub")

    if not email:
        raise HTTPException(
            status_code=401,
            detail="Invalid token data"
        )

    user = (
        db.query(User)
        .filter(User.email == email)
        .first()
    )

    if not user or not user.is_active:
        raise HTTPException(
            status_code=401,
            detail="User not found or inactive"
        )

    token_version = token_data.get("token_version", 0)
    if (
        type(token_version) is not int
        or token_version != user.token_version
    ):
        raise HTTPException(
            status_code=401,
            detail="Session has been revoked. Please sign in again."
        )

    role_slugs = get_user_role_slugs(
        db,
        user.email
    )

    return {
        "full_name": user.full_name,
        "email": user.email,
        "role": user.role,
        "roles": role_slugs,
        "is_active": user.is_active
    }


# ==========================================================
# 2. LEGACY ROLE-BASED AUTHORIZATION
# ==========================================================

def require_roles(*allowed_roles):
    """
    Retained for backward compatibility with existing routes.

    New routes should use RBAC permission checks.
    """

    def role_checker(
        current_user: dict = Depends(get_current_user)
    ):

        if current_user["role"] not in allowed_roles:
            raise HTTPException(
                status_code=403,
                detail="You do not have permission to access this resource"
            )

        return current_user

    return role_checker


# ==========================================================
# 3. RBAC ROLE-PERMISSION AUTHORIZATION
# ==========================================================

def require_permissions(*required_permissions):
    """
    Require ALL specified role permissions.

    This checks role permissions only. It does not grant
    access to every case or evidence record.

    Example:
        Depends(require_permissions("cases.create"))
    """

    if not required_permissions:
        raise ValueError(
            "At least one permission must be specified"
        )

    def permission_checker(
        current_user: dict = Depends(get_current_user),
        db: Session = Depends(get_db)
    ):

        for permission in required_permissions:

            allowed = user_has_role_permission(
                db=db,
                user_email=current_user["email"],
                permission_key=permission
            )

            if not allowed:
                raise HTTPException(
                    status_code=403,
                    detail=(
                        "Missing required role permission: "
                        + permission
                    )
                )

        return current_user

    return permission_checker


# ==========================================================
# 4. EXACT-SCOPE TEMPORARY GRANT AUTHORIZATION
# ==========================================================

def require_scoped_permission(
    permission_key: str,
    scope_type: str,
    scope_id_parameter: str = "scope_id"
):
    """
    Require an active temporary grant for the exact scope.

    Example:
        @router.get("/cases/{case_id}/temporary-access")
        def temporary_case_access(
            case_id: str,
            current_user: dict = Depends(
                require_scoped_permission(
                    "cases.view",
                    "case",
                    "case_id"
                )
            )
        ):
            ...

    This dependency checks temporary grants only.

    Normal role-based access must additionally be checked
    inside the resource route using the appropriate
    resource-scope authorization helper.
    """

    if scope_type not in ("case", "evidence", "department"):
        raise ValueError("Unsupported scope type")

    def scoped_checker(
        request: Request,
        current_user: dict = Depends(get_current_user),
        db: Session = Depends(get_db)
    ):

        scope_id = request.path_params.get(
            scope_id_parameter
        )

        if not scope_id:
            raise HTTPException(
                status_code=400,
                detail="Required resource scope was not provided"
            )

        allowed = has_active_temporary_grant(
            db=db,
            user_email=current_user["email"],
            permission_key=permission_key,
            scope_type=scope_type,
            scope_id=str(scope_id)
        )

        if not allowed:
            raise HTTPException(
                status_code=403,
                detail="No active temporary grant exists for this resource"
            )

        return current_user

    return scoped_checker


# ==========================================================
# 5. CURRENT USER PERMISSION LIST
# ==========================================================

def get_current_user_permissions(
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Return active RBAC role permission keys.

    This is useful for frontend permission display.
    It does not grant resource-level access.
    """

    return get_user_permission_keys(
        db,
        current_user["email"]
    )
