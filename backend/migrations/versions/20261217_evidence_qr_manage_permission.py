"""Add dedicated evidence QR lifecycle management permission.

Revision ID: 20261217_evidence_qr_manage_permission
Revises: 20261216_evidence_qr_foundation
Create Date: 2026-12-17
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20261217_evidence_qr_manage_permission"
down_revision: Union[str, None] = "20261216_evidence_qr_foundation"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


QR_MANAGE_ROLE_SLUGS = (
    "super_administrator",
    "senior_investigation_officer",
    "evidence_custodian",
    "forensic_examiner",
    "digital_forensic_analyst",
    "incident_response_officer",
    "evidence_review_officer",
)


def upgrade() -> None:
    connection = op.get_bind()
    connection.execute(
        sa.text(
            "INSERT INTO permissions "
            "(permission_key, resource, action, description) "
            "VALUES ("
            "'evidence.qr.manage', "
            "'evidence', "
            "'qr_manage', "
            "'Generate, regenerate, revoke and view evidence QR lifecycle "
            "status.'"
            ") "
            "ON CONFLICT (permission_key) DO UPDATE "
            "SET resource = EXCLUDED.resource, "
            "action = EXCLUDED.action, "
            "description = EXCLUDED.description"
        )
    )

    role_literals = ", ".join(
        "'" + role_slug.replace("'", "''") + "'"
        for role_slug in QR_MANAGE_ROLE_SLUGS
    )
    connection.execute(
        sa.text(
            "INSERT INTO role_permissions (role_id, permission_id) "
            "SELECT roles.role_id, permissions.permission_id "
            "FROM roles CROSS JOIN permissions "
            f"WHERE roles.slug IN ({role_literals}) "
            "AND permissions.permission_key = 'evidence.qr.manage' "
            "ON CONFLICT DO NOTHING"
        )
    )


def downgrade() -> None:
    connection = op.get_bind()
    connection.execute(
        sa.text(
            "DELETE FROM role_permissions "
            "WHERE permission_id = ("
            "SELECT permission_id FROM permissions "
            "WHERE permission_key = 'evidence.qr.manage'"
            ")"
        )
    )
    connection.execute(
        sa.text(
            "DELETE FROM permissions "
            "WHERE permission_key = 'evidence.qr.manage'"
        )
    )
