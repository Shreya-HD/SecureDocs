from datetime import datetime, timedelta, timezone
from io import BytesIO
from uuid import uuid4

import pytest
import zxingcpp
from PIL import Image
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session

import evidence_qr_service
import qr_token_service
from database import Base
from db_models import (
    Case,
    Evidence,
    EvidenceCollectionMetadata,
    EvidenceQrCode,
    User,
)
from evidence_qr_service import (
    ActiveQrAlreadyExistsError,
    EvidenceNotFoundError,
    InvalidQrExpiryError,
    QrImageGenerationError,
    QrPersistenceError,
    QrTokenCollisionError,
    generate_evidence_qr,
    get_evidence_qr_status,
    generate_qr_png,
    regenerate_evidence_qr,
    revoke_evidence_qr,
)
from qr_token_service import (
    QrConfigurationError,
    QrTokenGenerationError,
    build_qr_url,
    generate_qr_token,
    hash_qr_token,
)
from rbac_models import Department


@pytest.fixture
def qr_database(monkeypatch):
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("QR_BASE_URL", "http://localhost:5173")

    engine = create_engine("sqlite:///:memory:")

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, _record):
        cursor = connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    tables = [
        User.__table__,
        Department.__table__,
        Case.__table__,
        Evidence.__table__,
        EvidenceQrCode.__table__,
        EvidenceCollectionMetadata.__table__,
    ]
    Base.metadata.create_all(engine, tables=tables)

    session = Session(engine, expire_on_commit=False)
    suffix = uuid4().hex[:12].upper()
    user = User(
        email=f"qr-service-{suffix}@example.test",
        full_name="QR Service Test",
        password="not-a-real-password-hash",
        role="evidence_custodian",
        is_active=True,
    )
    department = Department(
        department_id=f"qr-dept-{suffix}",
        name=f"QR Test Department {suffix}",
        code=f"Q{suffix[:5]}",
        is_active=True,
    )
    case = Case(
        case_id=f"QRC-{suffix}",
        case_title="QR lifecycle test case",
        description="Isolated QR service test fixture.",
        case_type="Test",
        department_id=department.department_id,
        created_by=user.email,
        status="Open",
    )
    evidences = [
        Evidence(
            evidence_id=f"QRE-{suffix}-{number}",
            case_id=case.case_id,
            original_filename=f"evidence-{number}.txt",
            stored_filename=f"evidence-{number}.sdems",
            file_path=f"encrypted/{suffix}/{number}.sdems",
            file_type="text/plain",
            file_size=32,
            sha256_hash=f"{number:064x}",
            uploaded_by=user.email,
            status="Collected",
            uploaded_at=datetime(2026, 12, 16, tzinfo=timezone.utc),
        )
        for number in range(1, 5)
    ]
    session.add_all([user, department])
    session.flush()
    session.add_all([case, *evidences])
    session.add(
        EvidenceCollectionMetadata(
            evidence=evidences[0],
            latitude=45.0,
            longitude=-73.0,
            location_source="GPS",
            collected_at=datetime(2026, 12, 15, tzinfo=timezone.utc),
            created_by=user.email,
        )
    )
    session.commit()

    yield session, user, evidences

    session.close()
    engine.dispose()


def _token_from_url(qr_url: str) -> str:
    return qr_url.rsplit("/", 1)[1]


