
from fastapi.middleware.cors import CORSMiddleware
from fastapi import FastAPI, HTTPException, Depends, Request
from pydantic import BaseModel, EmailStr

from sqlalchemy.orm import Session
from sqlalchemy import text

from database import get_db, engine, PGDATABASE
from db_models import User
from rbac_models import Department, Role, UserDepartment, UserRole
from rbac_service import get_user_permission_keys, user_has_role_permission

from auth import (
    verify_password,
    create_access_token
)
from auth_rate_limit import consume_auth_attempt, clear_auth_attempts

from dependencies import get_current_user, require_roles


# ==========================================================
# APPLICATION ROUTERS
# ==========================================================

from case_routes import router as case_router
from evidence_routes import router as evidence_router
from evidence_version_routes import router as evidence_version_router
from access_request_routes import router as access_request_router
from department_routes import router as department_router
from registration_routes import router as registration_router
from user_management_routes import router as user_management_router
from audit_routes import router as audit_router
from custody_routes import router as custody_router
from settings_routes import router as settings_router
from auth_routes import router as auth_router
from notifications_routes import router as notifications_router


# ==========================================================
# FASTAPI APPLICATION
# ==========================================================

app = FastAPI(
    title="Secure Digital Evidence Management System",
    description="Secure management of legal and investigation documents",
    version="1.0.0"
)


# ==========================================================
# CORS CONFIGURATION
# ==========================================================

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173"
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ==========================================================
# REGISTER API ROUTERS
# ==========================================================

app.include_router(case_router)
app.include_router(evidence_router)
app.include_router(evidence_version_router)
app.include_router(access_request_router)
app.include_router(department_router)
app.include_router(registration_router)
app.include_router(user_management_router)
app.include_router(audit_router)
app.include_router(custody_router)
app.include_router(settings_router)
app.include_router(auth_router)
app.include_router(notifications_router)


# ==========================================================
# REQUEST MODELS
# ==========================================================

class LoginRequest(BaseModel):
    email: EmailStr
    password: str


# ==========================================================
# HOME AND HEALTH CHECK
# ==========================================================

@app.get("/")
def home():
    return {
        "message": "Secure Evidence Management System API is running"
    }


@app.get("/health")
def health_check():
    return {
        "status": "healthy"
    }


# ==========================================================
# POSTGRESQL CONNECTION TEST
# ==========================================================

@app.get("/database-test")
def database_test(
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    # P1 hardening: diagnostics are staff-only. Requires the seeded
    # security.manage permission (Super Administrator / System
    # Administrator); unauthenticated callers get 401, other
    # authenticated users get 403.
    if not user_has_role_permission(
        db,
        current_user["email"],
        "security.manage",
    ):
        raise HTTPException(
            status_code=403,
            detail="You do not have permission to run database diagnostics."
        )

    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))

        return {
            "status": "success",
            "message": "PostgreSQL connected successfully",
            "database": PGDATABASE
        }

    except Exception:
        raise HTTPException(
            status_code=503,
            detail="PostgreSQL connection failed"
        )


# ==========================================================
# USER LOGIN
# ==========================================================

@app.post("/login")
@app.post("/auth/login", include_in_schema=False)
def login_user(
    user: LoginRequest,
    request: Request,
    db: Session = Depends(get_db)
):

    email = str(user.email).strip().lower()
    ip_address = request.client.host if request.client else None
    consume_auth_attempt(
        db,
        operation="login",
        email=email,
        ip_address=ip_address,
    )

    existing_user = db.query(User).filter(
        User.email == email
    ).first()

    if not existing_user:
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password"
        )

    if not existing_user.is_active:
        raise HTTPException(
            status_code=403,
            detail="Account is inactive"
        )

    if not verify_password(
        user.password,
        existing_user.password
    ):
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password"
        )

    clear_auth_attempts(
        db,
        operation="login",
        email=email,
        ip_address=ip_address,
    )
    access_token = create_access_token({
        "sub": email,
        "token_version": existing_user.token_version,
    })

    return {
        "message": "Login successful",
        "access_token": access_token,
        "token_type": "bearer",
        "role": existing_user.role
    }


# ==========================================================
# CURRENT USER PROFILE
# ==========================================================

@app.get("/profile")
def get_profile(
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    # P1: include effective RBAC permissions and department memberships
    # so the frontend can render permission-aware navigation. Backend
    # routes still enforce every permission server-side.
    user_email = current_user["email"]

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
            UserDepartment.user_email == user_email,
            Department.is_active.is_(True),
        )
        .order_by(Department.name)
        .all()
    )
    role_rows = (
        db.query(Role.slug, Role.name, Role.description)
        .join(UserRole, UserRole.role_id == Role.role_id)
        .filter(
            UserRole.user_email == user_email,
            Role.is_active.is_(True),
        )
        .order_by(Role.name)
        .all()
    )

    profile_user = dict(current_user)
    profile_user["permissions"] = get_user_permission_keys(db, user_email)
    profile_user["role_details"] = [
        {
            "slug": row.slug,
            "name": row.name,
            "description": row.description,
        }
        for row in role_rows
    ]
    profile_user["departments"] = [
        {
            "department_id": row.department_id,
            "name": row.name,
            "code": row.code,
            "is_primary": row.is_primary,
        }
        for row in department_rows
    ]

    return {
        "message": "Authentication successful",
        "user": profile_user
    }


# ==========================================================
# ADMINISTRATOR DASHBOARD
# ==========================================================

@app.get("/admin/dashboard")
def admin_dashboard(
    current_user: dict = Depends(
        require_roles("administrator")
    )
):

    return {
        "message": "Welcome to Administrator Dashboard",
        "user": current_user["email"]
    }


# ==========================================================
# INVESTIGATOR DASHBOARD
# ==========================================================

@app.get("/investigator/dashboard")
def investigator_dashboard(
    current_user: dict = Depends(
        require_roles("investigator")
    )
):

    return {
        "message": "Welcome to Investigator Dashboard",
        "user": current_user["email"]
    }


# ==========================================================
# AUTHORIZED OFFICER DASHBOARD
# ==========================================================

@app.get("/officer/dashboard")
def officer_dashboard(
    current_user: dict = Depends(
        require_roles("authorized_officer")
    )
):

    return {
        "message": "Welcome to Authorized Officer Dashboard",
        "user": current_user["email"]
    }


# ==========================================================
# AUDITOR DASHBOARD
# ==========================================================

@app.get("/auditor/dashboard")
def auditor_dashboard(
    current_user: dict = Depends(
        require_roles("auditor")
    )
):

    return {
        "message": "Welcome to Auditor Dashboard",
        "user": current_user["email"]
    }
