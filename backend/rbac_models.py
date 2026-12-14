
"""Database models for SecureDocs RBAC and controlled temporary access."""

from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Index,
)

from database import Base


def utc_now():
    return datetime.now(timezone.utc)


# =======================================
# EXISTING RBAC FOUNDATION MODELS
# =======================================

class Role(Base):
    __tablename__ = "roles"

    role_id = Column(Integer, primary_key=True, autoincrement=True)
    slug = Column(String(80), nullable=False, unique=True)
    name = Column(String(120), nullable=False, unique=True)
    description = Column(Text, nullable=True)
    is_system = Column(Boolean, nullable=False, default=True)
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)


class Permission(Base):
    __tablename__ = "permissions"

    permission_id = Column(Integer, primary_key=True, autoincrement=True)
    permission_key = Column(String(120), nullable=False, unique=True)
    resource = Column(String(80), nullable=False, index=True)
    action = Column(String(80), nullable=False)
    description = Column(Text, nullable=True)


class RolePermission(Base):
    __tablename__ = "role_permissions"

    role_id = Column(
        Integer,
        ForeignKey("roles.role_id", ondelete="CASCADE"),
        primary_key=True,
    )
    permission_id = Column(
        Integer,
        ForeignKey("permissions.permission_id", ondelete="CASCADE"),
        primary_key=True,
    )
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)


class UserRole(Base):
    __tablename__ = "user_roles"

    user_email = Column(
        String(255),
        ForeignKey("users.email", ondelete="CASCADE"),
        primary_key=True,
    )
    role_id = Column(
        Integer,
        ForeignKey("roles.role_id", ondelete="RESTRICT"),
        primary_key=True,
    )
    assigned_by_email = Column(
        String(255),
        ForeignKey("users.email", ondelete="SET NULL"),
        nullable=True,
    )
    assigned_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)


class Department(Base):
    __tablename__ = "departments"

    department_id = Column(String(36), primary_key=True, default=lambda: str(uuid4()))
    name = Column(String(150), nullable=False, unique=True)
    code = Column(String(40), nullable=False, unique=True)
    description = Column(Text, nullable=True)
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)


class UserDepartment(Base):
    __tablename__ = "user_departments"

    user_email = Column(
        String(255),
        ForeignKey("users.email", ondelete="CASCADE"),
        primary_key=True,
    )
    department_id = Column(
        String(36),
        ForeignKey("departments.department_id", ondelete="CASCADE"),
        primary_key=True,
    )
    is_primary = Column(Boolean, nullable=False, default=False)
    assigned_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)


class TemporaryAccessGrant(Base):
    __tablename__ = "temporary_access_grants"

    __table_args__ = (
        CheckConstraint(
            "scope_type IN ('case', 'evidence', 'department')",
            name="ck_temporary_access_grants_scope_type",
        ),
        CheckConstraint(
            "length(trim(scope_id)) > 0",
            name="ck_temporary_access_grants_scope_id",
        ),
        CheckConstraint(
            "expires_at > starts_at",
            name="ck_temporary_access_grants_expiry",
        ),
        UniqueConstraint(
            "access_request_id",
            name="uq_temporary_access_grants_access_request",
        ),
    )

    grant_id = Column(String(36), primary_key=True, default=lambda: str(uuid4()))

    user_email = Column(
        String(255),
        ForeignKey("users.email", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    granted_by_email = Column(
        String(255),
        ForeignKey("users.email", ondelete="RESTRICT"),
        nullable=False,
    )

    permission_id = Column(
        Integer,
        ForeignKey("permissions.permission_id", ondelete="RESTRICT"),
        nullable=False,
    )

    scope_type = Column(String(20), nullable=False)
    scope_id = Column(String(100), nullable=False)
    reason = Column(Text, nullable=False)
    starts_at = Column(DateTime(timezone=True), nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False, index=True)
    revoked_at = Column(DateTime(timezone=True), nullable=True)

    # Nullable so existing grants remain valid.
    access_request_id = Column(
        String(36),
        ForeignKey("access_requests.request_id", ondelete="RESTRICT"),
        nullable=True,
    )

    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)


# =======================================
# NEW: DEPARTMENTAL APPROVAL AUTHORITIES
# =======================================

class DepartmentApprovalAuthority(Base):
    __tablename__ = "department_approval_authorities"

    __table_args__ = (
        CheckConstraint(
            "resource_type IN ('case', 'evidence')",
            name="ck_department_approval_authorities_resource_type",
        ),
        UniqueConstraint(
            "department_id",
            "user_email",
            "resource_type",
            name="uq_department_approval_authority_scope",
        ),
        Index(
            "ix_department_approval_authorities_lookup",
            "department_id",
            "resource_type",
            "is_active",
        ),
    )

    authority_id = Column(String(36), primary_key=True, default=lambda: str(uuid4()))

    department_id = Column(
        String(36),
        ForeignKey("departments.department_id", ondelete="RESTRICT"),
        nullable=False,
    )

    user_email = Column(
        String(255),
        ForeignKey("users.email", ondelete="RESTRICT"),
        nullable=False,
    )

    resource_type = Column(String(20), nullable=False)

    is_active = Column(Boolean, nullable=False, default=True)

    configured_by_email = Column(
        String(255),
        ForeignKey("users.email", ondelete="RESTRICT"),
        nullable=False,
    )

    valid_from = Column(DateTime(timezone=True), nullable=False, default=utc_now)
    valid_until = Column(DateTime(timezone=True), nullable=True)
    revoked_at = Column(DateTime(timezone=True), nullable=True)

    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)


# =======================================
# NEW: ACCESS REQUESTS
# =======================================

