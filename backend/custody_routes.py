
import json
import csv
import io
from datetime import date, datetime, time, timedelta, timezone
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from fastapi.responses import Response
from sqlalchemy import or_
from sqlalchemy.orm import Session

from database import get_db
from db_models import (
    Evidence,
    Case,
    AuditLog,
    EvidenceCustody,
    EvidenceCustodyTransfer,
)
from dependencies import get_current_user

from rbac_service import (
    user_can_access_evidence,
    user_has_role_permission,
    get_user_role_slugs,
    user_belongs_to_department,
)


router = APIRouter(
    prefix="/chain-of-custody",
    tags=["Chain of Custody"],
)


ACTION_DESCRIPTIONS = {
    "EVIDENCE_UPLOADED": "Evidence uploaded",
    "INTEGRITY_VERIFIED": "Evidence integrity verified",
    "EVIDENCE_VIEWED": "Evidence viewed",
    "EVIDENCE_DOWNLOADED": "Evidence downloaded",
    "INTEGRITY_FAILED": "Evidence integrity verification failed",
    "EVIDENCE_VERSION_INTEGRITY_VERIFIED": "Evidence version integrity verified",
    "EVIDENCE_RETENTION_UPDATED": "Evidence retention controls updated",
    "FILE_MISSING": "Evidence file missing",
    "CUSTODY_ASSIGNED": "Initial custody assigned",
    "CUSTODY_TRANSFER_REQUESTED": "Custody transfer requested",
    "CUSTODY_TRANSFER_ACCEPTED": "Custody transfer accepted",
    "CUSTODY_TRANSFER_REJECTED": "Custody transfer rejected",
    "CUSTODY_TRANSFER_CANCELLED": "Custody transfer cancelled",
}


def event_matches_filters(event, action, date_from, date_to):
    if action and action.casefold() not in event["action"].casefold():
        return False
    timestamp = event.get("created_at")
    if not timestamp:
        return not date_from and not date_to
    event_time = datetime.fromisoformat(timestamp)
    if event_time.tzinfo is None:
        event_time = event_time.replace(tzinfo=timezone.utc)
    if date_from and event_time.date() < date_from:
        return False
    if date_to and event_time.date() > date_to:
        return False
    return True


def csv_safe(value):
    text = "" if value is None else str(value)
    return "'" + text if text.startswith(("=", "+", "-", "@", "\t", "\r")) else text


# ============================================================
# REQUEST MODELS
# ============================================================

class CustodyAssignRequest(BaseModel):
    recipient_email: str = Field(min_length=5, max_length=255)
    reason: str = Field(min_length=3, max_length=2000)


class CustodyTransferRequest(BaseModel):
    recipient_email: str = Field(min_length=5, max_length=255)
    reason: str = Field(min_length=3, max_length=2000)


class TransferDecisionRequest(BaseModel):
    response_comment: str | None = Field(
        default=None,
        max_length=2000,
    )


# ============================================================
# COMMON HELPERS
# ============================================================

def get_client_ip(request: Request):
    if request.client:
        return request.client.host
    return None


def log_custody_audit(
    db: Session,
    evidence: Evidence,
    actor_email: str,
    action: str,
    details: dict,
    ip_address=None,
):
    audit = AuditLog(
        evidence_id=evidence.evidence_id,
        case_id=evidence.case_id,
        actor_email=actor_email,
        action=action,
        details=json.dumps(details),
        ip_address=ip_address,
    )
    db.add(audit)


def require_permission(
    db: Session,
    email: str,
    permission: str,
):
    if not user_has_role_permission(db, email, permission):
        raise HTTPException(
            status_code=403,
            detail=f"Permission required: {permission}",
        )


def get_accessible_evidence(
    db: Session,
    evidence_id: str,
    email: str,
):
    evidence = (
        db.query(Evidence)
        .filter(Evidence.evidence_id == evidence_id)
        .first()
    )

    if not evidence:
        raise HTTPException(
            status_code=404,
            detail="Evidence not found",
        )

    if not user_can_access_evidence(
        db,
        email,
        "evidence.view",
        evidence,
    ):
        raise HTTPException(
            status_code=404,
            detail="Evidence not found",
        )

    return evidence


def get_evidence_case(db: Session, evidence: Evidence):
    case = (
        db.query(Case)
        .filter(Case.case_id == evidence.case_id)
        .first()
    )

    if not case:
        raise HTTPException(
            status_code=404,
            detail="Associated case not found",
        )

    if not case.department_id:
        raise HTTPException(
            status_code=409,
            detail="The evidence case has no department assigned.",
        )

    return case


