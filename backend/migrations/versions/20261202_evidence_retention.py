"""Prevent implicit evidence deletion and constrain storage references.

Revision ID: 20261202_evidence_retention
Revises: 20261202_storage_refs
Create Date: 2026-12-02
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20261202_evidence_retention"
down_revision: Union[str, None] = "20261202_storage_refs"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_check_constraint(
        "ck_evidence_storage_references_uri",
        "evidence_storage_references",
        "(storage_provider = 'local' AND storage_uri IS NULL) OR "
        "(storage_provider <> 'local' AND storage_uri IS NOT NULL)",
    )
    op.drop_constraint(
        "fk_evidence_case_id_cases",
        "evidence",
        type_="foreignkey",
    )
    op.create_foreign_key(
        "fk_evidence_case_id_cases",
        "evidence",
        "cases",
        ["case_id"],
        ["case_id"],
        ondelete="RESTRICT",
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_evidence_case_id_cases",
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
    op.drop_constraint(
        "ck_evidence_storage_references_uri",
        "evidence_storage_references",
        type_="check",
    )