class AccessRequest(Base):
    __tablename__ = "access_requests"

    __table_args__ = (
        CheckConstraint(
            "scope_type IN ('case', 'evidence')",
            name="ck_access_requests_scope_type",
        ),
        CheckConstraint(
            "status IN ('pending', 'approved', 'rejected', 'cancelled', 'expired')",
            name="ck_access_requests_status",
        ),
        CheckConstraint(
            "requested_expires_at > requested_starts_at",
            name="ck_access_requests_expiry",
        ),
        Index(
            "ix_access_requests_requester_status",
            "requester_email",
            "status",
        ),
        Index(
            "ix_access_requests_scope",
            "scope_type",
            "scope_id",
        ),
    )

    request_id = Column(String(36), primary_key=True, default=lambda: str(uuid4()))

    requester_email = Column(
        String(255),
        ForeignKey("users.email", ondelete="RESTRICT"),
        nullable=False,
    )

    permission_id = Column(
        Integer,
        ForeignKey("permissions.permission_id", ondelete="RESTRICT"),
        nullable=False,
    )

    scope_type = Column(String(20), nullable=False)
    scope_id = Column(String(100), nullable=False)

    reason = Column(Text, nullable=False)

    requested_starts_at = Column(DateTime(timezone=True), nullable=False)
    requested_expires_at = Column(DateTime(timezone=True), nullable=False)

    status = Column(String(20), nullable=False, default="pending")

    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)
    decided_at = Column(DateTime(timezone=True), nullable=True)


# =======================================
# NEW: DEPARTMENTAL APPROVAL DECISIONS
# =======================================

class AccessRequestApproval(Base):
    __tablename__ = "access_request_approvals"

    __table_args__ = (
        CheckConstraint(
            "decision IN ('pending', 'approved', 'rejected')",
            name="ck_access_request_approvals_decision",
        ),
        UniqueConstraint(
            "request_id",
            "department_id",
            name="uq_access_request_approval_department",
        ),
        Index(
            "ix_access_request_approvals_department_decision",
            "department_id",
            "decision",
        ),
    )

    approval_id = Column(String(36), primary_key=True, default=lambda: str(uuid4()))

    request_id = Column(
        String(36),
        ForeignKey("access_requests.request_id", ondelete="RESTRICT"),
        nullable=False,
    )

    department_id = Column(
        String(36),
        ForeignKey("departments.department_id", ondelete="RESTRICT"),
        nullable=False,
    )

    decision = Column(String(20), nullable=False, default="pending")

    decided_by_email = Column(
        String(255),
        ForeignKey("users.email", ondelete="RESTRICT"),
        nullable=True,
    )

    comments = Column(Text, nullable=True)
    decided_at = Column(DateTime(timezone=True), nullable=True)

    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)

# =======================================
# NEW: USER REGISTRATION APPROVALS
# =======================================

class RegistrationRequest(Base):
    __tablename__ = "registration_requests"

    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'approved', 'rejected')",
            name="ck_registration_requests_status",
        ),
        Index(
            "ix_registration_requests_status_created",
            "status",
            "created_at",
        ),
        Index(
            "ix_registration_requests_user_status",
            "user_email",
            "status",
        ),
    )

    request_id = Column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid4()),
    )

    user_email = Column(
        String(255),
        ForeignKey("users.email", ondelete="RESTRICT"),
        nullable=False,
    )

    employee_id = Column(String(64), nullable=True)
    proof_reference = Column(String(500), nullable=True)

    requested_role_id = Column(
        Integer,
        ForeignKey("roles.role_id", ondelete="RESTRICT"),
        nullable=False,
    )

    requested_department_id = Column(
        String(36),
        ForeignKey("departments.department_id", ondelete="RESTRICT"),
        nullable=False,
    )

    status = Column(
        String(20),
        nullable=False,
        default="pending",
    )

    reviewed_by_email = Column(
        String(255),
        ForeignKey("users.email", ondelete="SET NULL"),
        nullable=True,
    )

    review_comments = Column(Text, nullable=True)

    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )

    reviewed_at = Column(
        DateTime(timezone=True),
        nullable=True,
    )

    email_verified_at = Column(
        DateTime(timezone=True),
        nullable=True,
    )

# =======================================
# EMAIL VERIFICATION AND PASSWORD RESET
# =======================================

class EmailVerificationCode(Base):
    __tablename__ = "email_verification_codes"

    __table_args__ = (
        CheckConstraint(
            "purpose IN ('registration', 'password_reset', 'login')",
            name="ck_email_verification_purpose",
        ),
        CheckConstraint(
            "attempts >= 0 AND attempts <= max_attempts",
            name="ck_email_verification_attempts",
        ),
        CheckConstraint(
            "max_attempts > 0",
            name="ck_email_verification_max_attempts",
        ),
        Index(
            "ix_email_verification_email_purpose",
            "email",
            "purpose",
        ),
        Index(
            "ix_email_verification_expires_at",
            "expires_at",
        ),
    )

    code_id = Column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid4()),
    )

    email = Column(String(255), nullable=False)
    purpose = Column(String(32), nullable=False)

    # Store only the HMAC hash, never the actual OTP.
    code_hash = Column(String(64), nullable=False)

    expires_at = Column(DateTime(timezone=True), nullable=False)
    attempts = Column(Integer, nullable=False, default=0)
    max_attempts = Column(Integer, nullable=False, default=5)

    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )

    resend_after = Column(DateTime(timezone=True), nullable=False)
    consumed_at = Column(DateTime(timezone=True), nullable=True)
    superseded_at = Column(DateTime(timezone=True), nullable=True)

