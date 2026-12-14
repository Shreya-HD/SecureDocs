import os

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from database import get_db
from db_models import User
from dependencies import get_current_user
from email_service import get_email_provider_status
from evidence_encryption_service import get_encryption_key
from evidence_storage_service import STORAGE_DIR
from rbac_models import Department, Role
from rbac_service import user_has_role_permission


router = APIRouter(
    prefix="/settings",
    tags=["Settings"],
)


@router.get("/system-status")
def get_system_status(
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    email = current_user.get("email")
    if not email or not user_has_role_permission(db, email, "settings.view"):
        raise HTTPException(
            status_code=403,
            detail="Permission required: settings.view",
        )

    try:
        get_encryption_key()
        encryption_enabled = True
    except RuntimeError:
        encryption_enabled = False

    storage_path = STORAGE_DIR.resolve()
    email_status = get_email_provider_status()
    return {
        "app_environment": os.getenv("APP_ENV", "development").strip().lower(),
        "encryption_enabled": encryption_enabled,
        "storage": {
            "backend": "local",
            "path": str(storage_path),
            "available": storage_path.is_dir(),
        },
        **email_status,
        "counts": {
            "departments": db.query(Department).count(),
            "roles": db.query(Role).count(),
            "users": db.query(User).count(),
        },
        "retention_enforcement_active": True,
    }
