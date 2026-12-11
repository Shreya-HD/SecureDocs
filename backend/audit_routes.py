
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from database import get_db
from db_models import AuditLog
from dependencies import get_current_user
from rbac_service import user_has_role_permission


router = APIRouter(
    prefix="/audit-logs",
    tags=["Audit Logs"],
)


@router.get("/")
def get_audit_logs(
    actor_email: str | None = Query(default=None),
    action: str | None = Query(default=None),
    case_id: str | None = Query(default=None),
    evidence_id: str | None = Query(default=None),
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    """Return audit records to users with the audit.view permission."""

    email = current_user.get("email")

    if not email or not user_has_role_permission(
        db,
        email,
        "audit.view",
    ):
        raise HTTPException(
            status_code=403,
            detail="You do not have permission to view audit logs.",
        )

    query = db.query(AuditLog)

    if actor_email:
        query = query.filter(
            AuditLog.actor_email.ilike(f"%{actor_email.strip()}%")
        )

    if action:
        query = query.filter(
            AuditLog.action.ilike(f"%{action.strip()}%")
        )

    if case_id:
        query = query.filter(
            AuditLog.case_id == case_id.strip()
        )

    if evidence_id:
        query = query.filter(
            AuditLog.evidence_id == evidence_id.strip()
        )

    total = query.count()

    records = (
        query
        .order_by(
            AuditLog.created_at.desc(),
            AuditLog.audit_id.desc(),
        )
        .offset(offset)
        .limit(limit)
        .all()
    )

    return {
        "items": [
            {
                "audit_id": record.audit_id,
                "actor_email": record.actor_email,
                "action": record.action,
                "details": record.details,
                "case_id": record.case_id,
                "evidence_id": record.evidence_id,
                "ip_address": record.ip_address,
                "created_at": (
                    record.created_at.isoformat()
                    if record.created_at
                    else None
                ),
            }
            for record in records
        ],
        "total": total,
        "limit": limit,
        "offset": offset,
    }
