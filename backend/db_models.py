
from sqlalchemy import (
    Column,
    String,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    PrimaryKeyConstraint,
    BigInteger,
    Integer,
    Text,
    CheckConstraint,
    Index,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship
from datetime import datetime, timezone
from uuid import uuid4

from database import Base


# =======================================
# USERS TABLE
# =======================================

class User(Base):
    __tablename__ = "users"

    email = Column(String(255), primary_key=True, index=True)
    full_name = Column(String(100), nullable=False)
    password = Column(String(255), nullable=False)

    role = Column(
        String(50),
        nullable=False,
        default="investigator"
    )

    is_active = Column(Boolean, nullable=False, default=True)
    token_version = Column(Integer, nullable=False, default=0)
    employee_id = Column(String(64), nullable=True)

    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc)
    )


class AuthRateLimitEvent(Base):
    __tablename__ = "auth_rate_limit_events"

    __table_args__ = (
        Index(
            "ix_auth_rate_limit_operation_bucket_time",
            "operation",
            "bucket_hash",
            "occurred_at",
        ),
        Index("ix_auth_rate_limit_occurred_at", "occurred_at"),
    )

    event_id = Column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid4()),
    )
    operation = Column(String(40), nullable=False)
    bucket_hash = Column(String(64), nullable=False)
    occurred_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    is_lockout = Column(Boolean, nullable=False, default=False)


# =======================================
# INVESTIGATION CASES TABLE
# =======================================

class Case(Base):
    __tablename__ = "cases"

    case_id = Column(String(20), primary_key=True, index=True)
    case_title = Column(String(150), nullable=False)
    description = Column(String(2000), nullable=False)
    case_type = Column(String(100), nullable=False)
    incident_date = Column(Date, nullable=True)

    department_id = Column(
        String(36),
        ForeignKey("departments.department_id", ondelete="SET NULL"),
        nullable=True,
        index=True
    )

    created_by = Column(
        String(255),
        ForeignKey("users.email"),
        nullable=False
    )

    status = Column(
        String(30),
        nullable=False,
        default="Open"
    )

    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc)
    )


# =======================================
# CASE ASSIGNMENTS TABLE
# =======================================

class CaseAssignment(Base):
    __tablename__ = "case_assignments"

    case_id = Column(
        String(20),
        ForeignKey("cases.case_id", ondelete="CASCADE"),
        nullable=False
    )

    user_email = Column(
        String(255),
        ForeignKey("users.email"),
        nullable=False
    )

    __table_args__ = (
        PrimaryKeyConstraint("case_id", "user_email"),
    )


# =======================================
# EVIDENCE TABLE
# =======================================

class Evidence(Base):
    __tablename__ = "evidence"

    evidence_id = Column(
        String(40),
        primary_key=True,
        index=True
    )

    case_id = Column(
        String(20),
        ForeignKey("cases.case_id", ondelete="RESTRICT"),
        nullable=False,
        index=True
    )

    original_filename = Column(
        String(255),
        nullable=False
    )

    stored_filename = Column(
        String(255),
        nullable=False
    )

    file_path = Column(
        String(1000),
        nullable=True
    )

    file_type = Column(
        String(100),
        nullable=False
    )

    file_size = Column(
        BigInteger,
        nullable=False
    )

    sha256_hash = Column(
        String(64),
        nullable=False
    )

    uploaded_by = Column(
        String(255),
        ForeignKey("users.email"),
        nullable=False
    )

    status = Column(
        String(30),
        nullable=False,
        default="Pending"
    )

    uploaded_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc)
    )

    retention_until = Column(DateTime(timezone=True), nullable=True)
    legal_hold = Column(Boolean, nullable=False, default=False)

    storage_reference = relationship(
        "EvidenceStorageReference",
        back_populates="evidence",
        uselist=False,
    )


# =======================================
# EVIDENCE STORAGE REFERENCES TABLE
# =======================================

