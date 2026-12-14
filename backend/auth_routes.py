import logging
import re
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session

from auth import (
    create_access_token,
    hash_password,
    verify_access_token,
    verify_password,
)
from auth_rate_limit import consume_auth_attempt, clear_auth_attempts
from database import get_db
from db_models import AuditLog, User
from dependencies import get_current_user
from email_verification_service import (
    EmailVerificationError,
    OTP_RESEND_COOLDOWN_SECONDS,
    issue_email_verification_code,
    verify_email_verification_code,
)


logger = logging.getLogger("sdems.auth")
router = APIRouter(prefix="/auth", tags=["Authentication"])


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class LoginOtpChallengeRequest(BaseModel):
    challenge_token: str = Field(min_length=20, max_length=2048)


class LoginOtpVerificationRequest(LoginOtpChallengeRequest):
    code: str = Field(min_length=6, max_length=6, pattern=r"^\d{6}$")


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=12, max_length=128)


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    email: EmailStr
    code: str = Field(min_length=6, max_length=6, pattern=r"^\d{6}$")
    new_password: str = Field(min_length=12, max_length=128)


def validate_password_strength(password: str) -> None:
    if not (
        re.search(r"[a-z]", password)
        and re.search(r"[A-Z]", password)
        and re.search(r"\d", password)
        and re.search(r"[^A-Za-z0-9]", password)
    ):
        raise HTTPException(
            status_code=422,
            detail=(
                "Password must include lowercase and uppercase letters, "
                "a number, and a special character."
            ),
        )


def get_client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def record_password_audit(
    db: Session,
    actor_email: str,
    action: str,
    request: Request,
) -> None:
    db.add(
        AuditLog(
            actor_email=actor_email,
            action=action,
            details="Password credential updated.",
            ip_address=get_client_ip(request),
            created_at=datetime.now(timezone.utc),
        )
    )


def record_login_audit(
    db: Session,
    actor_email: str | None,
    action: str,
    details: str,
    request: Request,
) -> None:
    db.add(
        AuditLog(
            actor_email=actor_email,
            action=action,
            details=details,
            ip_address=get_client_ip(request),
            created_at=datetime.now(timezone.utc),
        )
    )


def _login_challenge(email: str, token_version: int) -> str:
    return create_access_token(
        {
            "sub": email,
            "token_version": token_version,
            "token_type": "login_otp_challenge",
        },
        expires_delta=timedelta(minutes=5),
    )


def _decode_login_challenge(challenge_token: str) -> dict | None:
    token_data = verify_access_token(challenge_token)
    if (
        not token_data
        or token_data.get("token_type") != "login_otp_challenge"
        or not token_data.get("sub")
        or type(token_data.get("token_version")) is not int
    ):
        return None
    token_data["sub"] = token_data["sub"].strip().lower()
    return token_data


def _issue_login_otp(
    db: Session,
    email: str,
    request: Request,
    details: str,
) -> dict:
    try:
        result = issue_email_verification_code(
            db=db,
            email=email,
            purpose="login",
        )
    except EmailVerificationError as error:
        record_login_audit(
            db,
            email,
            "LOGIN_OTP_FAILED",
            "Login OTP could not be issued.",
            request,
        )
        db.commit()
        if "wait before requesting" in str(error).lower():
            raise HTTPException(
                status_code=429,
                detail="Please wait before requesting another login code.",
                headers={"Retry-After": str(OTP_RESEND_COOLDOWN_SECONDS)},
            ) from None
        raise HTTPException(
            status_code=503,
            detail="Unable to complete sign-in. Please try again later.",
        ) from None

    record_login_audit(
        db,
        email,
        "LOGIN_OTP_SENT",
        details,
        request,
    )
    db.commit()
    return result


def start_login(
    email: str,
    password: str,
    request: Request,
    db: Session,
) -> dict:
    email = email.strip().lower()
    ip_address = get_client_ip(request)
    consume_auth_attempt(db, "login", email, ip_address)

    user = db.query(User).filter(User.email == email).first()
    if (
        not user
        or not user.is_active
        or not verify_password(password, user.password)
    ):
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password.",
        )

    clear_auth_attempts(
        db,
        "login",
        email,
        ip_address,
    )

    try:
        consume_auth_attempt(
            db,
            "login_otp_send",
            email,
            ip_address,
        )
    except HTTPException as error:
        if error.status_code == 429:
            record_login_audit(
                db,
                email,
                "LOGIN_OTP_FAILED",
                "Login OTP rate limit was reached.",
                request,
            )
            db.commit()
        raise

    verification = _issue_login_otp(
        db,
        email,
        request,
        "Login OTP sent.",
    )
    return {
        "message": "A sign-in code has been sent to your email address.",
        "challenge_required": True,
        "challenge_token": _login_challenge(email, user.token_version),
        "resend_after_seconds": verification["resend_after_seconds"],
    }


