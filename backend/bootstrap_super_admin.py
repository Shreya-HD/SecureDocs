
from datetime import datetime, timezone
from getpass import getpass

from database import SessionLocal
from db_models import User
from rbac_models import Permission, Role, UserRole, RolePermission
from auth import hash_password


ADMIN_EMAIL = "shreya@gmail.com"
ADMIN_NAME = "Shreya"
ADMIN_LEGACY_ROLE = "administrator"
ADMIN_RBAC_ROLE = "super_administrator"


def main():
    db = SessionLocal()

    try:
        # 1. Prevent duplicate account creation.
        existing_user = (
            db.query(User)
            .filter(User.email == ADMIN_EMAIL)
            .first()
        )

        if existing_user:
            print("Account already exists. No changes made.")
            return

        # 2. Verify the Super Administrator role.
        admin_role = (
            db.query(Role)
            .filter(
                Role.slug == ADMIN_RBAC_ROLE,
                Role.is_active.is_(True),
            )
            .first()
        )

        if not admin_role:
            raise RuntimeError(
                "Active Super Administrator role not found."
            )

        # 3. Verify its permission mappings.
        permission_count = (
            db.query(RolePermission)
            .filter(
                RolePermission.role_id == admin_role.role_id
            )
            .count()
        )

        total_permission_count = db.query(Permission).count()
        if (
            total_permission_count == 0
            or permission_count != total_permission_count
        ):
            raise RuntimeError(
                f"Super Administrator must hold all "
                f"{total_permission_count} permissions, found "
                f"{permission_count}. "
                "No account was created."
            )

        # 4. Collect password privately.
        print("Creating Super Administrator account")
        print("Email:", ADMIN_EMAIL)
        print("Password input will remain hidden.")

        password = getpass("Enter a new password: ")
        confirm_password = getpass("Confirm password: ")

        if password != confirm_password:
            raise ValueError("Passwords do not match.")

        if len(password) < 12 or len(password) > 128:
            raise ValueError(
                "Password must contain 12 to 128 characters."
            )

        # 5. Create the account.
        now = datetime.now(timezone.utc)

        new_user = User(
            email=ADMIN_EMAIL,
            full_name=ADMIN_NAME,
            password=hash_password(password),
            role=ADMIN_LEGACY_ROLE,
            is_active=True,
            created_at=now,
        )

        db.add(new_user)
        db.flush()

        # 6. Assign the explicit Super Administrator role.
        role_assignment = UserRole(
            user_email=ADMIN_EMAIL,
            role_id=admin_role.role_id,
            assigned_by_email=None,
            assigned_at=now,
        )

        db.add(role_assignment)

        # 7. Commit both records together.
        db.commit()

        print("\nSuper Administrator account created successfully.")
        print("Email:", ADMIN_EMAIL)
        print("RBAC role:", ADMIN_RBAC_ROLE)
        print("Assigned permissions:", permission_count)
        print("Account active:", True)

    except Exception as error:
        db.rollback()
        print("\nAccount setup failed. Database changes rolled back.")
        print("Reason:", str(error))

    finally:
        db.close()


if __name__ == "__main__":
    main()