def validate_custodian_recipient(
    db: Session,
    recipient_email: str,
    department_id: str,
):
    roles = get_user_role_slugs(db, recipient_email)

    if "evidence_custodian" not in roles:
        raise HTTPException(
            status_code=400,
            detail="Recipient must have the Evidence Custodian role.",
        )

    if not user_belongs_to_department(
        db,
        recipient_email,
        department_id,
    ):
        raise HTTPException(
            status_code=400,
            detail="Recipient must belong to the evidence case department.",
        )


def get_current_custody(
    db: Session,
    evidence_id: str,
    lock: bool = False,
):
    query = (
        db.query(EvidenceCustody)
        .filter(EvidenceCustody.evidence_id == evidence_id)
    )

    if lock:
        query = query.with_for_update()

    return query.first()


def serialize_transfer(transfer: EvidenceCustodyTransfer):
    return {
        "transfer_id": transfer.transfer_id,
        "evidence_id": transfer.evidence_id,
        "from_email": transfer.from_email,
        "to_email": transfer.to_email,
        "requested_by_email": transfer.requested_by_email,
        "reason": transfer.reason,
        "status": transfer.status,
        "requested_at": (
            transfer.requested_at.isoformat()
            if transfer.requested_at else None
        ),
        "responded_at": (
            transfer.responded_at.isoformat()
            if transfer.responded_at else None
        ),
        "response_comment": transfer.response_comment,
    }


# ============================================================
# INITIAL CUSTODY ASSIGNMENT
# ============================================================

@router.post("/{evidence_id}/assign")
def assign_initial_custody(
    evidence_id: str,
    payload: CustodyAssignRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    actor_email = current_user.get("email")

    if not actor_email:
        raise HTTPException(
            status_code=401,
            detail="Authenticated user email is missing",
        )

    require_permission(db, actor_email, "custody.create")

    try:
        evidence = (
            db.query(Evidence)
            .filter(Evidence.evidence_id == evidence_id)
            .with_for_update()
            .first()
        )

        if not evidence:
            raise HTTPException(
                status_code=404,
                detail="Evidence not found",
            )

        if not user_can_access_evidence(
            db,
            actor_email,
            "evidence.view",
            evidence,
        ):
            raise HTTPException(
                status_code=404,
                detail="Evidence not found",
            )

        case = get_evidence_case(db, evidence)

        existing = get_current_custody(
            db,
            evidence_id,
            lock=True,
        )

        if existing:
            raise HTTPException(
                status_code=409,
                detail="Initial custody has already been assigned.",
            )

        recipient_email = payload.recipient_email.strip().lower()

        if recipient_email == actor_email.lower():
            raise HTTPException(
                status_code=400,
                detail="You cannot assign custody to yourself.",
            )

        validate_custodian_recipient(
            db,
            recipient_email,
            case.department_id,
        )

        now = datetime.now(timezone.utc)

        custody = EvidenceCustody(
            custody_id=str(uuid4()),
            evidence_id=evidence.evidence_id,
            current_custodian_email=recipient_email,
            assigned_by_email=actor_email,
            assigned_at=now,
            updated_at=now,
        )

        db.add(custody)

        log_custody_audit(
            db,
            evidence,
            actor_email,
            "CUSTODY_ASSIGNED",
            {
                "recipient_email": recipient_email,
                "reason": payload.reason,
                "department_id": case.department_id,
            },
            get_client_ip(request),
        )

        db.commit()
        db.refresh(custody)

        return {
            "message": "Initial evidence custody assigned successfully.",
            "custody_id": custody.custody_id,
            "evidence_id": evidence.evidence_id,
            "current_custodian_email": custody.current_custodian_email,
            "assigned_by_email": custody.assigned_by_email,
            "assigned_at": custody.assigned_at.isoformat(),
        }

    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Unable to assign initial evidence custody.",
        )


# ============================================================
# REQUEST A CUSTODY TRANSFER
# ============================================================