def test_token_generation_hashing_and_url_policy(monkeypatch):
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("QR_BASE_URL", "http://localhost:5173")
    first_token = generate_qr_token()
    second_token = generate_qr_token()

    assert len(first_token) == 43
    assert "=" not in first_token
    assert all(
        character.isalnum() or character in "-_"
        for character in first_token
    )
    assert first_token != second_token
    assert hash_qr_token(first_token) == hash_qr_token(first_token)
    assert hash_qr_token(first_token) != hash_qr_token(second_token)

    assert build_qr_url(first_token) == (
        f"http://localhost:5173/evidence/qr/{first_token}"
    )
    monkeypatch.setenv("APP_ENV", "production")
    with pytest.raises(QrConfigurationError):
        build_qr_url(first_token, "http://localhost:5173")
    with pytest.raises(QrConfigurationError):
        build_qr_url(first_token, "http://example.test")
    with pytest.raises(QrConfigurationError):
        build_qr_url(first_token, "https://example.test/path")
    with pytest.raises(QrConfigurationError):
        build_qr_url(first_token, "https://user@example.test")
    with pytest.raises(QrConfigurationError):
        build_qr_url(first_token, "https://example.test?next=https://other.test")
    assert build_qr_url(
        first_token,
        "https://evidence.example.test",
        "production",
    ) == f"https://evidence.example.test/evidence/qr/{first_token}"


def test_random_source_failure_has_a_safe_domain_error(monkeypatch):
    def fail_random(_byte_count):
        raise OSError("private operating-system detail")

    monkeypatch.setattr(qr_token_service.secrets, "token_bytes", fail_random)
    with pytest.raises(QrTokenGenerationError) as error:
        generate_qr_token()
    assert "private operating-system detail" not in str(error.value)


def test_qr_image_generation_errors_do_not_include_the_url(monkeypatch):
    sensitive_url = (
        "https://evidence.example.test/evidence/qr/"
        + generate_qr_token()
    )

    def fail_make(_code, fit=True):
        raise ValueError(sensitive_url)

    monkeypatch.setattr("qrcode.QRCode.make", fail_make)
    with pytest.raises(QrImageGenerationError) as error:
        generate_qr_png(sensitive_url)
    assert sensitive_url not in str(error.value)


def test_generate_qr_persists_only_token_hash_and_png_decodes(qr_database):
    db, creator, evidences = qr_database
    evidence = evidences[0]
    original_hash = evidence.sha256_hash
    original_path = evidence.file_path
    original_collected_at = evidence.collection_metadata.collected_at

    result = generate_evidence_qr(db, evidence, creator)
    db.commit()

    token = _token_from_url(result.qr_url)
    stored = db.query(EvidenceQrCode).filter_by(qr_id=result.status.qr_id).one()
    assert stored.token_hash == hash_qr_token(token)
    assert stored.token_hash != token
    assert token not in stored.token_hash
    assert stored.status == "Active"
    assert result.png_bytes.startswith(b"\x89PNG\r\n\x1a\n")
    assert result.media_type == "image/png"

    barcode = zxingcpp.read_barcode(Image.open(BytesIO(result.png_bytes)))
    assert barcode is not None
    assert barcode.text == result.qr_url

    db.refresh(evidence)
    assert evidence.sha256_hash == original_hash
    assert evidence.file_path == original_path
    persisted_collected_at = evidence.collection_metadata.collected_at
    if persisted_collected_at.tzinfo is None:
        persisted_collected_at = persisted_collected_at.replace(
            tzinfo=timezone.utc
        )
    assert persisted_collected_at == original_collected_at


def test_active_duplicate_status_revoke_and_regenerate(qr_database):
    db, creator, evidences = qr_database
    evidence = evidences[0]

    original = generate_evidence_qr(db, evidence, creator)
    db.commit()
    with pytest.raises(ActiveQrAlreadyExistsError):
        generate_evidence_qr(db, evidence, creator)

    current_status = get_evidence_qr_status(db, evidence.evidence_id)
    assert current_status.status == "Active"
    assert not hasattr(current_status, "token_hash")
    assert not hasattr(current_status, "qr_url")

    revoked = revoke_evidence_qr(
        db,
        evidence.evidence_id,
        qr_id=original.status.qr_id,
    )
    db.commit()
    assert revoked.status == "Revoked"

    replacement = regenerate_evidence_qr(db, evidence, creator)
    db.commit()
    old_record = db.query(EvidenceQrCode).filter_by(
        qr_id=original.status.qr_id
    ).one()
    new_record = db.query(EvidenceQrCode).filter_by(
        qr_id=replacement.status.qr_id
    ).one()

    old_token = _token_from_url(original.qr_url)
    new_token = _token_from_url(replacement.qr_url)
    assert old_record.status == "Revoked"
    assert new_record.status == "Active"
    assert old_record.token_hash == hash_qr_token(old_token)
    assert new_record.token_hash == hash_qr_token(new_token)
    assert new_token != old_token
    assert old_record.token_hash != new_record.token_hash
    assert evidence.sha256_hash == f"{1:064x}"


