"""Grant department heads scoped user-lifecycle permissions.

Revision ID: 20261216_department_autonomy
Revises: 20261215_document_signatures
Create Date: 2026-12-16
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20261216_department_autonomy"
down_revision: Union[str, None] = "20261215_document_signatures"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


DEPARTMENT_HEAD_PERMISSIONS = (
    "users.create",
    "users.update",
    "users.assign_roles",
    "users.deactivate",
)


def upgrade() -> None:
    connection = op.get_bind()
    connection.execute(
        sa.text(
            "INSERT INTO role_permissions (role_id, permission_id) "
            "SELECT roles.role_id, permissions.permission_id "
            "FROM roles CROSS JOIN permissions "
            "WHERE roles.slug = 'department_head' "
            "AND permissions.permission_key IN :permission_keys "
            "ON CONFLICT DO NOTHING"
        ).bindparams(
            sa.bindparam("permission_keys", expanding=True)
        ),
        {"permission_keys": DEPARTMENT_HEAD_PERMISSIONS},
    )


def downgrade() -> None:
    connection = op.get_bind()
    connection.execute(
        sa.text(
            "DELETE FROM role_permissions "
            "WHERE role_id = (SELECT role_id FROM roles "
            "WHERE slug = 'department_head') "
            "AND permission_id IN (SELECT permission_id FROM permissions "
            "WHERE permission_key IN :permission_keys)"
        ).bindparams(
            sa.bindparam("permission_keys", expanding=True)
        ),
        {"permission_keys": DEPARTMENT_HEAD_PERMISSIONS},
    )
