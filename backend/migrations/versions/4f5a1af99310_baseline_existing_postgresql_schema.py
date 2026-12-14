"""Baseline: existing PostgreSQL schema.

Revision ID: 4f5a1af99310
Revises:
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "4f5a1af99310"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # USERS
    op.create_table(
        "users",
        sa.Column("email", sa.String(255), nullable=False),
        sa.Column("full_name", sa.String(100), nullable=False),
        sa.Column("password", sa.String(255), nullable=False),
        sa.Column("role", sa.String(50), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("email", name="users_pkey"),
    )
    op.create_index("ix_users_email", "users", ["email"])

    # CASES
    op.create_table(
        "cases",
        sa.Column("case_id", sa.String(20), nullable=False),
        sa.Column("case_title", sa.String(150), nullable=False),
        sa.Column("description", sa.String(2000), nullable=False),
        sa.Column("case_type", sa.String(100), nullable=False),
        sa.Column("incident_date", sa.Date(), nullable=True),
        sa.Column("created_by", sa.String(255), nullable=False),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.email"],
            name="cases_created_by_fkey",
        ),
        sa.PrimaryKeyConstraint("case_id", name="cases_pkey"),
    )
    op.create_index("ix_cases_case_id", "cases", ["case_id"])

    # CASE ASSIGNMENTS
    op.create_table(
        "case_assignments",
        sa.Column("case_id", sa.String(20), nullable=False),
        sa.Column("user_email", sa.String(255), nullable=False),
        sa.ForeignKeyConstraint(
            ["case_id"],
            ["cases.case_id"],
            name="case_assignments_case_id_fkey",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_email"],
            ["users.email"],
            name="case_assignments_user_email_fkey",
        ),
        sa.PrimaryKeyConstraint(
            "case_id",
            "user_email",
            name="case_assignments_pkey",
        ),
    )

    # EVIDENCE
    op.create_table(
        "evidence",
        sa.Column("evidence_id", sa.String(40), nullable=False),
        sa.Column("case_id", sa.String(20), nullable=False),
        sa.Column("original_filename", sa.String(255), nullable=False),
        sa.Column("stored_filename", sa.String(255), nullable=False),
        sa.Column("file_path", sa.String(1000), nullable=False),
        sa.Column("file_type", sa.String(100), nullable=False),
        sa.Column("file_size", sa.BigInteger(), nullable=False),
        sa.Column("sha256_hash", sa.String(64), nullable=False),
        sa.Column("uploaded_by", sa.String(255), nullable=False),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("uploaded_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["case_id"],
            ["cases.case_id"],
            name="evidence_case_id_fkey",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["uploaded_by"],
            ["users.email"],
            name="evidence_uploaded_by_fkey",
        ),
        sa.PrimaryKeyConstraint("evidence_id", name="evidence_pkey"),
    )
    op.create_index("ix_evidence_case_id", "evidence", ["case_id"])
    op.create_index("ix_evidence_evidence_id", "evidence", ["evidence_id"])

    # AUDIT LOGS
    # Alembic ops has no create_sequence(); use explicit DDL (P0 fix).
    op.execute(sa.text("CREATE SEQUENCE audit_logs_audit_id_seq"))

    op.create_table(
        "audit_logs",
        sa.Column(
            "audit_id",
            sa.BigInteger(),
            server_default=sa.text(
                "nextval('audit_logs_audit_id_seq'::regclass)"
            ),
            nullable=False,
        ),
        sa.Column("evidence_id", sa.String(40), nullable=True),
        sa.Column("case_id", sa.String(20), nullable=True),
        sa.Column("actor_email", sa.String(255), nullable=True),
        sa.Column("action", sa.String(50), nullable=False),
        sa.Column("details", sa.Text(), nullable=True),
        sa.Column("ip_address", sa.String(45), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["evidence_id"],
            ["evidence.evidence_id"],
            name="audit_logs_evidence_id_fkey",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["case_id"],
            ["cases.case_id"],
            name="audit_logs_case_id_fkey",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["actor_email"],
            ["users.email"],
            name="audit_logs_actor_email_fkey",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("audit_id", name="audit_logs_pkey"),
    )

    op.execute(
        "ALTER SEQUENCE audit_logs_audit_id_seq "
        "OWNED BY audit_logs.audit_id"
    )

    op.create_index("ix_audit_logs_actor_email", "audit_logs", ["actor_email"])
    op.create_index("ix_audit_logs_case_id", "audit_logs", ["case_id"])
    op.create_index("ix_audit_logs_created_at", "audit_logs", ["created_at"])
    op.create_index("ix_audit_logs_evidence_id", "audit_logs", ["evidence_id"])


def downgrade() -> None:
    op.drop_table("audit_logs")
    op.drop_table("evidence")
    op.drop_table("case_assignments")
    op.drop_table("cases")
    op.drop_table("users")
   