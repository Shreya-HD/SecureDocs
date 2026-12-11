
from fastapi.middleware.cors import CORSMiddleware
from fastapi import FastAPI, HTTPException, Depends
from pydantic import BaseModel, EmailStr

from sqlalchemy.orm import Session
from sqlalchemy import text

from database import get_db, engine, PGDATABASE
from db_models import User

from auth import (
    verify_password,
    create_access_token
)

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
def database_test():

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
def login_user(
    user: LoginRequest,
    db: Session = Depends(get_db)
):

    email = str(user.email).strip().lower()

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

    access_token = create_access_token({
        "sub": email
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
    current_user: dict = Depends(get_current_user)
):

    return {
        "message": "Authentication successful",
        "user": current_user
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
