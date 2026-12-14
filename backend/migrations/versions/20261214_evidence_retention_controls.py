"""Add evidence retention controls and scoped permissions.

Revision ID: 20261214_retention_controls
Revises: c65ccfe60e8f
Create Date: 2026-12-14
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20261214_retention_controls"
down_revision: Union[str, None] = "c65ccfe60e8f"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "evidence",
        sa.Column("retention_until", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "evidence",
        sa.Column(
            "legal_hold",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )
    op.alter_column("evidence", "legal_hold", server_default=None)

    connection = op.get_bind()
    connection.execute(
        sa.text(
            "INSERT INTO permissions "
            "(permission_id, permission_key, resource, action, description) "
            "VALUES (35, 'evidence.manage_retention', 'evidence', "
            "'manage_retention', 'Manage evidence retention and legal holds')"
        )
    )
    connection.execute(
        sa.text(
            "INSERT INTO role_permissions (role_id, permission_id) "
            "SELECT roles.role_id, permissions.permission_id "
            "FROM roles CROSS JOIN permissions "
            "WHERE roles.slug IN ('super_administrator', "
            "'data_protection_officer') "
            "AND permissions.permission_key = 'evidence.manage_retention'"
        )
    )
    connection.execute(
        sa.text(
            "INSERT INTO role_permissions (role_id, permission_id) "
            "SELECT roles.role_id, permissions.permission_id "
            "FROM roles CROSS JOIN permissions "
            "WHERE roles.slug = 'data_protection_officer' "
            "AND permissions.permission_key = 'evidence.view'"
        )
    )


def downgrade() -> None:
    connection = op.get_bind()
    connection.execute(
        sa.text(
            "DELETE FROM role_permissions WHERE permission_id IN "
            "(SELECT permission_id FROM permissions "
            "WHERE permission_key = 'evidence.manage_retention')"
        )
    )
    connection.execute(
        sa.text(
            "DELETE FROM role_permissions "
            "WHERE role_id = (SELECT role_id FROM roles "
            "WHERE slug = 'data_protection_officer') "
            "AND permission_id = (SELECT permission_id FROM permissions "
            "WHERE permission_key = 'evidence.view')"
        )
    )
    connection.execute(
        sa.text(
            "DELETE FROM permissions "
            "WHERE permission_key = 'evidence.manage_retention'"
        )
    )
    op.drop_column("evidence", "legal_hold")
    op.drop_column("evidence", "retention_until")