class EvidenceStorageReference(Base):
    __tablename__ = "evidence_storage_references"

    __table_args__ = (
        CheckConstraint(
            "storage_provider IN ('local', 's3', 'gcs', 'azure_blob', 'object')",
            name="ck_evidence_storage_references_provider",
        ),
        CheckConstraint(
            "length(trim(storage_key)) > 0",
            name="ck_evidence_storage_references_key",
        ),
        CheckConstraint(
            "(storage_provider = 'local' AND storage_uri IS NULL) OR "
            "(storage_provider <> 'local' AND storage_uri IS NOT NULL)",
            name="ck_evidence_storage_references_uri",
        ),
        UniqueConstraint(
            "storage_provider",
            "storage_key",
            name="uq_evidence_storage_references_provider_key",
        ),
        Index(
            "ix_evidence_storage_references_provider",
            "storage_provider",
        ),
    )

    evidence_id = Column(
        String(40),
        ForeignKey("evidence.evidence_id", ondelete="RESTRICT"),
        primary_key=True,
    )

    storage_provider = Column(
        String(32),
        nullable=False,
        default="local"
    )

    storage_key = Column(
        String(512),
        nullable=False
    )

    storage_uri = Column(
        Text,
        nullable=True
    )

    legacy_path = Column(
        Text,
        nullable=True
    )

    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    evidence = relationship(
        "Evidence",
        back_populates="storage_reference"
    )


# =======================================
# AUDIT LOGS TABLE
# =======================================

class AuditLog(Base):
    __tablename__ = "audit_logs"

    audit_id = Column(
        BigInteger,
        primary_key=True,
        autoincrement=True
    )

    evidence_id = Column(
        String(40),
        ForeignKey("evidence.evidence_id", ondelete="SET NULL"),
        nullable=True,
        index=True
    )

    case_id = Column(
        String(20),
        ForeignKey("cases.case_id", ondelete="SET NULL"),
        nullable=True,
        index=True
    )

    actor_email = Column(
        String(255),
        ForeignKey("users.email", ondelete="SET NULL"),
        nullable=True,
        index=True
    )

    action = Column(
        String(50),
        nullable=False
    )

    details = Column(
        Text,
        nullable=True
    )

    ip_address = Column(
        String(45),
        nullable=True
    )

    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        index=True
    )


# =======================================
# EVIDENCE VERSIONS TABLE
# =======================================

class EvidenceVersion(Base):
    __tablename__ = "evidence_versions"

    __table_args__ = (
        UniqueConstraint(
            "evidence_id",
            "version_number",
            name="uq_evidence_versions_evidence_version",
        ),
        CheckConstraint(
            "version_number > 0",
            name="ck_evidence_versions_version_number",
        ),
        CheckConstraint(
            "file_size > 0",
            name="ck_evidence_versions_file_size",
        ),
        CheckConstraint(
            "storage_provider IN ('local', 's3', 'gcs', 'azure_blob', 'object')",
            name="ck_evidence_versions_provider",
        ),
        CheckConstraint(
            "length(trim(storage_key)) > 0",
            name="ck_evidence_versions_storage_key",
        ),
        CheckConstraint(
            "(storage_provider = 'local' AND storage_uri IS NULL) OR "
            "(storage_provider <> 'local' AND storage_uri IS NOT NULL)",
            name="ck_evidence_versions_storage_uri",
        ),
        Index(
            "ix_evidence_versions_evidence_id",
            "evidence_id",
        ),
    )

    version_id = Column(
        String(36),
        primary_key=True,
    )

    evidence_id = Column(
        String(40),
        ForeignKey("evidence.evidence_id", ondelete="RESTRICT"),
        nullable=False,
    )

    version_number = Column(
        Integer,
        nullable=False,
    )

    original_filename = Column(
        String(255),
        nullable=False,
    )

    stored_filename = Column(
        String(255),
        nullable=False,
    )

    storage_provider = Column(
        String(32),
        nullable=False,
        default="local",
    )

    storage_key = Column(
        String(512),
        nullable=False,
    )

    storage_uri = Column(
        Text,
        nullable=True,
    )

    legacy_path = Column(
        Text,
        nullable=True,
    )

    file_type = Column(
        String(100),
        nullable=False,
    )

    file_size = Column(
        BigInteger,
        nullable=False,
    )

    sha256_hash = Column(
        String(64),
        nullable=False,
    )

    uploaded_by = Column(
        String(255),
        ForeignKey("users.email", ondelete="RESTRICT"),
        nullable=False,
    )

    change_description = Column(
        Text,
        nullable=True,
    )

    uploaded_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    evidence = relationship("Evidence")


