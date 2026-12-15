"""Add auditable HMAC signatures for evidence and versions.

Revision ID: 20261215_document_signatures
Revises: 20261214_employee_login_otp
Create Date: 2026-12-15
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20261215_document_signatures"
down_revision: Union[str, None] = "20261214_employee_login_otp"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


SIGNING_ROLE_SLUGS = (
    "super_administrator",
    "department_head",
    "investigation_officer",
    "senior_investigation_officer",
    "evidence_collection_officer",
    "evidence_custodian",
    "forensic_examiner",
    "digital_forensic_analyst",
    "cybercrime_analyst",
    "incident_response_officer",
    "prosecutor_legal_officer",
    "legal_advisor",
    "external_auditor",
    "evidence_review_officer",
)


def upgrade() -> None:
    op.create_table(
        "document_signatures",
        sa.Column("signature_id", sa.String(length=36), nullable=False),
        sa.Column("evidence_id", sa.String(length=40), nullable=False),
        sa.Column("version_id", sa.String(length=36), nullable=True),
        sa.Column("signer_user_id", sa.String(length=255), nullable=False),
        sa.Column("signer_email", sa.String(length=255), nullable=False),
        sa.Column("signer_role", sa.String(length=80), nullable=False),
        sa.Column("approval_note", sa.Text(), nullable=True),
        sa.Column("purpose", sa.String(length=160), nullable=True),
        sa.Column("document_sha256", sa.String(length=64), nullable=False),
        sa.Column("signature_algorithm", sa.String(length=32), nullable=False),
        sa.Column("signature_value", sa.String(length=64), nullable=False),
        sa.Column("is_valid", sa.Boolean(), nullable=True),
        sa.Column("last_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("signed_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "signature_algorithm = 'HMAC-SHA256'",
            name="ck_document_signatures_algorithm",
        ),
        sa.ForeignKeyConstraint(
            ["evidence_id"],
            ["evidence.evidence_id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["version_id"],
            ["evidence_versions.version_id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["signer_user_id"],
            ["users.email"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("signature_id"),
    )
    op.create_index(
        "ix_document_signatures_evidence_signed_at",
        "document_signatures",
        ["evidence_id", "signed_at"],
    )
    op.create_index(
        "ix_document_signatures_version_id",
        "document_signatures",
        ["version_id"],
    )

    connection = op.get_bind()
    permission_id = connection.execute(
        sa.text("SELECT COALESCE(MAX(permission_id), 0) + 1 FROM permissions")
    ).scalar_one()
    connection.execute(
        sa.text(
            "INSERT INTO permissions "
            "(permission_id, permission_key, resource, action, description) "
            "VALUES (:permission_id, :permission_key, :resource, :action, "
            ":description)"
        ),
        {
            "permission_id": permission_id,
            "permission_key": "evidence.sign",
            "resource": "evidence",
            "action": "sign",
            "description": (
                "Digitally sign evidence and versions within authorized scope."
            ),
        },
    )
    connection.execute(
        sa.text(
            "SELECT setval(pg_get_serial_sequence('permissions', "
            "'permission_id'), :permission_id, true)"
        ),
        {"permission_id": permission_id},
    )
    connection.execute(
        sa.text(
            "INSERT INTO role_permissions (role_id, permission_id) "
            "SELECT roles.role_id, :permission_id FROM roles "
            "WHERE roles.slug IN :role_slugs"
        ).bindparams(
            sa.bindparam("role_slugs", expanding=True)
        ),
        {
            "permission_id": permission_id,
            "role_slugs": SIGNING_ROLE_SLUGS,
        },
    )


def downgrade() -> None:
    connection = op.get_bind()
    connection.execute(
        sa.text(
            "DELETE FROM role_permissions WHERE permission_id IN "
            "(SELECT permission_id FROM permissions "
            "WHERE permission_key = 'evidence.sign')"
        )
    )
    connection.execute(
        sa.text(
            "DELETE FROM permissions WHERE permission_key = 'evidence.sign'"
        )
    )
    op.drop_index(
        "ix_document_signatures_version_id",
        table_name="document_signatures",
    )
    op.drop_index(
        "ix_document_signatures_evidence_signed_at",
        table_name="document_signatures",
    )
    op.drop_table("document_signatures")
