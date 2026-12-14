"""Add session token versions and authentication rate-limit events.

Revision ID: 20261214_auth_security
Revises: 20261214_retention_controls
Create Date: 2026-12-14
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20261214_auth_security"
down_revision: Union[str, None] = "20261214_retention_controls"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column(
            "token_version",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),
    )
    op.alter_column("users", "token_version", server_default=None)

    op.create_table(
        "auth_rate_limit_events",
        sa.Column("event_id", sa.String(length=36), nullable=False),
        sa.Column("operation", sa.String(length=40), nullable=False),
        sa.Column("bucket_hash", sa.String(length=64), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "is_lockout",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
        sa.PrimaryKeyConstraint("event_id"),
    )
    op.alter_column(
        "auth_rate_limit_events",
        "is_lockout",
        server_default=None,
    )
    op.create_index(
        "ix_auth_rate_limit_operation_bucket_time",
        "auth_rate_limit_events",
        ["operation", "bucket_hash", "occurred_at"],
    )
    op.create_index(
        "ix_auth_rate_limit_occurred_at",
        "auth_rate_limit_events",
        ["occurred_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_auth_rate_limit_occurred_at",
        table_name="auth_rate_limit_events",
    )
    op.drop_index(
        "ix_auth_rate_limit_operation_bucket_time",
        table_name="auth_rate_limit_events",
    )
    op.drop_table("auth_rate_limit_events")
    op.drop_column("users", "token_version")