# =======================================
# EVIDENCE CHAIN OF CUSTODY MODELS
# =======================================

class EvidenceCustody(Base):
    __tablename__ = "evidence_custody"

    __table_args__ = (
        UniqueConstraint(
            "evidence_id",
            name="uq_evidence_custody_evidence",
        ),
    )

    custody_id = Column(
        String(36),
        primary_key=True,
    )

    evidence_id = Column(
        String(40),
        ForeignKey("evidence.evidence_id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    current_custodian_email = Column(
        String(255),
        ForeignKey("users.email", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    assigned_by_email = Column(
        String(255),
        ForeignKey("users.email", ondelete="RESTRICT"),
        nullable=False,
    )

    assigned_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    updated_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )


class EvidenceCustodyTransfer(Base):
    __tablename__ = "evidence_custody_transfers"

    __table_args__ = (
        CheckConstraint(
            "status IN ('PENDING', 'ACCEPTED', 'REJECTED', 'CANCELLED')",
            name="ck_custody_transfer_status",
        ),
        CheckConstraint(
            "from_email <> to_email",
            name="ck_custody_transfer_different_users",
        ),
        Index(
            "ix_custody_transfers_evidence_status",
            "evidence_id",
            "status",
        ),
        Index(
            "ix_custody_transfers_recipient_status",
            "to_email",
            "status",
        ),
    )

    transfer_id = Column(
        String(36),
        primary_key=True,
    )

    evidence_id = Column(
        String(40),
        ForeignKey("evidence.evidence_id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    from_email = Column(
        String(255),
        ForeignKey("users.email", ondelete="RESTRICT"),
        nullable=False,
    )

    to_email = Column(
        String(255),
        ForeignKey("users.email", ondelete="RESTRICT"),
        nullable=False,
    )

    requested_by_email = Column(
        String(255),
        ForeignKey("users.email", ondelete="RESTRICT"),
        nullable=False,
    )

    reason = Column(
        Text,
        nullable=False,
    )

    status = Column(
        String(20),
        nullable=False,
        default="PENDING",
    )

    requested_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    responded_at = Column(
        DateTime(timezone=True),
        nullable=True,
    )

    response_comment = Column(
        Text,
        nullable=True,
    )


class DocumentSignature(Base):
    __tablename__ = "document_signatures"

    __table_args__ = (
        CheckConstraint(
            "signature_algorithm = 'HMAC-SHA256'",
            name="ck_document_signatures_algorithm",
        ),
        Index(
            "ix_document_signatures_evidence_signed_at",
            "evidence_id",
            "signed_at",
        ),
        Index(
            "ix_document_signatures_version_id",
            "version_id",
        ),
    )

    signature_id = Column(String(36), primary_key=True)

    evidence_id = Column(
        String(40),
        ForeignKey("evidence.evidence_id", ondelete="RESTRICT"),
        nullable=False,
    )

    version_id = Column(
        String(36),
        ForeignKey("evidence_versions.version_id", ondelete="RESTRICT"),
        nullable=True,
    )

    signer_user_id = Column(
        String(255),
        ForeignKey("users.email", ondelete="RESTRICT"),
        nullable=False,
    )

    signer_email = Column(String(255), nullable=False)
    signer_role = Column(String(80), nullable=False)
    approval_note = Column(Text, nullable=True)
    purpose = Column(String(160), nullable=True)
    document_sha256 = Column(String(64), nullable=False)
    signature_algorithm = Column(String(32), nullable=False)
    signature_value = Column(String(64), nullable=False)
    is_valid = Column(Boolean, nullable=True)
    last_verified_at = Column(DateTime(timezone=True), nullable=True)
    signed_at = Column(DateTime(timezone=True), nullable=False)
