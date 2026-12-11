
"""department access approval workflow

Revision ID: 801b90512e78
Revises: 20261206_rbac_foundation
Create Date: 2026-12-06 19:38:31.179113

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '801b90512e78'
down_revision: Union[str, Sequence[str], None] = '20261206_rbac_foundation'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""

    op.create_table(
        'access_requests',
        sa.Column('request_id', sa.String(length=36), nullable=False),
        sa.Column('requester_email', sa.String(length=255), nullable=False),
        sa.Column('permission_id', sa.Integer(), nullable=False),
        sa.Column('scope_type', sa.String(length=20), nullable=False),
        sa.Column('scope_id', sa.String(length=100), nullable=False),
        sa.Column('reason', sa.Text(), nullable=False),
        sa.Column('requested_starts_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('requested_expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('status', sa.String(length=20), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('decided_at', sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "scope_type IN ('case', 'evidence')",
            name='ck_access_requests_scope_type'
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'approved', 'rejected', 'cancelled', 'expired')",
            name='ck_access_requests_status'
        ),
        sa.CheckConstraint(
            'requested_expires_at > requested_starts_at',
            name='ck_access_requests_expiry'
        ),
        sa.ForeignKeyConstraint(
            ['permission_id'],
            ['permissions.permission_id'],
            ondelete='RESTRICT'
        ),
        sa.ForeignKeyConstraint(
            ['requester_email'],
            ['users.email'],
            ondelete='RESTRICT'
        ),
        sa.PrimaryKeyConstraint('request_id')
    )

    op.create_index(
        'ix_access_requests_requester_status',
        'access_requests',
        ['requester_email', 'status'],
        unique=False
    )
    op.create_index(
        'ix_access_requests_scope',
        'access_requests',
        ['scope_type', 'scope_id'],
        unique=False
    )

    op.create_table(
        'department_approval_authorities',
        sa.Column('authority_id', sa.String(length=36), nullable=False),
        sa.Column('department_id', sa.String(length=36), nullable=False),
        sa.Column('user_email', sa.String(length=255), nullable=False),
        sa.Column('resource_type', sa.String(length=20), nullable=False),
        sa.Column('is_active', sa.Boolean(), nullable=False),
        sa.Column('configured_by_email', sa.String(length=255), nullable=False),
        sa.Column('valid_from', sa.DateTime(timezone=True), nullable=False),
        sa.Column('valid_until', sa.DateTime(timezone=True), nullable=True),
        sa.Column('revoked_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "resource_type IN ('case', 'evidence')",
            name='ck_department_approval_authorities_resource_type'
        ),
        sa.ForeignKeyConstraint(
            ['configured_by_email'],
            ['users.email'],
            ondelete='RESTRICT'
        ),
        sa.ForeignKeyConstraint(
            ['department_id'],
            ['departments.department_id'],
            ondelete='RESTRICT'
        ),
        sa.ForeignKeyConstraint(
            ['user_email'],
            ['users.email'],
            ondelete='RESTRICT'
        ),
        sa.PrimaryKeyConstraint('authority_id'),
        sa.UniqueConstraint(
            'department_id',
            'user_email',
            'resource_type',
            name='uq_department_approval_authority_scope'
        )
    )

    op.create_index(
        'ix_department_approval_authorities_lookup',
        'department_approval_authorities',
        ['department_id', 'resource_type', 'is_active'],
        unique=False
    )

    op.create_table(
        'access_request_approvals',
        sa.Column('approval_id', sa.String(length=36), nullable=False),
        sa.Column('request_id', sa.String(length=36), nullable=False),
        sa.Column('department_id', sa.String(length=36), nullable=False),
        sa.Column('decision', sa.String(length=20), nullable=False),
        sa.Column('decided_by_email', sa.String(length=255), nullable=True),
        sa.Column('comments', sa.Text(), nullable=True),
        sa.Column('decided_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "decision IN ('pending', 'approved', 'rejected')",
            name='ck_access_request_approvals_decision'
        ),
        sa.ForeignKeyConstraint(
            ['decided_by_email'],
            ['users.email'],
            ondelete='RESTRICT'
        ),
        sa.ForeignKeyConstraint(
            ['department_id'],
            ['departments.department_id'],
            ondelete='RESTRICT'
        ),
        sa.ForeignKeyConstraint(
            ['request_id'],
            ['access_requests.request_id'],
            ondelete='RESTRICT'
        ),
        sa.PrimaryKeyConstraint('approval_id'),
        sa.UniqueConstraint(
            'request_id',
            'department_id',
            name='uq_access_request_approval_department'
        )
    )

    op.create_index(
        'ix_access_request_approvals_department_decision',
        'access_request_approvals',
        ['department_id', 'decision'],
        unique=False
    )

    op.add_column(
        'temporary_access_grants',
        sa.Column('access_request_id', sa.String(length=36), nullable=True)
    )

    op.create_unique_constraint(
        'uq_temporary_access_grants_access_request',
        'temporary_access_grants',
        ['access_request_id']
    )

    op.create_foreign_key(
        'fk_temporary_access_grants_access_request_id_access_requests',
        'temporary_access_grants',
        'access_requests',
        ['access_request_id'],
        ['request_id'],
        ondelete='RESTRICT'
    )


def downgrade() -> None:
    """Downgrade schema."""

    op.drop_constraint(
        'fk_temporary_access_grants_access_request_id_access_requests',
        'temporary_access_grants',
        type_='foreignkey'
    )

    op.drop_constraint(
        'uq_temporary_access_grants_access_request',
        'temporary_access_grants',
        type_='unique'
    )

    op.drop_column(
        'temporary_access_grants',
        'access_request_id'
    )

    op.drop_index(
        'ix_access_request_approvals_department_decision',
        table_name='access_request_approvals'
    )
    op.drop_table('access_request_approvals')

    op.drop_index(
        'ix_department_approval_authorities_lookup',
        table_name='department_approval_authorities'
    )
    op.drop_table('department_approval_authorities')

    op.drop_index(
        'ix_access_requests_scope',
        table_name='access_requests'
    )
    op.drop_index(
        'ix_access_requests_requester_status',
        table_name='access_requests'
    )
    op.drop_table('access_requests')