@router.post("/{evidence_id}/transfer")
def request_custody_transfer(
    evidence_id: str,
    payload: CustodyTransferRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    actor_email = current_user.get("email")

    if not actor_email:
        raise HTTPException(
            status_code=401,
            detail="Authenticated user email is missing",
        )

    require_permission(db, actor_email, "evidence.transfer")

    try:
        evidence = (
            db.query(Evidence)
            .filter(Evidence.evidence_id == evidence_id)
            .with_for_update()
            .first()
        )

        if not evidence:
            raise HTTPException(
                status_code=404,
                detail="Evidence not found",
            )

        if not user_can_access_evidence(
            db,
            actor_email,
            "evidence.view",
            evidence,
        ):
            raise HTTPException(
                status_code=404,
                detail="Evidence not found",
            )

        case = get_evidence_case(db, evidence)

        custody = get_current_custody(
            db,
            evidence_id,
            lock=True,
        )

        if not custody:
            raise HTTPException(
                status_code=409,
                detail="Initial custody must be assigned before transfer.",
            )

        if custody.current_custodian_email.lower() != actor_email.lower():
            raise HTTPException(
                status_code=403,
                detail="Only the current custodian can request a transfer.",
            )

        recipient_email = payload.recipient_email.strip().lower()

        if recipient_email == actor_email.lower():
            raise HTTPException(
                status_code=400,
                detail="You cannot transfer custody to yourself.",
            )

        validate_custodian_recipient(
            db,
            recipient_email,
            case.department_id,
        )

        pending = (
            db.query(EvidenceCustodyTransfer)
            .filter(
                EvidenceCustodyTransfer.evidence_id == evidence_id,
                EvidenceCustodyTransfer.status == "PENDING",
            )
            .first()
        )

        if pending:
            raise HTTPException(
                status_code=409,
                detail="A custody transfer is already pending.",
            )

        now = datetime.now(timezone.utc)

        transfer = EvidenceCustodyTransfer(
            transfer_id=str(uuid4()),
            evidence_id=evidence_id,
            from_email=actor_email,
            to_email=recipient_email,
            requested_by_email=actor_email,
            reason=payload.reason,
            status="PENDING",
            requested_at=now,
        )

        db.add(transfer)

        log_custody_audit(
            db,
            evidence,
            actor_email,
            "CUSTODY_TRANSFER_REQUESTED",
            {
                "transfer_id": transfer.transfer_id,
                "from_email": actor_email,
                "to_email": recipient_email,
                "reason": payload.reason,
            },
            get_client_ip(request),
        )

        db.commit()
        db.refresh(transfer)

        return {
            "message": "Custody transfer request submitted. Current custody has not changed.",
            "transfer": serialize_transfer(transfer),
        }

    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Unable to create custody transfer request.",
        )


# ============================================================
# ACCEPT A TRANSFER
# ============================================================

@router.post("/transfers/{transfer_id}/accept")
def accept_custody_transfer(
    transfer_id: str,
    payload: TransferDecisionRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    actor_email = current_user.get("email")

    if not actor_email:
        raise HTTPException(
            status_code=401,
            detail="Authenticated user email is missing",
        )

    try:
        transfer = (
            db.query(EvidenceCustodyTransfer)
            .filter(
                EvidenceCustodyTransfer.transfer_id == transfer_id
            )
            .with_for_update()
            .first()
        )

        if not transfer:
            raise HTTPException(
                status_code=404,
                detail="Transfer request not found.",
            )

        if transfer.to_email.lower() != actor_email.lower():
            raise HTTPException(
                status_code=403,
                detail="Only the intended recipient can accept this transfer.",
            )

        if transfer.status != "PENDING":
            raise HTTPException(
                status_code=409,
                detail="This transfer request is no longer pending.",
            )

        evidence = (
            db.query(Evidence)
            .filter(
                Evidence.evidence_id == transfer.evidence_id
            )
            .with_for_update()
            .first()
        )

        if not evidence:
            raise HTTPException(
                status_code=404,
                detail="Evidence not found.",
            )

        if not user_can_access_evidence(
            db,
            actor_email,
            "evidence.view",
            evidence,
        ):
            raise HTTPException(
                status_code=404,
                detail="Evidence not found.",
            )

        require_permission(db, actor_email, "evidence.transfer")

        case = get_evidence_case(db, evidence)

        validate_custodian_recipient(
            db,
            actor_email,
            case.department_id,
        )

        custody = get_current_custody(
            db,
            evidence.evidence_id,
            lock=True,
        )

        if not custody:
            raise HTTPException(
                status_code=409,
                detail="Current custody record is missing.",
            )

        if custody.current_custodian_email.lower() != transfer.from_email.lower():
            raise HTTPException(
                status_code=409,
                detail="The current custodian no longer matches this transfer request.",
            )

        now = datetime.now(timezone.utc)

        custody.current_custodian_email = actor_email
        custody.updated_at = now

        transfer.status = "ACCEPTED"
        transfer.responded_at = now
        transfer.response_comment = payload.response_comment

        log_custody_audit(
            db,
            evidence,
            actor_email,
            "CUSTODY_TRANSFER_ACCEPTED",
            {
                "transfer_id": transfer.transfer_id,
                "previous_custodian": transfer.from_email,
                "new_custodian": actor_email,
                "response_comment": payload.response_comment,
            },
            get_client_ip(request),
        )

        db.commit()
        db.refresh(custody)
        db.refresh(transfer)

        return {
            "message": "Custody transfer accepted successfully.",
            "current_custodian_email": custody.current_custodian_email,
            "transfer": serialize_transfer(transfer),
        }

    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Unable to accept custody transfer.",
        )


