"""Add evidence QR, collection metadata, and scan logs.

Revision ID: 20261216_evidence_qr_foundation
Revises: 20261216_department_autonomy
Create Date: 2026-12-16
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20261216_evidence_qr_foundation"
down_revision: Union[str, None] = "20261216_department_autonomy"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "evidence_qr_codes",
        sa.Column("qr_id", sa.String(length=36), nullable=False),
        sa.Column("evidence_id", sa.String(length=40), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("created_by", sa.String(length=255), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "expires_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
        sa.Column(
            "revoked_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
        sa.Column(
            "status",
            sa.String(length=10),
            server_default=sa.text("'Active'"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "length(token_hash) = 64",
            name="ck_evidence_qr_codes_token_hash_length",
        ),
        sa.CheckConstraint(
            "status IN ('Active', 'Revoked', 'Expired')",
            name="ck_evidence_qr_codes_status",
        ),
        sa.CheckConstraint(
            "expires_at IS NULL OR expires_at > created_at",
            name="ck_evidence_qr_codes_expiry",
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.email"],
            name="fk_evidence_qr_codes_created_by_users",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["evidence_id"],
            ["evidence.evidence_id"],
            name="fk_evidence_qr_codes_evidence_id_evidence",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("qr_id"),
        sa.UniqueConstraint(
            "token_hash",
            name="uq_evidence_qr_codes_token_hash",
        ),
    )
    op.create_index(
        "ix_evidence_qr_codes_evidence_id",
        "evidence_qr_codes",
        ["evidence_id"],
    )
    op.create_index(
        "ix_evidence_qr_codes_created_by",
        "evidence_qr_codes",
        ["created_by"],
    )
    op.create_index(
        "ix_evidence_qr_codes_status_expires_at",
        "evidence_qr_codes",
        ["status", "expires_at"],
    )
    op.create_index(
        "uq_evidence_qr_codes_one_active_per_evidence",
        "evidence_qr_codes",
        ["evidence_id"],
        unique=True,
        postgresql_where=sa.text("status = 'Active'"),
        sqlite_where=sa.text("status = 'Active'"),
    )

    op.create_table(
        "evidence_collection_metadata",
        sa.Column("metadata_id", sa.String(length=36), nullable=False),
        sa.Column("evidence_id", sa.String(length=40), nullable=False),
        sa.Column("latitude", sa.Numeric(precision=9, scale=6), nullable=True),
        sa.Column("longitude", sa.Numeric(precision=9, scale=6), nullable=True),
        sa.Column(
            "location_accuracy",
            sa.Numeric(precision=10, scale=3),
            nullable=True,
        ),
        sa.Column("location_description", sa.Text(), nullable=True),
        sa.Column(
            "location_source",
            sa.String(length=10),
            server_default=sa.text("'Other'"),
            nullable=False,
        ),
        sa.Column(
            "collected_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
        sa.Column("created_by", sa.String(length=255), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
        sa.CheckConstraint(
            "latitude IS NULL OR latitude BETWEEN -90 AND 90",
            name="ck_evidence_collection_metadata_latitude",
        ),
        sa.CheckConstraint(
            "longitude IS NULL OR longitude BETWEEN -180 AND 180",
            name="ck_evidence_collection_metadata_longitude",
        ),
        sa.CheckConstraint(
            "(latitude IS NULL AND longitude IS NULL) OR "
            "(latitude IS NOT NULL AND longitude IS NOT NULL)",
            name="ck_evidence_collection_metadata_coordinate_pair",
        ),
        sa.CheckConstraint(
            "location_accuracy IS NULL OR location_accuracy >= 0",
            name="ck_evidence_collection_metadata_accuracy",
        ),
        sa.CheckConstraint(
            "location_source IN ('GPS', 'Manual', 'Other')",
            name="ck_evidence_collection_metadata_location_source",
        ),
        sa.CheckConstraint(
            "location_source <> 'GPS' OR "
            "(latitude IS NOT NULL AND longitude IS NOT NULL)",
            name="ck_evidence_collection_metadata_gps_coordinates",
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.email"],
            name="fk_evidence_collection_metadata_created_by_users",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["evidence_id"],
            ["evidence.evidence_id"],
            name="fk_evidence_collection_metadata_evidence_id_evidence",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("metadata_id"),
        sa.UniqueConstraint(
            "evidence_id",
            name="uq_evidence_collection_metadata_evidence",
        ),
    )

    op.create_table(
        "evidence_qr_scan_logs",
        sa.Column("scan_id", sa.String(length=36), nullable=False),
        sa.Column("qr_id", sa.String(length=36), nullable=True),
        sa.Column("evidence_id", sa.String(length=40), nullable=True),
        sa.Column("scanned_by", sa.String(length=255), nullable=True),
        sa.Column(
            "scanned_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("access_result", sa.String(length=7), nullable=False),
        sa.Column("denial_reason", sa.String(length=64), nullable=True),
        sa.Column("request_context", sa.JSON(), nullable=True),
        sa.CheckConstraint(
            "access_result IN ('Allowed', 'Denied')",
            name="ck_evidence_qr_scan_logs_access_result",
        ),
        sa.CheckConstraint(
            "access_result = 'Denied' OR denial_reason IS NULL",
            name="ck_evidence_qr_scan_logs_denial_reason",
        ),
        sa.ForeignKeyConstraint(
            ["evidence_id"],
            ["evidence.evidence_id"],
            name="fk_evidence_qr_scan_logs_evidence_id_evidence",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["qr_id"],
            ["evidence_qr_codes.qr_id"],
            name="fk_evidence_qr_scan_logs_qr_id_evidence_qr_codes",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["scanned_by"],
            ["users.email"],
            name="fk_evidence_qr_scan_logs_scanned_by_users",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("scan_id"),
    )
    op.create_index(
        "ix_evidence_qr_scan_logs_qr_id",
        "evidence_qr_scan_logs",
        ["qr_id"],
    )
    op.create_index(
        "ix_evidence_qr_scan_logs_evidence_id",
        "evidence_qr_scan_logs",
        ["evidence_id"],
    )
    op.create_index(
        "ix_evidence_qr_scan_logs_scanned_by",
        "evidence_qr_scan_logs",
        ["scanned_by"],
    )
    op.create_index(
        "ix_evidence_qr_scan_logs_scanned_at",
        "evidence_qr_scan_logs",
        ["scanned_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_evidence_qr_scan_logs_scanned_at",
        table_name="evidence_qr_scan_logs",
    )
    op.drop_index(
        "ix_evidence_qr_scan_logs_scanned_by",
        table_name="evidence_qr_scan_logs",
    )
    op.drop_index(
        "ix_evidence_qr_scan_logs_evidence_id",
        table_name="evidence_qr_scan_logs",
    )
    op.drop_index(
        "ix_evidence_qr_scan_logs_qr_id",
        table_name="evidence_qr_scan_logs",
    )
    op.drop_table("evidence_qr_scan_logs")

    op.drop_table("evidence_collection_metadata")

    op.drop_index(
        "uq_evidence_qr_codes_one_active_per_evidence",
        table_name="evidence_qr_codes",
    )
    op.drop_index(
        "ix_evidence_qr_codes_status_expires_at",
        table_name="evidence_qr_codes",
    )
    op.drop_index(
        "ix_evidence_qr_codes_created_by",
        table_name="evidence_qr_codes",
    )
    op.drop_index(
        "ix_evidence_qr_codes_evidence_id",
        table_name="evidence_qr_codes",
    )
    op.drop_table("evidence_qr_codes")
