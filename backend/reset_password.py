
from getpass import getpass

from database import SessionLocal
from db_models import User
from auth import hash_password


email = "investigator@test.com"

db = SessionLocal()

try:
    user = db.query(User).filter(
        User.email == email
    ).first()

    if not user:
        print("User account not found.")

    else:
        new_password = getpass("Enter your new password: ")
        confirm_password = getpass("Confirm your new password: ")

        if len(new_password) < 8:
            print("Password must contain at least 8 characters.")

        elif new_password != confirm_password:
            print("Passwords do not match.")

        else:
            user.password = hash_password(new_password)
            db.commit()
            print("Password reset successfully!")

finally:
    db.close()
