
"""Add user registration approval requests.

Revision ID: 20261207_registration_requests
Revises: 801b90512e78
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20261207_registration_requests"
down_revision: Union[str, Sequence[str], None] = "801b90512e78"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create registration requests table."""

    op.create_table(
        "registration_requests",

        sa.Column("request_id", sa.String(length=36), nullable=False),

        sa.Column("user_email", sa.String(length=255), nullable=False),

        sa.Column("requested_role_id", sa.Integer(), nullable=False),

        sa.Column(
            "requested_department_id",
            sa.String(length=36),
            nullable=False,
        ),

        sa.Column(
            "status",
            sa.String(length=20),
            nullable=False,
        ),

        sa.Column(
            "reviewed_by_email",
            sa.String(length=255),
            nullable=True,
        ),

        sa.Column("review_comments", sa.Text(), nullable=True),

        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
        ),

        sa.Column(
            "reviewed_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),

        sa.CheckConstraint(
            "status IN ('pending', 'approved', 'rejected')",
            name="ck_registration_requests_status",
        ),

        sa.ForeignKeyConstraint(
            ["user_email"],
            ["users.email"],
            ondelete="RESTRICT",
        ),

        sa.ForeignKeyConstraint(
            ["requested_role_id"],
            ["roles.role_id"],
            ondelete="RESTRICT",
        ),

        sa.ForeignKeyConstraint(
            ["requested_department_id"],
            ["departments.department_id"],
            ondelete="RESTRICT",
        ),

        sa.ForeignKeyConstraint(
            ["reviewed_by_email"],
            ["users.email"],
            ondelete="SET NULL",
        ),

        sa.PrimaryKeyConstraint("request_id"),
    )

    op.create_index(
        "ix_registration_requests_status_created",
        "registration_requests",
        ["status", "created_at"],
        unique=False,
    )

    op.create_index(
        "ix_registration_requests_user_status",
        "registration_requests",
        ["user_email", "status"],
        unique=False,
    )


def downgrade() -> None:
    """Remove only the registration requests table."""

    op.drop_index(
        "ix_registration_requests_user_status",
        table_name="registration_requests",
    )

    op.drop_index(
        "ix_registration_requests_status_created",
        table_name="registration_requests",
    )

    op.drop_table("registration_requests")
