"""Separate evidence metadata from storage references.

Revision ID: 20261202_storage_refs
Revises:
Create Date: 2026-12-02
"""
from pathlib import Path
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20261202_storage_refs"
down_revision: Union[str, None] = "4f5a1af99310"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "evidence_storage_references",
        sa.Column("evidence_id", sa.String(length=40), nullable=False),
        sa.Column("storage_provider", sa.String(length=32), nullable=False),
        sa.Column("storage_key", sa.String(length=512), nullable=False),
        sa.Column("storage_uri", sa.Text(), nullable=True),
        sa.Column("legacy_path", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "storage_provider IN ('local', 's3', 'gcs', 'azure_blob', 'object')",
            name="ck_evidence_storage_references_provider",
        ),
        sa.CheckConstraint(
            "length(trim(storage_key)) > 0",
            name="ck_evidence_storage_references_key",
        ),
        sa.ForeignKeyConstraint(
            ["evidence_id"],
            ["evidence.evidence_id"],
            name="fk_evidence_storage_references_evidence_id",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint(
            "evidence_id",
            name="pk_evidence_storage_references",
        ),
        sa.UniqueConstraint(
            "storage_provider",
            "storage_key",
            name="uq_evidence_storage_references_provider_key",
        ),
    )
    op.create_index(
        "ix_evidence_storage_references_provider",
        "evidence_storage_references",
        ["storage_provider"],
        unique=False,
    )

    op.execute(
        sa.text(
            """
            INSERT INTO evidence_storage_references
                (evidence_id, storage_provider, storage_key, storage_uri,
                 legacy_path, created_at)
            SELECT evidence_id, 'local', stored_filename, NULL, file_path,
                   CURRENT_TIMESTAMP
            FROM evidence
            """
        )
    )

    op.alter_column(
        "evidence",
        "file_path",
        existing_type=sa.String(length=1000),
        nullable=True,
    )
    op.drop_constraint(
        "evidence_case_id_fkey",
        "evidence",
        type_="foreignkey",
    )
    op.create_foreign_key(
        "fk_evidence_case_id_cases",
        "evidence",
        "cases",
        ["case_id"],
        ["case_id"],
        ondelete="CASCADE",
    )


def downgrade() -> None:
    connection = op.get_bind()
    references = connection.execute(
        sa.text(
            """
            SELECT evidence_id, storage_provider, storage_key, legacy_path,
                   storage_uri
            FROM evidence_storage_references
            """
        )
    ).mappings()
    storage_root = Path(__file__).resolve().parents[2] / "evidence_storage"

    for reference in references:
        if reference["storage_provider"] != "local":
            raise RuntimeError(
                "Cannot downgrade while non-local evidence storage references exist"
            )
        legacy_path = reference["legacy_path"]
        if not legacy_path:
            legacy_path = str(storage_root / reference["storage_key"])
        connection.execute(
            sa.text("UPDATE evidence SET file_path = :path WHERE evidence_id = :id"),
            {"path": legacy_path, "id": reference["evidence_id"]},
        )

    op.drop_index(
        "ix_evidence_storage_references_provider",
        table_name="evidence_storage_references",
    )
    op.drop_table("evidence_storage_references")
    op.drop_constraint("fk_evidence_case_id_cases", "evidence", type_="foreignkey")
    op.create_foreign_key(
        "evidence_case_id_fkey",
        "evidence",
        "cases",
        ["case_id"],
        ["case_id"],
        ondelete="RESTRICT",
    )
    op.alter_column(
        "evidence",
        "file_path",
        existing_type=sa.String(length=1000),
        nullable=False,
    )
