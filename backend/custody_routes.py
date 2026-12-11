
import json
from datetime import datetime, timezone
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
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
    "FILE_MISSING": "Evidence file missing",
    "CUSTODY_ASSIGNED": "Initial custody assigned",
    "CUSTODY_TRANSFER_REQUESTED": "Custody transfer requested",
    "CUSTODY_TRANSFER_ACCEPTED": "Custody transfer accepted",
    "CUSTODY_TRANSFER_REJECTED": "Custody transfer rejected",
    "CUSTODY_TRANSFER_CANCELLED": "Custody transfer cancelled",
}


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

@router.get("/{evidence_id}")
def get_chain_of_custody(
    evidence_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    email = current_user.get("email")

    if not email:
        raise HTTPException(
            status_code=401,
            detail="Authenticated user email is missing",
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
        "evidence.view",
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

    custody = get_current_custody(db, evidence_id)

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
