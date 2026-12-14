"""Add registration employee details and login OTP purpose.

Revision ID: 20261214_employee_login_otp
Revises: 20261214_auth_security
Create Date: 2026-12-14
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20261214_employee_login_otp"
down_revision: Union[str, None] = "20261214_auth_security"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("employee_id", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "registration_requests",
        sa.Column("employee_id", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "registration_requests",
        sa.Column("proof_reference", sa.String(length=500), nullable=True),
    )
    op.drop_constraint(
        "ck_email_verification_purpose",
        "email_verification_codes",
        type_="check",
    )
    op.create_check_constraint(
        "ck_email_verification_purpose",
        "email_verification_codes",
        "purpose IN ('registration', 'password_reset', 'login')",
    )


def downgrade() -> None:
    op.execute(
        sa.text(
            "DELETE FROM email_verification_codes WHERE purpose = 'login'"
        )
    )
    op.drop_constraint(
        "ck_email_verification_purpose",
        "email_verification_codes",
        type_="check",
    )
    op.create_check_constraint(
        "ck_email_verification_purpose",
        "email_verification_codes",
        "purpose IN ('registration', 'password_reset')",
    )
    op.drop_column("registration_requests", "proof_reference")
    op.drop_column("registration_requests", "employee_id")
    op.drop_column("users", "employee_id")
