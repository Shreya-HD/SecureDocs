
"""Add evidence version history.

Revision ID: 05c3dc780876
Revises: 20261207_registration_requests
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "05c3dc780876"
down_revision: Union[str, Sequence[str], None] = (
    "20261207_registration_requests"
)
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create evidence version history and preserve existing evidence."""

    op.create_table(
        "evidence_versions",

        sa.Column("version_id", sa.String(length=36), nullable=False),
        sa.Column("evidence_id", sa.String(length=40), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),

        sa.Column("original_filename", sa.String(length=255), nullable=False),
        sa.Column("stored_filename", sa.String(length=255), nullable=False),

        sa.Column("storage_provider", sa.String(length=32), nullable=False),
        sa.Column("storage_key", sa.String(length=512), nullable=False),
        sa.Column("storage_uri", sa.Text(), nullable=True),
        sa.Column("legacy_path", sa.Text(), nullable=True),

        sa.Column("file_type", sa.String(length=100), nullable=False),
        sa.Column("file_size", sa.BigInteger(), nullable=False),
        sa.Column("sha256_hash", sa.String(length=64), nullable=False),

        sa.Column("uploaded_by", sa.String(length=255), nullable=False),
        sa.Column("change_description", sa.Text(), nullable=True),

        sa.Column(
            "uploaded_at",
            sa.DateTime(timezone=True),
            nullable=False,
        ),

        sa.CheckConstraint(
            "version_number > 0",
            name="ck_evidence_versions_version_number",
        ),

        sa.CheckConstraint(
            "file_size > 0",
            name="ck_evidence_versions_file_size",
        ),

        sa.CheckConstraint(
            "storage_provider IN "
            "('local', 's3', 'gcs', 'azure_blob', 'object')",
            name="ck_evidence_versions_provider",
        ),

        sa.CheckConstraint(
            "length(trim(storage_key)) > 0",
            name="ck_evidence_versions_storage_key",
        ),

        sa.CheckConstraint(
            "(storage_provider = 'local' AND storage_uri IS NULL) OR "
            "(storage_provider <> 'local' AND storage_uri IS NOT NULL)",
            name="ck_evidence_versions_storage_uri",
        ),

        sa.ForeignKeyConstraint(
            ["evidence_id"],
            ["evidence.evidence_id"],
            ondelete="RESTRICT",
        ),

        sa.ForeignKeyConstraint(
            ["uploaded_by"],
            ["users.email"],
            ondelete="RESTRICT",
        ),

        sa.PrimaryKeyConstraint("version_id"),

        sa.UniqueConstraint(
            "evidence_id",
            "version_number",
            name="uq_evidence_versions_evidence_version",
        ),
    )

    op.create_index(
        "ix_evidence_versions_evidence_id",
        "evidence_versions",
        ["evidence_id"],
        unique=False,
    )

    # Preserve every existing evidence record as its initial version.
    # Reuse existing encrypted storage references; do not copy or
    # modify the underlying evidence files.

    op.execute(
        sa.text("""
            INSERT INTO evidence_versions (
                version_id,
                evidence_id,
                version_number,
                original_filename,
                stored_filename,
                storage_provider,
                storage_key,
                storage_uri,
                legacy_path,
                file_type,
                file_size,
                sha256_hash,
                uploaded_by,
                change_description,
                uploaded_at
            )
            SELECT
                gen_random_uuid()::text,
                e.evidence_id,
                1,
                e.original_filename,
                e.stored_filename,
                sr.storage_provider,
                sr.storage_key,
                sr.storage_uri,
                sr.legacy_path,
                e.file_type,
                e.file_size,
                e.sha256_hash,
                e.uploaded_by,
                'Initial version preserved during version-history migration',
                e.uploaded_at
            FROM evidence AS e
            INNER JOIN evidence_storage_references AS sr
                ON sr.evidence_id = e.evidence_id
            ORDER BY e.evidence_id
        """)
    )


def downgrade() -> None:
    """Remove version history table."""

    op.drop_index(
        "ix_evidence_versions_evidence_id",
        table_name="evidence_versions",
    )

    op.drop_table("evidence_versions")