# ============================================================
# REJECT A TRANSFER
# ============================================================

@router.post("/transfers/{transfer_id}/reject")
def reject_custody_transfer(
    transfer_id: str,
    payload: TransferDecisionRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    actor_email = current_user.get("email")

    if not actor_email:
        raise HTTPException(
            status_code=401,
            detail="Authenticated user email is missing",
        )

    try:
        transfer = (
            db.query(EvidenceCustodyTransfer)
            .filter(
                EvidenceCustodyTransfer.transfer_id == transfer_id
            )
            .with_for_update()
            .first()
        )

        if not transfer:
            raise HTTPException(
                status_code=404,
                detail="Transfer request not found.",
            )

        if transfer.to_email.lower() != actor_email.lower():
            raise HTTPException(
                status_code=403,
                detail="Only the intended recipient can reject this transfer.",
            )

        if transfer.status != "PENDING":
            raise HTTPException(
                status_code=409,
                detail="This transfer request is no longer pending.",
            )

        evidence = (
            db.query(Evidence)
            .filter(
                Evidence.evidence_id == transfer.evidence_id
            )
            .with_for_update()
            .first()
        )

        if not evidence:
            raise HTTPException(
                status_code=404,
                detail="Evidence not found.",
            )

        if not user_can_access_evidence(
            db,
            actor_email,
            "evidence.view",
            evidence,
        ):
            raise HTTPException(
                status_code=404,
                detail="Evidence not found.",
            )

        require_permission(db, actor_email, "evidence.transfer")

        case = get_evidence_case(db, evidence)

        validate_custodian_recipient(
            db,
            actor_email,
            case.department_id,
        )

        now = datetime.now(timezone.utc)

        transfer.status = "REJECTED"
        transfer.responded_at = now
        transfer.response_comment = payload.response_comment

        log_custody_audit(
            db,
            evidence,
            actor_email,
            "CUSTODY_TRANSFER_REJECTED",
            {
                "transfer_id": transfer.transfer_id,
                "from_email": transfer.from_email,
                "intended_recipient": actor_email,
                "response_comment": payload.response_comment,
            },
            get_client_ip(request),
        )

        db.commit()
        db.refresh(transfer)

        return {
            "message": "Custody transfer rejected. Existing custody remains unchanged.",
            "transfer": serialize_transfer(transfer),
        }

    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Unable to reject custody transfer.",
        )


# ============================================================
# CANCEL A TRANSFER REQUEST
# ============================================================

@router.post("/transfers/{transfer_id}/cancel")
def cancel_custody_transfer(
    transfer_id: str,
    payload: TransferDecisionRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    actor_email = current_user.get("email")

    if not actor_email:
        raise HTTPException(
            status_code=401,
            detail="Authenticated user email is missing",
        )

    try:
        transfer = (
            db.query(EvidenceCustodyTransfer)
            .filter(
                EvidenceCustodyTransfer.transfer_id == transfer_id
            )
            .with_for_update()
            .first()
        )

        if not transfer:
            raise HTTPException(
                status_code=404,
                detail="Transfer request not found.",
            )

        if transfer.requested_by_email.lower() != actor_email.lower():
            raise HTTPException(
                status_code=403,
                detail="Only the original requester can cancel this transfer.",
            )

        if transfer.status != "PENDING":
            raise HTTPException(
                status_code=409,
                detail="Only pending transfer requests can be cancelled.",
            )

        # P1: cancelling is a custody-transfer operation and must satisfy
        # the same permission as requesting/accepting a transfer.
        require_permission(db, actor_email, "evidence.transfer")

        evidence = (
            db.query(Evidence)
            .filter(
                Evidence.evidence_id == transfer.evidence_id
            )
            .with_for_update()
            .first()
        )

        if not evidence:
            raise HTTPException(
                status_code=404,
                detail="Evidence not found.",
            )

        if not user_can_access_evidence(
            db,
            actor_email,
            "evidence.view",
            evidence,
        ):
            raise HTTPException(
                status_code=404,
                detail="Evidence not found.",
            )

        now = datetime.now(timezone.utc)

        transfer.status = "CANCELLED"
        transfer.responded_at = now
        transfer.response_comment = payload.response_comment

        log_custody_audit(
            db,
            evidence,
            actor_email,
            "CUSTODY_TRANSFER_CANCELLED",
            {
                "transfer_id": transfer.transfer_id,
                "from_email": transfer.from_email,
                "to_email": transfer.to_email,
                "response_comment": payload.response_comment,
            },
            get_client_ip(request),
        )

        db.commit()
        db.refresh(transfer)

        return {
            "message": "Custody transfer request cancelled.",
            "transfer": serialize_transfer(transfer),
        }

    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Unable to cancel custody transfer.",
        )