@router.post("/login")
def login(
    payload: LoginRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    return start_login(
        email=str(payload.email),
        password=payload.password,
        request=request,
        db=db,
    )


@router.post("/login/verify-otp")
def verify_login_otp(
    payload: LoginOtpVerificationRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    ip_address = get_client_ip(request)
    challenge = _decode_login_challenge(payload.challenge_token)
    if not challenge:
        consume_auth_attempt(
            db,
            "login_otp_verify",
            None,
            ip_address,
        )
        record_login_audit(
            db,
            None,
            "LOGIN_OTP_FAILED",
            "An invalid or expired login challenge was submitted.",
            request,
        )
        db.commit()
        raise HTTPException(
            status_code=401,
            detail="Login challenge is invalid or expired. Please sign in again.",
        )

    email = challenge["sub"]
    consume_auth_attempt(
        db,
        "login_otp_verify",
        email,
        ip_address,
    )
    try:
        is_valid = verify_email_verification_code(
            db=db,
            email=email,
            purpose="login",
            submitted_code=payload.code,
        )
    except EmailVerificationError:
        record_login_audit(
            db,
            email,
            "LOGIN_OTP_FAILED",
            "Login OTP verification could not be completed.",
            request,
        )
        db.commit()
        raise HTTPException(
            status_code=503,
            detail="Unable to verify the sign-in code. Please try again.",
        ) from None

    if not is_valid:
        record_login_audit(
            db,
            email,
            "LOGIN_OTP_FAILED",
            "Login OTP verification failed.",
            request,
        )
        db.commit()
        raise HTTPException(
            status_code=400,
            detail="Invalid or expired sign-in code.",
        )

    user = (
        db.query(User)
        .filter(User.email == email)
        .with_for_update()
        .first()
    )
    if (
        not user
        or not user.is_active
        or user.token_version != challenge["token_version"]
    ):
        record_login_audit(
            db,
            email,
            "LOGIN_OTP_FAILED",
            "Login OTP challenge no longer matches an active session version.",
            request,
        )
        db.commit()
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired login challenge. Please sign in again.",
        )

    clear_auth_attempts(
        db,
        "login",
        email,
        ip_address,
        commit=False,
    )
    clear_auth_attempts(
        db,
        "login_otp_verify",
        email,
        ip_address,
        commit=False,
    )
    clear_auth_attempts(
        db,
        "login_otp_send",
        email,
        ip_address,
        commit=False,
    )
    record_login_audit(
        db,
        email,
        "LOGIN_OTP_VERIFIED",
        "Login OTP verified successfully.",
        request,
    )
    db.commit()

    return {
        "message": "Sign-in verified successfully.",
        "access_token": create_access_token(
            {
                "sub": email,
                "token_version": user.token_version,
                "token_type": "access",
            }
        ),
        "token_type": "bearer",
    }


@router.post("/login/resend-otp")
def resend_login_otp(
    payload: LoginOtpChallengeRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    ip_address = get_client_ip(request)
    challenge = _decode_login_challenge(payload.challenge_token)
    if not challenge:
        consume_auth_attempt(
            db,
            "login_otp_send",
            None,
            ip_address,
        )
        record_login_audit(
            db,
            None,
            "LOGIN_OTP_FAILED",
            "An invalid or expired login challenge was used to request an OTP.",
            request,
        )
        db.commit()
        raise HTTPException(
            status_code=401,
            detail="Login challenge is invalid or expired. Please sign in again.",
        )

    email = challenge["sub"]
    try:
        consume_auth_attempt(
            db,
            "login_otp_send",
            email,
            ip_address,
        )
    except HTTPException as error:
        if error.status_code == 429:
            record_login_audit(
                db,
                email,
                "LOGIN_OTP_FAILED",
                "Login OTP resend rate limit was reached.",
                request,
            )
            db.commit()
        raise

    user = db.query(User).filter(User.email == email).first()
    if (
        not user
        or not user.is_active
        or user.token_version != challenge["token_version"]
    ):
        record_login_audit(
            db,
            email,
            "LOGIN_OTP_FAILED",
            "Login OTP resend challenge is no longer valid.",
            request,
        )
        db.commit()
        raise HTTPException(
            status_code=401,
            detail="Login challenge is invalid or expired. Please sign in again.",
        )

    verification = _issue_login_otp(
        db,
        email,
        request,
        "Login OTP resent.",
    )
    return {
        "message": "A new sign-in code has been sent to your email address.",
        "challenge_token": _login_challenge(email, user.token_version),
        "resend_after_seconds": verification["resend_after_seconds"],
    }


@router.post("/change-password")
def change_password(
    payload: ChangePasswordRequest,
    request: Request,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    validate_password_strength(payload.new_password)
    email = current_user["email"]
    user = db.query(User).filter(User.email == email).with_for_update().first()
    if not user or not verify_password(payload.current_password, user.password):
        raise HTTPException(
            status_code=400,
            detail="Current password is incorrect.",
        )
    if verify_password(payload.new_password, user.password):
        raise HTTPException(
            status_code=422,
            detail="New password must be different from the current password.",
        )

    user.password = hash_password(payload.new_password)
    user.token_version += 1
    record_password_audit(db, email, "PASSWORD_CHANGED", request)
    db.commit()
    return {
        "message": "Password changed. Other sessions have been signed out.",
        "access_token": create_access_token(
            {"sub": email, "token_version": user.token_version}
        ),
        "token_type": "bearer",
    }


@router.post("/logout")
def logout(
    request: Request,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    db.add(
        AuditLog(
            actor_email=current_user["email"],
            action="AUTH_LOGOUT",
            details="User signed out of the current session.",
            ip_address=get_client_ip(request),
            created_at=datetime.now(timezone.utc),
        )
    )
    db.commit()
    return {"message": "Signed out successfully."}


@router.post("/revoke-sessions")
def revoke_sessions(
    request: Request,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    email = current_user["email"]
    user = db.query(User).filter(User.email == email).with_for_update().first()
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="User not found or inactive.")

    user.token_version += 1
    db.add(
        AuditLog(
            actor_email=email,
            action="SESSIONS_REVOKED",
            details="All previously issued sessions were revoked.",
            ip_address=get_client_ip(request),
            created_at=datetime.now(timezone.utc),
        )
    )
    db.commit()
    return {
        "message": "All sessions have been revoked. Please sign in again.",
        "requires_relogin": True,
    }


@router.post("/forgot-password")
def forgot_password(
    payload: ForgotPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    email = str(payload.email).strip().lower()
    consume_auth_attempt(
        db,
        operation="password_reset_request",
        email=email,
        ip_address=get_client_ip(request),
    )
    user_exists = (
        db.query(User.email)
        .filter(User.email == email, User.is_active.is_(True))
        .first()
        is not None
    )
    if user_exists:
        try:
            issue_email_verification_code(
                db=db,
                email=email,
                purpose="password_reset",
            )
        except EmailVerificationError:
            # Keep the public response indistinguishable for known and unknown
            # addresses; delivery/configuration details stay in server logs.
            logger.warning("Password reset OTP could not be issued.")

    return {
        "message": (
            "If an active account exists for that email, a password reset "
            "code has been sent."
        )
    }


@router.post("/reset-password")
def reset_password(
    payload: ResetPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    validate_password_strength(payload.new_password)
    email = str(payload.email).strip().lower()
    ip_address = get_client_ip(request)
    consume_auth_attempt(
        db,
        operation="password_reset",
        email=email,
        ip_address=ip_address,
    )

    try:
        is_valid = verify_email_verification_code(
            db=db,
            email=email,
            purpose="password_reset",
            submitted_code=payload.code,
        )
    except EmailVerificationError:
        raise HTTPException(
            status_code=503,
            detail="Password reset service is temporarily unavailable.",
        ) from None

    user = (
        db.query(User)
        .filter(User.email == email, User.is_active.is_(True))
        .with_for_update()
        .first()
    )
    if not is_valid or not user:
        raise HTTPException(
            status_code=400,
            detail="Invalid or expired reset code.",
        )
    if verify_password(payload.new_password, user.password):
        raise HTTPException(
            status_code=422,
            detail="New password must be different from the current password.",
        )

    user.password = hash_password(payload.new_password)
    user.token_version += 1
    clear_auth_attempts(
        db,
        operation="password_reset",
        email=email,
        ip_address=ip_address,
        commit=False,
    )
    record_password_audit(db, email, "PASSWORD_RESET", request)
    db.commit()
    return {"message": "Password reset successfully. You can now sign in."}
