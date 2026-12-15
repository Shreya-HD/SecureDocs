import hashlib
import hmac
import json
import os
from datetime import timezone

from db_models import DocumentSignature


SIGNATURE_ALGORITHM = "HMAC-SHA256"


class SignatureConfigurationError(Exception):
    """Raised when the document-signing secret is not configured safely."""


def get_document_signature_key() -> bytes:
    key = os.getenv("DOCUMENT_SIGNATURE_HMAC_KEY", "")
    if len(key.encode("utf-8")) < 32:
        raise SignatureConfigurationError(
            "Document signature key must be configured with at least 32 bytes."
        )
    return key.encode("utf-8")


def signature_payload(signature: DocumentSignature) -> bytes:
    signed_at = signature.signed_at
    if signed_at.tzinfo is None:
        signed_at = signed_at.replace(tzinfo=timezone.utc)
    payload = {
        "approval_note": signature.approval_note,
        "document_sha256": signature.document_sha256,
        "evidence_id": signature.evidence_id,
        "purpose": signature.purpose,
        "signature_algorithm": signature.signature_algorithm,
        "signature_id": signature.signature_id,
        "signed_at": signed_at.astimezone(timezone.utc).isoformat(),
        "signer_email": signature.signer_email,
        "signer_role": signature.signer_role,
        "signer_user_id": signature.signer_user_id,
        "version_id": signature.version_id,
    }
    return json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
    ).encode("utf-8")


def create_document_signature(
    signature: DocumentSignature,
    key: bytes,
) -> str:
    return hmac.new(
        key,
        signature_payload(signature),
        hashlib.sha256,
    ).hexdigest()


def verify_document_signature(
    signature: DocumentSignature,
    key: bytes,
) -> bool:
    if signature.signature_algorithm != SIGNATURE_ALGORITHM:
        return False
    expected = create_document_signature(signature, key)
    return hmac.compare_digest(expected, signature.signature_value)