def test_expired_qr_status_and_replacement(qr_database):
    db, creator, evidences = qr_database
    evidence = evidences[1]

    original = generate_evidence_qr(db, evidence, creator)
    db.commit()
    record = db.query(EvidenceQrCode).filter_by(
        qr_id=original.status.qr_id
    ).one()
    record.created_at = datetime.now(timezone.utc) - timedelta(days=1)
    record.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    db.commit()

    assert get_evidence_qr_status(db, evidence.evidence_id).status == "Expired"
    replacement = generate_evidence_qr(db, evidence, creator)
    db.commit()

    db.refresh(record)
    assert record.status == "Expired"
    assert replacement.status.status == "Active"
    with pytest.raises(InvalidQrExpiryError):
        generate_evidence_qr(
            db,
            evidences[2],
            creator,
            expires_at=datetime.now(timezone.utc) - timedelta(seconds=1),
        )


def test_collision_retries_and_exhaustion(qr_database, monkeypatch):
    db, creator, evidences = qr_database
    first = generate_evidence_qr(db, evidences[0], creator)
    db.commit()

    first_token = _token_from_url(first.qr_url)
    replacement_token = generate_qr_token()
    tokens = iter([first_token, replacement_token])
    monkeypatch.setattr(
        evidence_qr_service,
        "generate_qr_token",
        lambda: next(tokens),
    )
    second = generate_evidence_qr(db, evidences[1], creator)
    db.commit()
    assert hash_qr_token(_token_from_url(second.qr_url)) == (
        db.query(EvidenceQrCode)
        .filter_by(qr_id=second.status.qr_id)
        .one()
        .token_hash
    )

    monkeypatch.setattr(
        evidence_qr_service,
        "generate_qr_token",
        lambda: first_token,
    )
    with pytest.raises(QrTokenCollisionError):
        generate_evidence_qr(db, evidences[2], creator)
    assert db.query(EvidenceQrCode).filter_by(
        evidence_id=evidences[2].evidence_id
    ).count() == 0


def test_generation_failures_do_not_leave_qr_rows(qr_database, monkeypatch):
    db, creator, evidences = qr_database
    original_generate_qr_png = evidence_qr_service.generate_qr_png

    def fail_image(_qr_url):
        raise QrImageGenerationError("QR image generation failed.")

    monkeypatch.setattr(evidence_qr_service, "generate_qr_png", fail_image)
    with pytest.raises(QrImageGenerationError):
        generate_evidence_qr(db, evidences[0], creator)
    assert db.query(EvidenceQrCode).count() == 0

    monkeypatch.setattr(
        evidence_qr_service,
        "generate_qr_png",
        original_generate_qr_png,
    )
    monkeypatch.setattr(
        evidence_qr_service,
        "hash_qr_token",
        lambda _token: "f" * 63,
    )
    with pytest.raises(QrPersistenceError):
        generate_evidence_qr(db, evidences[0], creator)
    assert db.query(EvidenceQrCode).count() == 0


def test_missing_evidence_is_rejected(qr_database):
    db, creator, _evidences = qr_database
    missing = Evidence(
        evidence_id="MISSING-QR-EVIDENCE",
        case_id="not-used",
        original_filename="missing.txt",
        stored_filename="missing.sdems",
        file_type="text/plain",
        file_size=0,
        sha256_hash="0" * 64,
        uploaded_by=creator.email,
    )

    with pytest.raises(EvidenceNotFoundError):
        generate_evidence_qr(db, missing, creator)