# ============================================================
# GET CHAIN OF CUSTODY HISTORY
# ============================================================

@router.get("/")
def list_custody_evidence(
    search: str | None = Query(default=None, max_length=200),
    case_id: str | None = Query(default=None, max_length=20),
    department_id: str | None = Query(default=None, max_length=36),
    status: str | None = Query(default=None, max_length=30),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    email = current_user.get("email")
    if not email or not user_has_role_permission(db, email, "custody.view"):
        raise HTTPException(
            status_code=403,
            detail="Permission required: custody.view",
        )
    if date_from and date_to and date_to < date_from:
        raise HTTPException(
            status_code=422,
            detail="date_to must be on or after date_from.",
        )
    query = db.query(Evidence).join(Case, Case.case_id == Evidence.case_id)
    if search and search.strip():
        term = f"%{search.strip()}%"
        query = query.filter(
            or_(
                Evidence.original_filename.ilike(term),
                Evidence.evidence_id.ilike(term),
                Evidence.case_id.ilike(term),
            )
        )
    if case_id:
        query = query.filter(Evidence.case_id == case_id.strip())
    if department_id:
        query = query.filter(Case.department_id == department_id.strip())
    if status:
        query = query.filter(Evidence.status.ilike(status.strip()))
    if date_from:
        query = query.filter(
            Evidence.uploaded_at
            >= datetime.combine(date_from, time.min, tzinfo=timezone.utc)
        )
    if date_to:
        query = query.filter(
            Evidence.uploaded_at
            < datetime.combine(
                date_to + timedelta(days=1),
                time.min,
                tzinfo=timezone.utc,
            )
        )
    records = query.order_by(Evidence.uploaded_at.desc()).all()
    visible = [
        item for item in records
        if user_can_access_evidence(db, email, "custody.view", item)
    ]
    return {
        "items": [
            {
                "evidence_id": item.evidence_id,
                "case_id": item.case_id,
                "original_filename": item.original_filename,
                "file_size": item.file_size,
                "status": item.status,
                "uploaded_at": item.uploaded_at.isoformat()
                if item.uploaded_at else None,
            }
            for item in visible
        ],
        "total": len(visible),
    }


@router.get("/{evidence_id}/export.csv")
def export_chain_of_custody(
    evidence_id: str,
    action: str | None = Query(default=None, max_length=50),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    report = get_chain_of_custody(
        evidence_id=evidence_id,
        action=action,
        date_from=date_from,
        date_to=date_to,
        db=db,
        current_user=current_user,
    )
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(
        ("evidence_id", "case_id", "event_id", "action", "actor_email",
         "created_at", "details", "source")
    )
    for event in report["events"]:
        writer.writerow(csv_safe(value) for value in (
            evidence_id,
            report["evidence"]["case_id"],
            event["event_id"],
            event["action"],
            event["actor_email"],
            event["created_at"],
            event["details"],
            event["source"],
        ))
    return Response(
        content=output.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="chain-of-custody.csv"'
        },
    )


@router.get("/{evidence_id}")
def get_chain_of_custody(
    evidence_id: str,
    action: str | None = Query(default=None, max_length=50),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    email = current_user.get("email")

    if not email:
        raise HTTPException(
            status_code=401,
            detail="Authenticated user email is missing",
        )
    if date_from and date_to and date_to < date_from:
        raise HTTPException(
            status_code=422,
            detail="date_to must be on or after date_from.",
        )

    # P1: custody history requires the custody.view permission itself
    # (checked before existence so unauthorized roles get 403, not 404),
    # then the usual per-evidence scope check with the same permission.
    if not user_has_role_permission(db, email, "custody.view"):
        raise HTTPException(
            status_code=403,
            detail="Permission required: custody.view",
        )

    evidence = (
        db.query(Evidence)
        .filter(Evidence.evidence_id == evidence_id)
        .first()
    )

    if not evidence:
        raise HTTPException(
            status_code=404,
            detail="Evidence not found",
        )

    if not user_can_access_evidence(
        db,
        email,
        "custody.view",
        evidence,
    ):
        raise HTTPException(
            status_code=404,
            detail="Evidence not found",
        )

    audit_records = (
        db.query(AuditLog)
        .filter(AuditLog.evidence_id == evidence_id)
        .order_by(
            AuditLog.created_at.asc(),
            AuditLog.audit_id.asc(),
        )
        .all()
    )

    events = []

    has_upload_audit = any(
        record.action == "EVIDENCE_UPLOADED"
        for record in audit_records
    )

    if not has_upload_audit:
        events.append({
            "event_id": f"upload-{evidence.evidence_id}",
            "action": "EVIDENCE_UPLOADED",
            "description": "Evidence uploaded",
            "actor_email": evidence.uploaded_by,
            "details": "Original evidence upload record",
            "ip_address": None,
            "created_at": (
                evidence.uploaded_at.isoformat()
                if evidence.uploaded_at else None
            ),
            "source": "evidence_record",
        })

    for record in audit_records:
        events.append({
            "event_id": str(record.audit_id),
            "action": record.action,
            "description": ACTION_DESCRIPTIONS.get(
                record.action,
                record.action.replace("_", " ").title(),
            ),
            "actor_email": record.actor_email,
            "details": record.details,
            "ip_address": record.ip_address,
            "created_at": (
                record.created_at.isoformat()
                if record.created_at else None
            ),
            "source": "audit_log",
        })

    def event_sort_key(event):
        timestamp = event["created_at"]

        if timestamp:
            parsed_timestamp = datetime.fromisoformat(timestamp)

            if parsed_timestamp.tzinfo is None:
                parsed_timestamp = parsed_timestamp.replace(
                    tzinfo=timezone.utc
                )
        else:
            parsed_timestamp = datetime.min.replace(
                tzinfo=timezone.utc
            )

        return (
            parsed_timestamp,
            event["event_id"],
        )

    events.sort(key=event_sort_key)
    events = [
        event for event in events
        if event_matches_filters(event, action, date_from, date_to)
    ]

    custody = get_current_custody(db, evidence_id)
    retention_until = evidence.retention_until
    if retention_until and retention_until.tzinfo is None:
        retention_until = retention_until.replace(tzinfo=timezone.utc)

    transfers = (
        db.query(EvidenceCustodyTransfer)
        .filter(
            EvidenceCustodyTransfer.evidence_id == evidence_id
        )
        .order_by(
            EvidenceCustodyTransfer.requested_at.asc()
        )
        .all()
    )

    return {
        "evidence": {
            "evidence_id": evidence.evidence_id,
            "case_id": evidence.case_id,
            "original_filename": evidence.original_filename,
            "file_type": evidence.file_type,
            "file_size": evidence.file_size,
            "sha256_hash": evidence.sha256_hash,
            "uploaded_by": evidence.uploaded_by,
            "uploaded_at": (
                evidence.uploaded_at.isoformat()
                if evidence.uploaded_at else None
            ),
            "status": evidence.status,
            "legal_hold": bool(evidence.legal_hold),
            "retention_until": (
                evidence.retention_until.isoformat()
                if evidence.retention_until else None
            ),
            "retention_active": bool(
                retention_until and retention_until > datetime.now(timezone.utc)
            ),
        },
        "current_custody": (
            {
                "custody_id": custody.custody_id,
                "current_custodian_email": custody.current_custodian_email,
                "assigned_by_email": custody.assigned_by_email,
                "assigned_at": (
                    custody.assigned_at.isoformat()
                    if custody.assigned_at else None
                ),
                "updated_at": (
                    custody.updated_at.isoformat()
                    if custody.updated_at else None
                ),
            }
            if custody else None
        ),
        "transfers": [
            serialize_transfer(transfer)
            for transfer in transfers
        ],
        "events": events,
        "total_events": len(events),
    }
