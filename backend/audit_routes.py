import csv
import io
from datetime import date, datetime, time, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from database import get_db
from db_models import AuditLog, Case, CaseAssignment
from rbac_models import UserDepartment
from dependencies import get_current_user
from rbac_service import get_user_role_slugs, user_has_role_permission


router = APIRouter(
    prefix="/audit-logs",
    tags=["Audit Logs"],
)


def build_audit_query(
    db: Session,
    current_user: dict,
    actor_email: str | None,
    action: str | None,
    case_id: str | None,
    evidence_id: str | None,
    department_id: str | None,
    search: str | None,
    date_from: date | None,
    date_to: date | None,
):
    email = current_user.get("email")
    if not email or not user_has_role_permission(db, email, "audit.view"):
        raise HTTPException(
            status_code=403,
            detail="You do not have permission to view audit logs.",
        )
    if date_from and date_to and date_to < date_from:
        raise HTTPException(
            status_code=422,
            detail="date_to must be on or after date_from.",
        )

    query = db.query(AuditLog)
    if "super_administrator" not in get_user_role_slugs(db, email):
        department_ids = [
            row[0]
            for row in db.query(UserDepartment.department_id)
            .filter(UserDepartment.user_email == email)
            .all()
        ]
        assigned_case_ids = select(CaseAssignment.case_id).where(
            CaseAssignment.user_email == email
        )
        accessible_case_ids = select(Case.case_id).where(
            or_(
                Case.department_id.in_(department_ids),
                Case.created_by == email,
                Case.case_id.in_(assigned_case_ids),
            )
        )
        query = query.filter(
            or_(
                AuditLog.case_id.in_(accessible_case_ids),
                AuditLog.actor_email == email,
            )
        )

    if actor_email and actor_email.strip():
        query = query.filter(
            AuditLog.actor_email.ilike(f"%{actor_email.strip()}%")
        )
    if action and action.strip():
        query = query.filter(AuditLog.action.ilike(f"%{action.strip()}%"))
    if case_id and case_id.strip():
        query = query.filter(AuditLog.case_id == case_id.strip())
    if evidence_id and evidence_id.strip():
        query = query.filter(AuditLog.evidence_id == evidence_id.strip())
    if department_id and department_id.strip():
        query = query.filter(
            AuditLog.case_id.in_(
                select(Case.case_id).where(
                    Case.department_id == department_id.strip()
                )
            )
        )
    if search and search.strip():
        term = f"%{search.strip()}%"
        query = query.filter(
            or_(
                AuditLog.action.ilike(term),
                AuditLog.details.ilike(term),
                AuditLog.case_id.ilike(term),
                AuditLog.evidence_id.ilike(term),
            )
        )
    if date_from:
        query = query.filter(
            AuditLog.created_at
            >= datetime.combine(date_from, time.min, tzinfo=timezone.utc)
        )
    if date_to:
        query = query.filter(
            AuditLog.created_at
            < datetime.combine(
                date_to + timedelta(days=1),
                time.min,
                tzinfo=timezone.utc,
            )
        )
    return query


def serialize_record(record: AuditLog):
    return {
        "audit_id": record.audit_id,
        "actor_email": record.actor_email,
        "action": record.action,
        "details": record.details,
        "case_id": record.case_id,
        "evidence_id": record.evidence_id,
        "ip_address": record.ip_address,
        "created_at": record.created_at.isoformat() if record.created_at else None,
    }


def csv_cell(value):
    text = "" if value is None else str(value)
    if text.startswith(("=", "+", "-", "@", "\t", "\r")):
        return "'" + text
    return text


def audit_export_response(records):
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    columns = (
        "audit_id", "actor_email", "action", "details",
        "case_id", "evidence_id", "ip_address", "created_at",
    )
    writer.writerow(columns)
    for record in records:
        row = serialize_record(record)
        writer.writerow(csv_cell(row[column]) for column in columns)
    return Response(
        content=output.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="audit-logs.csv"'},
    )


def audit_filter_params(
    actor_email: str | None,
    action: str | None,
    case_id: str | None,
    evidence_id: str | None,
    department_id: str | None,
    search: str | None,
    date_from: date | None,
    date_to: date | None,
):
    return (
        actor_email,
        action,
        case_id,
        evidence_id,
        department_id,
        search,
        date_from,
        date_to,
    )


@router.get("/export.csv")
def export_audit_logs(
    actor_email: str | None = Query(default=None),
    action: str | None = Query(default=None),
    case_id: str | None = Query(default=None),
    evidence_id: str | None = Query(default=None),
    department_id: str | None = Query(default=None),
    search: str | None = Query(default=None, max_length=200),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    query = build_audit_query(
        db, current_user, *audit_filter_params(
            actor_email, action, case_id, evidence_id, department_id,
            search, date_from, date_to,
        )
    )
    records = query.order_by(AuditLog.created_at.asc(), AuditLog.audit_id.asc()).all()
    return audit_export_response(records)


@router.get("/")
def get_audit_logs(
    actor_email: str | None = Query(default=None),
    action: str | None = Query(default=None),
    case_id: str | None = Query(default=None),
    evidence_id: str | None = Query(default=None),
    department_id: str | None = Query(default=None),
    search: str | None = Query(default=None, max_length=200),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    query = build_audit_query(
        db, current_user, *audit_filter_params(
            actor_email, action, case_id, evidence_id, department_id,
            search, date_from, date_to,
        )
    )
    total = query.count()
    records = (
        query
        .order_by(AuditLog.created_at.desc(), AuditLog.audit_id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return {
        "items": [serialize_record(record) for record in records],
        "total": total,
        "limit": limit,
        "offset": offset,
    }
