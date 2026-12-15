
from datetime import datetime, timezone
import re
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, EmailStr, Field, field_validator
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from database import get_db
from db_models import User, AuditLog
from rbac_models import (
    Role,
    Department,
    UserRole,
    UserDepartment,
    RegistrationRequest,
)
from auth import hash_password
from auth_rate_limit import consume_auth_attempt, clear_auth_attempts
from dependencies import get_current_user
from rbac_service import user_has_role_permission
from rbac_service import get_user_role_slugs

from email_verification_service import (
    issue_email_verification_code,
    verify_email_verification_code,
    EmailVerificationError,
    OTP_RESEND_COOLDOWN_SECONDS,
)


router = APIRouter(tags=["User Registration"])


PUBLIC_FORBIDDEN_ROLES = {
    "super_administrator",
    "system_administrator",
}

PRIVILEGED_ROLES = PUBLIC_FORBIDDEN_ROLES | {
    "department_head",
}


LEGACY_ROLE_MAP = {
    "investigation_officer": "investigator",
    "evidence_collection_officer": "authorized_officer",
    "external_auditor": "auditor",
    "read_only_viewer": "viewer",
}


# ==========================================================
# REQUEST SCHEMAS
# ==========================================================

class RegistrationSubmission(BaseModel):
    full_name: str = Field(min_length=2, max_length=100)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    employee_id: str = Field(min_length=2, max_length=64)
    proof_reference: str | None = Field(default=None, max_length=500)
    requested_role_slug: str = Field(min_length=2, max_length=80)
    requested_department_id: str = Field(min_length=1, max_length=36)

    @field_validator("employee_id")
    @classmethod
    def validate_employee_id(cls, value: str) -> str:
        normalized = value.strip()
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/-]{1,63}", normalized):
            raise ValueError(
                "Employee ID must be 2–64 characters using letters, numbers, "
                "periods, underscores, slashes, or hyphens."
            )
        return normalized

    @field_validator("proof_reference")
    @classmethod
    def normalize_proof_reference(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        if any(
            ord(character) < 32 and character not in "\t\r\n"
            for character in normalized
        ):
            raise ValueError("Proof reference contains unsupported characters.")
        return normalized or None


class RegistrationRejection(BaseModel):
    comments: str = Field(min_length=3, max_length=1000)


class EmailVerificationSubmission(BaseModel):
    email: EmailStr
    code: str = Field(
        min_length=6,
        max_length=6,
        pattern=r"^\d{6}$",
    )


class EmailVerificationResend(BaseModel):
    email: EmailStr


# ==========================================================
# COMMON HELPERS
# ==========================================================

def require_permission(db: Session, current_user: dict, permission_key: str):
    """P1: enforce seeded users.* RBAC permissions (not role slugs).

    Super Administrator holds all permissions; System Administrator
    holds users.* by seed and may therefore review registrations,
    but PUBLIC_FORBIDDEN_ROLES still blocks assigning privileged
    roles through public registration approval.
    """
    email = current_user.get("email")
    if not email or not user_has_role_permission(db, email, permission_key):
        raise HTTPException(
            status_code=403,
            detail=f"Permission required: {permission_key}",
        )


def get_actor_email(current_user: dict) -> str:
    return current_user["email"]


def write_registration_audit(
    db: Session,
    action: str,
    details: str,
    actor_email: Optional[str] = None,
    ip_address: Optional[str] = None,
):
    db.add(
        AuditLog(
            actor_email=actor_email,
            action=action,
            details=details,
            ip_address=ip_address,
        )
    )


def get_client_ip(request: Request):
    return request.client.host if request.client else None


def get_active_department_ids(db: Session, email: str) -> set[str]:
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


def registration_review_scope(
    db: Session,
    current_user: dict,
    role: Role,
    department: Department,
) -> str:
    actor_email = get_actor_email(current_user)
    actor_roles = set(get_user_role_slugs(db, actor_email))

    if "super_administrator" in actor_roles:
        if role.slug != "department_head":
            raise HTTPException(
                status_code=403,
                detail="The Super Administrator reviews Department Head appointments only.",
            )
        return "super_administrator"

    if "system_administrator" in actor_roles:
        if role.slug in PRIVILEGED_ROLES:
            raise HTTPException(
                status_code=403,
                detail="This privileged role can only be appointed by the Super Administrator.",
            )
        return "system_administrator"

    if "department_head" in actor_roles:
        if role.slug in PRIVILEGED_ROLES:
            raise HTTPException(
                status_code=403,
                detail="Department Heads may approve non-administrator department roles only.",
            )
        assigned_department_ids = get_active_department_ids(db, actor_email)
        if department.department_id not in assigned_department_ids:
            raise HTTPException(
                status_code=403,
                detail="Registration review is limited to your assigned department.",
            )
        return "department_head"

    raise HTTPException(
        status_code=403,
        detail="Permission required: registration review",
    )


# ==========================================================
# PUBLIC REGISTRATION OPTIONS
# ==========================================================

@router.get("/registration/options")
def get_registration_options(
    db: Session = Depends(get_db),
):

    roles = (
        db.query(Role)
        .filter(
            Role.is_active.is_(True),
            ~Role.slug.in_(PUBLIC_FORBIDDEN_ROLES),
        )
        .order_by(Role.name)
        .all()
    )

    departments = (
        db.query(Department)
        .filter(Department.is_active.is_(True))
        .order_by(Department.name)
        .all()
    )

    return {
        "roles": [
            {
                "slug": role.slug,
                "name": role.name,
                "description": role.description,
            }
            for role in roles
        ],
        "departments": [
            {
                "department_id": department.department_id,
                "name": department.name,
                "code": department.code,
            }
            for department in departments
        ],
    }


# ==========================================================
# PUBLIC REGISTRATION SUBMISSION
# ==========================================================

@router.post("/registration/submit", status_code=201)
def submit_registration(
    payload: RegistrationSubmission,
    request: Request,
    db: Session = Depends(get_db),
):

    email = str(payload.email).strip().lower()
    employee_id = payload.employee_id
    consume_auth_attempt(
        db,
        operation="registration_submit",
        email=email,
        ip_address=get_client_ip(request),
    )
    full_name = payload.full_name.strip()

    if len(full_name) < 2:
        raise HTTPException(
            status_code=422,
            detail="Full name must contain at least two characters.",
        )

    role = (
        db.query(Role)
        .filter(
            Role.slug == payload.requested_role_slug,
            Role.is_active.is_(True),
        )
        .first()
    )

    if not role or role.slug in PUBLIC_FORBIDDEN_ROLES:
        raise HTTPException(
            status_code=400,
            detail="The selected role is not available for public registration.",
        )

    department = (
        db.query(Department)
        .filter(
            Department.department_id == payload.requested_department_id,
            Department.is_active.is_(True),
        )
        .first()
    )

    if not department:
        raise HTTPException(
            status_code=400,
            detail="The selected department is not available.",
        )

    existing_user = (
        db.query(User)
        .filter(User.email == email)
        .first()
    )

    if existing_user:

        if existing_user.is_active:
            raise HTTPException(
                status_code=409,
                detail="This email is already registered.",
            )

        pending_request = (
            db.query(RegistrationRequest)
            .filter(
                RegistrationRequest.user_email == email,
                RegistrationRequest.status == "pending",
            )
            .first()
        )

        if pending_request:
            raise HTTPException(
                status_code=409,
                detail="A registration request for this email is already pending.",
            )

        # Preserve the inactive user and previous registration history.
        existing_user.full_name = full_name
        existing_user.password = hash_password(payload.password)
        existing_user.role = "pending"
        existing_user.is_active = False
        existing_user.employee_id = employee_id

        new_user = existing_user

    else:

        new_user = User(
            full_name=full_name,
            email=email,
            password=hash_password(payload.password),
            role="pending",
            is_active=False,
            employee_id=employee_id,
            created_at=datetime.now(timezone.utc),
        )

        db.add(new_user)

    registration = RegistrationRequest(
        user_email=email,
        employee_id=employee_id,
        proof_reference=payload.proof_reference,
        requested_role_id=role.role_id,
        requested_department_id=department.department_id,
        status="pending",
        created_at=datetime.now(timezone.utc),
    )

    db.add(registration)

    try:
        # Generate the registration ID before writing the audit event.
        db.flush()

        write_registration_audit(
            db=db,
            action="REGISTRATION_SUBMITTED",
            details=(
                f"Registration request {registration.request_id} submitted. "
                f"Requested role: {role.slug}; "
                f"requested department: {department.code}."
            ),
            ip_address=get_client_ip(request),
        )

        db.commit()
        db.refresh(registration)

    except IntegrityError:
        db.rollback()

        raise HTTPException(
            status_code=409,
            detail=(
                "Registration could not be submitted. "
                "Please check the email and try again."
            ),
        )

    # Issue OTP only after the registration has been safely committed.
    try:

        otp_result = issue_email_verification_code(
            db=db,
            email=email,
            purpose="registration",
        )

    except EmailVerificationError:

        return {
            "message": (
                "Registration was saved, but the verification email "
                "could not be sent. Please request a new verification code."
            ),
            "request_id": registration.request_id,
            "email": email,
            "status": registration.status,
            "email_verified": False,
            "email_delivery": "failed",
        }

    return {
        "message": (
            "Registration submitted successfully. "
            "Please verify your email before approval."
        ),
        "request_id": registration.request_id,
        "email": email,
        "status": registration.status,
        "email_verified": False,
        "verification": otp_result,
    }


# ==========================================================
# PUBLIC: RESEND EMAIL VERIFICATION CODE
# ==========================================================

@router.post("/registration/resend-code")
@router.post("/auth/resend-otp", include_in_schema=False)
def resend_registration_code(
    payload: EmailVerificationResend,
    request: Request,
    db: Session = Depends(get_db),
):

    email = str(payload.email).strip().lower()
    consume_auth_attempt(
        db,
        operation="otp_resend",
        email=email,
        ip_address=get_client_ip(request),
    )

    registration = (
        db.query(RegistrationRequest)
        .filter(
            RegistrationRequest.user_email == email,
            RegistrationRequest.status == "pending",
        )
        .order_by(RegistrationRequest.created_at.desc())
        .first()
    )

    # Avoid revealing whether an email has a pending registration.
    if not registration or registration.email_verified_at is not None:
        return {
            "message": (
                "If an eligible pending registration exists, "
                "a verification email will be sent."
            )
        }

    try:

        result = issue_email_verification_code(
            db=db,
            email=email,
            purpose="registration",
        )

        return {
            "message": "Verification code sent successfully.",
            "email": email,
            "verification": result,
        }

    except EmailVerificationError as exc:

        error_message = str(exc)

        if "wait before requesting" in error_message.lower():
            raise HTTPException(
                status_code=429,
                detail=error_message,
                headers={"Retry-After": str(OTP_RESEND_COOLDOWN_SECONDS)},
            )

        raise HTTPException(
            status_code=503,
            detail=(
                "Unable to send the verification email. "
                "Please try again later."
            ),
        )


# ==========================================================
# PUBLIC: VERIFY REGISTRATION EMAIL
# ==========================================================

@router.post("/registration/verify-email")
@router.post("/auth/verify-email", include_in_schema=False)
def verify_registration_email(
    payload: EmailVerificationSubmission,
    request: Request,
    db: Session = Depends(get_db),
):

    email = str(payload.email).strip().lower()
    ip_address = get_client_ip(request)
    consume_auth_attempt(
        db,
        operation="registration_verify",
        email=email,
        ip_address=ip_address,
    )

    registration = (
        db.query(RegistrationRequest)
        .filter(
            RegistrationRequest.user_email == email,
            RegistrationRequest.status == "pending",
        )
        .order_by(RegistrationRequest.created_at.desc())
        .with_for_update()
        .first()
    )

    if not registration:
        raise HTTPException(
            status_code=404,
            detail="No pending registration was found for this email.",
        )

    if registration.email_verified_at is not None:
        clear_auth_attempts(
            db,
            operation="registration_verify",
            email=email,
            ip_address=ip_address,
        )
        return {
            "message": "Email address has already been verified.",
            "email": email,
            "email_verified": True,
        }

    try:

        is_valid = verify_email_verification_code(
            db=db,
            email=email,
            purpose="registration",
            submitted_code=payload.code,
        )

    except EmailVerificationError:

        raise HTTPException(
            status_code=503,
            detail="Email verification service is temporarily unavailable.",
        )

    if not is_valid:
        raise HTTPException(
            status_code=400,
            detail=(
                "Invalid or expired verification code. "
                "Please request a new code if necessary."
            ),
        )

    now = datetime.now(timezone.utc)

    registration.email_verified_at = now
    clear_auth_attempts(
        db,
        operation="registration_verify",
        email=email,
        ip_address=ip_address,
        commit=False,
    )

    write_registration_audit(
        db=db,
        action="REGISTRATION_EMAIL_VERIFIED",
        details=(
            f"Email verification completed for registration "
            f"{registration.request_id}. Email: {email}."
        ),
        ip_address=get_client_ip(request),
    )

    try:
        db.commit()

    except IntegrityError:
        db.rollback()

        raise HTTPException(
            status_code=409,
            detail="Email verification could not be saved.",
        )

    return {
        "message": "Email address verified successfully.",
        "email": email,
        "request_id": registration.request_id,
        "email_verified": True,
        "verified_at": now,
        "status": registration.status,
    }


# ==========================================================
# SUPER ADMINISTRATOR: VIEW PENDING REQUESTS
# ==========================================================

@router.get("/registration-requests/pending")
def get_pending_registrations(
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):

    require_permission(db, current_user, "users.view")
    actor_email = get_actor_email(current_user)
    actor_roles = set(get_user_role_slugs(db, actor_email))

    requests_query = (
        db.query(RegistrationRequest, User, Role, Department)
        .join(User, User.email == RegistrationRequest.user_email)
        .join(Role, Role.role_id == RegistrationRequest.requested_role_id)
        .join(
            Department,
            Department.department_id
            == RegistrationRequest.requested_department_id,
        )
        .filter(RegistrationRequest.status == "pending")
    )

    if "super_administrator" in actor_roles:
        requests_query = requests_query.filter(Role.slug == "department_head")
    elif "system_administrator" in actor_roles:
        requests_query = requests_query.filter(~Role.slug.in_(PRIVILEGED_ROLES))
    elif "department_head" in actor_roles:
        department_ids = get_active_department_ids(db, actor_email)
        if not department_ids:
            raise HTTPException(
                status_code=403,
                detail="Department Head account has no active department assignment.",
            )
        requests_query = requests_query.filter(
            RegistrationRequest.requested_department_id.in_(department_ids),
            ~Role.slug.in_(PRIVILEGED_ROLES),
        )

    requests = (
        requests_query
        .order_by(RegistrationRequest.created_at.asc())
        .all()
    )

    return {
        "total": len(requests),
        "requests": [
            {
                "request_id": registration.request_id,
                "full_name": user.full_name,
                "email": user.email,
                "employee_id": registration.employee_id,
                "proof_reference": registration.proof_reference,
                "requested_role": {
                    "slug": role.slug,
                    "name": role.name,
                },
                "requested_department": {
                    "department_id": department.department_id,
                    "name": department.name,
                    "code": department.code,
                },
                "status": registration.status,
                "email_verified": (
                    registration.email_verified_at is not None
                ),
                "email_verified_at": registration.email_verified_at,
                "created_at": registration.created_at,
            }
            for registration, user, role, department in requests
        ],
    }


# ==========================================================
# SUPER ADMINISTRATOR: APPROVE REGISTRATION
# ==========================================================

@router.post("/registration-requests/{request_id}/approve")
def approve_registration(
    request_id: str,
    request: Request,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):

    require_permission(db, current_user, "users.create")

    registration = (
        db.query(RegistrationRequest)
        .filter(
            RegistrationRequest.request_id == request_id
        )
        .with_for_update()
        .first()
    )

    if not registration:
        raise HTTPException(
            status_code=404,
            detail="Registration request not found.",
        )

    if registration.status != "pending":
        raise HTTPException(
            status_code=409,
            detail="This registration request has already been reviewed.",
        )

    # Mandatory email verification before approval.
    if registration.email_verified_at is None:
        raise HTTPException(
            status_code=403,
            detail=(
                "Email verification is required before "
                "this registration can be approved."
            ),
        )

    user = (
        db.query(User)
        .filter(User.email == registration.user_email)
        .with_for_update()
        .first()
    )

    role = (
        db.query(Role)
        .filter(
            Role.role_id == registration.requested_role_id,
            Role.is_active.is_(True),
        )
        .first()
    )

    department = (
        db.query(Department)
        .filter(
            Department.department_id == registration.requested_department_id,
            Department.is_active.is_(True),
        )
        .first()
    )

    if not user or not role or not department:
        raise HTTPException(
            status_code=409,
            detail=(
                "The user, requested role, or requested "
                "department is unavailable."
            ),
        )

    review_scope = registration_review_scope(
        db,
        current_user,
        role,
        department,
    )

    existing_user_roles = set(get_user_role_slugs(db, user.email))
    existing_department_ids = get_active_department_ids(db, user.email)
    if role.slug == "department_head" and existing_user_roles.intersection(
        {"super_administrator", "system_administrator"}
    ):
        raise HTTPException(
            status_code=403,
            detail="Administrator accounts cannot be converted into Department Heads.",
        )
    if review_scope == "department_head":
        if existing_user_roles.intersection(PRIVILEGED_ROLES):
            raise HTTPException(
                status_code=403,
                detail="Department Heads cannot approve registrations for privileged accounts.",
            )
        if existing_department_ids and existing_department_ids != {
            department.department_id
        }:
            raise HTTPException(
                status_code=403,
                detail="Registration user is assigned outside your department.",
            )

    if role.slug == "department_head":
        db.query(UserDepartment).filter(
            UserDepartment.user_email == user.email
        ).delete(synchronize_session=False)

    actor_email = get_actor_email(current_user)
    db.query(UserRole).filter(
        UserRole.user_email == user.email
    ).delete(synchronize_session=False)

    existing_role = (
        db.query(UserRole)
        .filter(
            UserRole.user_email == user.email,
            UserRole.role_id == role.role_id,
        )
        .first()
    )

    if not existing_role:
        db.add(UserRole(
            user_email=user.email,
            role_id=role.role_id,
            assigned_by_email=actor_email,
            assigned_at=datetime.now(timezone.utc),
        ))

    existing_department = (
        db.query(UserDepartment)
        .filter(
            UserDepartment.user_email == user.email,
            UserDepartment.department_id == department.department_id,
        )
        .first()
    )

    if not existing_department:
        db.add(
            UserDepartment(
                user_email=user.email,
                department_id=department.department_id,
                is_primary=True,
                assigned_at=datetime.now(timezone.utc),
            )
        )
    elif role.slug == "department_head":
        existing_department.is_primary = True

    # Maintain legacy role compatibility.
    user.role = LEGACY_ROLE_MAP.get(role.slug, role.slug)
    user.employee_id = registration.employee_id
    user.is_active = True
    user.token_version += 1

    registration.status = "approved"
    registration.reviewed_by_email = actor_email
    registration.review_comments = (
        f"Approved by {review_scope.replace('_', ' ').title()}."
    )
    registration.reviewed_at = datetime.now(timezone.utc)

    write_registration_audit(
        db=db,
        action="REGISTRATION_APPROVED",
        actor_email=actor_email,
        ip_address=get_client_ip(request),
        details=(
            f"Registration request {registration.request_id} approved. "
            f"User: {user.email}; role: {role.slug}; "
            f"department: {department.code}; "
            f"actor: {actor_email} ({review_scope})."
        ),
    )

    try:
        db.commit()

    except IntegrityError:
        db.rollback()

        raise HTTPException(
            status_code=409,
            detail=(
                "Registration approval failed because "
                "of a database conflict."
            ),
        )

    return {
        "message": "Registration approved successfully.",
        "email": user.email,
        "role": role.slug,
        "department": department.name,
        "status": registration.status,
    }


# ==========================================================
# SUPER ADMINISTRATOR: REJECT REGISTRATION
# ==========================================================

@router.post("/registration-requests/{request_id}/reject")
def reject_registration(
    request_id: str,
    payload: RegistrationRejection,
    request: Request,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):

    require_permission(db, current_user, "users.update")

    registration = (
        db.query(RegistrationRequest)
        .filter(
            RegistrationRequest.request_id == request_id
        )
        .with_for_update()
        .first()
    )

    if not registration:
        raise HTTPException(
            status_code=404,
            detail="Registration request not found.",
        )

    if registration.status != "pending":
        raise HTTPException(
            status_code=409,
            detail="This registration request has already been reviewed.",
        )

    role = (
        db.query(Role)
        .filter(Role.role_id == registration.requested_role_id)
        .first()
    )
    department = (
        db.query(Department)
        .filter(
            Department.department_id == registration.requested_department_id
        )
        .first()
    )
    if not role or not department:
        raise HTTPException(
            status_code=409,
            detail="The requested role or department is unavailable.",
        )
    review_scope = registration_review_scope(
        db,
        current_user,
        role,
        department,
    )

    actor_email = get_actor_email(current_user)

    registration.status = "rejected"
    registration.reviewed_by_email = actor_email
    registration.review_comments = payload.comments.strip()
    registration.reviewed_at = datetime.now(timezone.utc)

    write_registration_audit(
        db=db,
        action="REGISTRATION_REJECTED",
        actor_email=actor_email,
        ip_address=get_client_ip(request),
        details=(
            f"Registration request {registration.request_id} rejected. "
            f"User: {registration.user_email}. "
            f"Department: {department.code}; actor: {actor_email} "
            f"({review_scope}). Reason: {payload.comments.strip()}."
        ),
    )

    try:
        db.commit()

    except IntegrityError:
        db.rollback()

        raise HTTPException(
            status_code=409,
            detail=(
                "Registration rejection failed because "
                "of a database conflict."
            ),
        )

    return {
        "message": "Registration rejected.",
        "email": registration.user_email,
        "status": registration.status,
        "comments": registration.review_comments,
    }
