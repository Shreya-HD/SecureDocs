
"""Create the 18-role RBAC, department, and temporary access foundation.

Revision ID: 20261206_rbac_foundation
Revises: 20261202_evidence_retention
Create Date: 2026-12-06
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20261206_rbac_foundation"
down_revision: Union[str, None] = "20261202_evidence_retention"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


ROLES = [
    (1, "super_administrator", "Super Administrator", "Highest-level platform governance and emergency administration."),
    (2, "system_administrator", "System Administrator", "Technical system, account, role, and configuration administration."),
    (3, "department_head", "Department Head", "Department-scoped operational oversight."),
    (4, "investigation_officer", "Investigation Officer", "Creates and manages assigned investigations."),
    (5, "senior_investigation_officer", "Senior Investigation Officer", "Supervises investigations and authorized case assignments."),
    (6, "evidence_collection_officer", "Evidence Collection Officer", "Collects and registers evidence for authorized cases."),
    (7, "evidence_custodian", "Evidence Custodian", "Maintains evidence custody and controlled transfers."),
    (8, "forensic_examiner", "Forensic Examiner", "Examines evidence and records forensic findings."),
    (9, "digital_forensic_analyst", "Digital Forensic Analyst", "Performs digital forensic analysis on authorized evidence."),
    (10, "cybercrime_analyst", "Cybercrime Analyst", "Analyzes cybercrime-related cases and evidence within assigned scope."),
    (11, "incident_response_officer", "Incident Response Officer", "Coordinates incident response and evidence preservation."),
    (12, "prosecutor_legal_officer", "Prosecutor / Legal Officer", "Reviews authorized case materials for prosecution."),
    (13, "legal_advisor", "Legal Advisor", "Provides legal review of authorized case records."),
    (14, "judge_judicial_reviewer", "Judge / Judicial Reviewer", "Read-only judicial review of specifically authorized matters."),
    (15, "external_auditor", "External Auditor", "Independent, scoped audit and compliance review."),
    (16, "data_protection_officer", "Data Protection Officer", "Privacy, retention, and data-protection oversight."),
    (17, "evidence_review_officer", "Evidence Review Officer", "Reviews evidence submissions and integrity records."),
    (18, "read_only_viewer", "Read-Only Viewer", "Read-only access to specifically authorized records."),
]


PERMISSIONS = [
    (1, "dashboard.view", "dashboard", "view", "View dashboard information."),
    (2, "cases.create", "cases", "create", "Create investigation cases."),
    (3, "cases.view", "cases", "view", "View cases within authorized scope."),
    (4, "cases.update", "cases", "update", "Update cases within authorized scope."),
    (5, "cases.assign", "cases", "assign", "Assign personnel to cases."),
    (6, "cases.close", "cases", "close", "Close investigation cases."),
    (7, "evidence.upload", "evidence", "upload", "Register and upload evidence."),
    (8, "evidence.view", "evidence", "view", "View evidence metadata and content within authorized scope."),
    (9, "evidence.download", "evidence", "download", "Download authorized evidence."),
    (10, "evidence.verify", "evidence", "verify", "Run evidence integrity verification."),
    (11, "evidence.transfer", "evidence", "transfer", "Record and authorize evidence transfers."),
    (12, "evidence.review", "evidence", "review", "Review evidence submissions."),
    (13, "custody.view", "custody", "view", "View chain-of-custody history within authorized scope."),
    (14, "custody.create", "custody", "create", "Record chain-of-custody events."),
    (15, "audit.view", "audit", "view", "View audit records within authorized scope."),
    (16, "users.view", "users", "view", "View user accounts."),
    (17, "users.create", "users", "create", "Create user accounts."),
    (18, "users.update", "users", "update", "Update user account details."),
    (19, "users.deactivate", "users", "deactivate", "Activate or deactivate user accounts."),
    (20, "users.assign_roles", "users", "assign_roles", "Assign or revoke user roles."),
    (21, "roles.view", "roles", "view", "View roles and permission definitions."),
    (22, "roles.manage", "roles", "manage", "Manage role-permission mappings."),
    (23, "departments.view", "departments", "view", "View department information."),
    (24, "departments.manage", "departments", "manage", "Manage departments and memberships."),
    (25, "access_requests.create", "access_requests", "create", "Submit a scoped access request."),
    (26, "access_requests.review", "access_requests", "review", "Review access requests."),
    (27, "reports.view", "reports", "view", "View reports within authorized scope."),
    (28, "reports.create", "reports", "create", "Generate reports within authorized scope."),
    (29, "forensic_reports.create", "forensic_reports", "create", "Create forensic examination reports."),
    (30, "forensic_reports.review", "forensic_reports", "review", "Review forensic examination reports."),
    (31, "settings.view", "settings", "view", "View personal settings."),
    (32, "settings.manage", "settings", "manage", "Manage permitted personal settings."),
    (33, "security.manage", "security", "manage", "Manage platform security configuration."),
    (34, "data_protection.manage", "data_protection", "manage", "Manage privacy and data-protection controls."),
    (35, "evidence.qr.manage", "evidence", "qr_manage", "Generate, regenerate, revoke and view evidence QR lifecycle status."),
]


ROLE_PERMISSION_KEYS = {
    "super_administrator": [p[1] for p in PERMISSIONS],

    "system_administrator": [
        "dashboard.view", "users.view", "users.create", "users.update",
        "users.deactivate", "users.assign_roles", "roles.view", "roles.manage",
        "departments.view", "departments.manage", "settings.view",
        "settings.manage", "security.manage", "audit.view",
    ],

    "department_head": [
        "dashboard.view", "cases.create", "cases.view", "cases.update",
        "cases.assign", "cases.close", "evidence.view", "custody.view",
        "reports.view", "reports.create", "users.view", "departments.view",
        "access_requests.review",
    ],

    "investigation_officer": [
        "dashboard.view", "cases.create", "cases.view", "cases.update",
        "evidence.upload", "evidence.view", "evidence.download",
        "custody.view", "custody.create", "access_requests.create",
        "reports.view", "reports.create", "settings.view", "settings.manage",
    ],

    "senior_investigation_officer": [
        "dashboard.view", "cases.create", "cases.view", "cases.update",
        "cases.assign", "cases.close", "evidence.upload", "evidence.view",
        "evidence.download", "evidence.verify", "custody.view", "custody.create",
        "access_requests.create", "access_requests.review", "reports.view",
        "reports.create", "settings.view", "settings.manage", "evidence.qr.manage",
    ],

    "evidence_collection_officer": [
        "dashboard.view", "cases.view", "evidence.upload", "evidence.view",
        "custody.view", "custody.create", "access_requests.create", "settings.view",
    ],

    "evidence_custodian": [
        "dashboard.view", "cases.view", "evidence.view", "evidence.download",
        "evidence.verify", "evidence.transfer", "custody.view", "custody.create",
        "access_requests.create", "reports.view", "settings.view", "evidence.qr.manage",
    ],

    "forensic_examiner": [
        "dashboard.view", "cases.view", "evidence.view", "evidence.download",
        "evidence.verify", "custody.view", "custody.create",
        "forensic_reports.create", "reports.view", "settings.view", "evidence.qr.manage",
    ],

    "digital_forensic_analyst": [
        "dashboard.view", "cases.view", "evidence.view", "evidence.download",
        "evidence.verify", "custody.view", "custody.create",
        "forensic_reports.create", "reports.view", "settings.view", "evidence.qr.manage",
    ],

    "cybercrime_analyst": [
        "dashboard.view", "cases.view", "evidence.view", "evidence.download",
        "evidence.verify", "custody.view", "reports.view", "reports.create",
        "settings.view",
    ],

    "incident_response_officer": [
        "dashboard.view", "cases.create", "cases.view", "cases.update",
        "evidence.upload", "evidence.view", "evidence.download",
        "evidence.verify", "custody.view", "custody.create",
        "access_requests.create", "reports.view", "settings.view", "evidence.qr.manage",
    ],

    "prosecutor_legal_officer": [
        "dashboard.view", "cases.view", "evidence.view", "evidence.download",
        "custody.view", "reports.view", "forensic_reports.review",
        "access_requests.create", "settings.view",
    ],

    "legal_advisor": [
        "dashboard.view", "cases.view", "evidence.view", "custody.view",
        "reports.view", "forensic_reports.review", "access_requests.create",
        "settings.view",
    ],

    "judge_judicial_reviewer": [
        "dashboard.view", "cases.view", "evidence.view", "custody.view",
        "reports.view", "forensic_reports.review", "settings.view",
    ],

    "external_auditor": [
        "dashboard.view", "audit.view", "cases.view", "evidence.view",
        "custody.view", "reports.view", "settings.view",
    ],

    "data_protection_officer": [
        "dashboard.view", "audit.view", "users.view", "cases.view",
        "reports.view", "data_protection.manage", "settings.view",
    ],

    "evidence_review_officer": [
        "dashboard.view", "cases.view", "evidence.view", "evidence.download",
        "evidence.verify", "evidence.review", "custody.view", "custody.create",
        "forensic_reports.review", "reports.view", "settings.view", "evidence.qr.manage",
    ],

    "read_only_viewer": [
        "dashboard.view", "cases.view", "evidence.view", "custody.view",
        "reports.view", "settings.view",
    ],
}


def upgrade() -> None:

    # -------------------------------------------------
    # 1. CREATE ROLES TABLE
    # -------------------------------------------------

    op.create_table(
        "roles",
        sa.Column("role_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("slug", sa.String(80), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("is_system", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("role_id", name="pk_roles"),
        sa.UniqueConstraint("slug", name="uq_roles_slug"),
        sa.UniqueConstraint("name", name="uq_roles_name"),
    )

    # -------------------------------------------------
    # 2. CREATE PERMISSIONS TABLE
    # -------------------------------------------------

    op.create_table(
        "permissions",
        sa.Column("permission_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("permission_key", sa.String(120), nullable=False),
        sa.Column("resource", sa.String(80), nullable=False),
        sa.Column("action", sa.String(80), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("permission_id", name="pk_permissions"),
        sa.UniqueConstraint("permission_key", name="uq_permissions_permission_key"),
    )

    op.create_index(
        "ix_permissions_resource",
        "permissions",
        ["resource"],
        unique=False,
    )

    # -------------------------------------------------
    # 3. ROLE PERMISSIONS
    # -------------------------------------------------

    op.create_table(
        "role_permissions",
        sa.Column("role_id", sa.Integer(), nullable=False),
        sa.Column("permission_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(
            ["role_id"], ["roles.role_id"],
            ondelete="CASCADE",
            name="fk_role_permissions_role_id_roles",
        ),
        sa.ForeignKeyConstraint(
            ["permission_id"], ["permissions.permission_id"],
            ondelete="CASCADE",
            name="fk_role_permissions_permission_id_permissions",
        ),
        sa.PrimaryKeyConstraint("role_id", "permission_id", name="pk_role_permissions"),
    )

    # -------------------------------------------------
    # 4. USER ROLES
    # -------------------------------------------------

    op.create_table(
        "user_roles",
        sa.Column("user_email", sa.String(255), nullable=False),
        sa.Column("role_id", sa.Integer(), nullable=False),
        sa.Column("assigned_by_email", sa.String(255), nullable=True),
        sa.Column("assigned_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_email"], ["users.email"],
            ondelete="CASCADE",
            name="fk_user_roles_user_email_users",
        ),
        sa.ForeignKeyConstraint(
            ["role_id"], ["roles.role_id"],
            ondelete="RESTRICT",
            name="fk_user_roles_role_id_roles",
        ),
        sa.ForeignKeyConstraint(
            ["assigned_by_email"], ["users.email"],
            ondelete="SET NULL",
            name="fk_user_roles_assigned_by_email_users",
        ),
        sa.PrimaryKeyConstraint("user_email", "role_id", name="pk_user_roles"),
    )

    # -------------------------------------------------
    # 5. DEPARTMENTS
    # -------------------------------------------------

    op.create_table(
        "departments",
        sa.Column("department_id", sa.String(36), nullable=False),
        sa.Column("name", sa.String(150), nullable=False),
        sa.Column("code", sa.String(40), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("department_id", name="pk_departments"),
        sa.UniqueConstraint("name", name="uq_departments_name"),
        sa.UniqueConstraint("code", name="uq_departments_code"),
    )

    # -------------------------------------------------
    # 6. USER DEPARTMENTS
    # -------------------------------------------------

    op.create_table(
        "user_departments",
        sa.Column("user_email", sa.String(255), nullable=False),
        sa.Column("department_id", sa.String(36), nullable=False),
        sa.Column("is_primary", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("assigned_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_email"], ["users.email"],
            ondelete="CASCADE",
            name="fk_user_departments_user_email_users",
        ),
        sa.ForeignKeyConstraint(
            ["department_id"], ["departments.department_id"],
            ondelete="CASCADE",
            name="fk_user_departments_department_id_departments",
        ),
        sa.PrimaryKeyConstraint("user_email", "department_id", name="pk_user_departments"),
    )

    # -------------------------------------------------
    # 7. TEMPORARY ACCESS GRANTS
    # -------------------------------------------------

    op.create_table(
        "temporary_access_grants",
        sa.Column("grant_id", sa.String(36), nullable=False),
        sa.Column("user_email", sa.String(255), nullable=False),
        sa.Column("granted_by_email", sa.String(255), nullable=False),
        sa.Column("permission_id", sa.Integer(), nullable=False),
        sa.Column("scope_type", sa.String(20), nullable=False),
        sa.Column("scope_id", sa.String(100), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(
            "scope_type IN ('case', 'evidence', 'department')",
            name="ck_temporary_access_grants_scope_type",
        ),
        sa.CheckConstraint(
            "length(trim(scope_id)) > 0",
            name="ck_temporary_access_grants_scope_id",
        ),
        sa.CheckConstraint(
            "expires_at > starts_at",
            name="ck_temporary_access_grants_expiry",
        ),
        sa.ForeignKeyConstraint(
            ["user_email"], ["users.email"],
            ondelete="CASCADE",
            name="fk_temporary_access_grants_user_email_users",
        ),
        sa.ForeignKeyConstraint(
            ["granted_by_email"], ["users.email"],
            ondelete="RESTRICT",
            name="fk_temporary_access_grants_granted_by_email_users",
        ),
        sa.ForeignKeyConstraint(
            ["permission_id"], ["permissions.permission_id"],
            ondelete="RESTRICT",
            name="fk_temporary_access_grants_permission_id_permissions",
        ),
        sa.PrimaryKeyConstraint("grant_id", name="pk_temporary_access_grants"),
    )

    op.create_index(
        "ix_temporary_access_grants_user_email",
        "temporary_access_grants",
        ["user_email"],
        unique=False,
    )

    op.create_index(
        "ix_temporary_access_grants_expires_at",
        "temporary_access_grants",
        ["expires_at"],
        unique=False,
    )

    # -------------------------------------------------
    # 8. ADD OPTIONAL DEPARTMENT TO EXISTING CASES
    # -------------------------------------------------

    op.add_column(
        "cases",
        sa.Column("department_id", sa.String(36), nullable=True),
    )

    op.create_foreign_key(
        "fk_cases_department_id_departments",
        "cases",
        "departments",
        ["department_id"],
        ["department_id"],
        ondelete="SET NULL",
    )

    op.create_index(
        "ix_cases_department_id",
        "cases",
        ["department_id"],
        unique=False,
    )

    # -------------------------------------------------
    # 9. VALIDATE EXISTING LEGACY USER ROLES
    # -------------------------------------------------

    # PostgreSQL performs this check in both online and offline SQL mode.
    # Unknown roles stop the migration instead of receiving incorrect access.

    op.execute(sa.text("""
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1
                FROM users
                WHERE role IS NULL
                   OR lower(role) NOT IN (
                       'administrator',
                       'auditor',
                       'investigator',
                       'authorized_officer',
                       'viewer'
                   )
            ) THEN
                RAISE EXCEPTION
                    'Unknown legacy user roles found. RBAC migration stopped.';
            END IF;
        END $$;
    """))

    # -------------------------------------------------
    # 10. INSERT ALL 18 ROLES
    # -------------------------------------------------

    roles_table = sa.table(
        "roles",
        sa.column("role_id", sa.Integer),
        sa.column("slug", sa.String),
        sa.column("name", sa.String),
        sa.column("description", sa.Text),
        sa.column("is_system", sa.Boolean),
        sa.column("is_active", sa.Boolean),
    )

    op.bulk_insert(
        roles_table,
        [
            {
                "role_id": rid,
                "slug": slug,
                "name": name,
                "description": desc,
                "is_system": True,
                "is_active": True,
            }
            for rid, slug, name, desc in ROLES
        ],
    )

    # -------------------------------------------------
    # 11. INSERT ALL 34 PERMISSIONS
    # -------------------------------------------------

    permissions_table = sa.table(
        "permissions",
        sa.column("permission_id", sa.Integer),
        sa.column("permission_key", sa.String),
        sa.column("resource", sa.String),
        sa.column("action", sa.String),
        sa.column("description", sa.Text),
    )

    op.bulk_insert(
        permissions_table,
        [
            {
                "permission_id": pid,
                "permission_key": key,
                "resource": resource,
                "action": action,
                "description": desc,
            }
            for pid, key, resource, action, desc in PERMISSIONS
        ],
    )

    # -------------------------------------------------
    # 12. INSERT ROLE-PERMISSION MAPPINGS
    # -------------------------------------------------

    permission_ids = {
        key: pid
        for pid, key, _, _, _ in PERMISSIONS
    }

    role_permission_rows = []

    for role_id, slug, _, _ in ROLES:
        for permission_key in ROLE_PERMISSION_KEYS[slug]:
            role_permission_rows.append({
                "role_id": role_id,
                "permission_id": permission_ids[permission_key],
            })

    role_permissions_table = sa.table(
        "role_permissions",
        sa.column("role_id", sa.Integer),
        sa.column("permission_id", sa.Integer),
    )

    op.bulk_insert(
        role_permissions_table,
        role_permission_rows,
    )

    # -------------------------------------------------
    # 13. MAP EXISTING USERS TO THEIR NEW RBAC ROLES
    # -------------------------------------------------

    # Preserve the existing users.role column.
    # Add normalized assignments to user_roles.

    op.execute(sa.text("""
        INSERT INTO user_roles (
            user_email,
            role_id,
            assigned_by_email,
            assigned_at
        )
        SELECT
            u.email,
            r.role_id,
            NULL,
            COALESCE(u.created_at, CURRENT_TIMESTAMP)
        FROM users AS u
        JOIN roles AS r
            ON r.slug = CASE lower(u.role)
                WHEN 'administrator' THEN 'system_administrator'
                WHEN 'auditor' THEN 'external_auditor'
                WHEN 'investigator' THEN 'investigation_officer'
                WHEN 'authorized_officer' THEN 'evidence_collection_officer'
                WHEN 'viewer' THEN 'read_only_viewer'
                ELSE NULL
            END
        ON CONFLICT (user_email, role_id) DO NOTHING;
    """))

    # -------------------------------------------------
    # 14. SYNCHRONIZE SERIAL SEQUENCES
    # -------------------------------------------------

    op.execute(sa.text("""
        SELECT setval(
            pg_get_serial_sequence('roles', 'role_id'),
            (SELECT MAX(role_id) FROM roles)
        );
    """))

    op.execute(sa.text("""
        SELECT setval(
            pg_get_serial_sequence('permissions', 'permission_id'),
            (SELECT MAX(permission_id) FROM permissions)
        );
    """))


def downgrade() -> None:

    # Remove only the RBAC foundation objects.
    # Existing users and their legacy roles remain untouched.

    op.drop_index(
        "ix_cases_department_id",
        table_name="cases",
    )

    op.drop_constraint(
        "fk_cases_department_id_departments",
        "cases",
        type_="foreignkey",
    )

    op.drop_column(
        "cases",
        "department_id",
    )

    op.drop_index(
        "ix_temporary_access_grants_expires_at",
        table_name="temporary_access_grants",
    )

    op.drop_index(
        "ix_temporary_access_grants_user_email",
        table_name="temporary_access_grants",
    )

    op.drop_table("temporary_access_grants")
    op.drop_table("user_departments")
    op.drop_table("departments")
    op.drop_table("user_roles")
    op.drop_table("role_permissions")

    op.drop_index(
        "ix_permissions_resource",
        table_name="permissions",
    )

    op.drop_table("permissions")
    op.drop_table("roles")
