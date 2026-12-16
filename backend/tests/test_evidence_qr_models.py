import pytest
from sqlalchemy import CheckConstraint, JSON, create_engine, event, inspect
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, configure_mappers
from sqlalchemy.schema import CreateIndex

from database import Base
from db_models import (
    Case,
    Evidence,
    EvidenceCollectionMetadata,
    EvidenceQrCode,
    EvidenceQrScanLog,
    User,
)
from rbac_models import Department


@pytest.fixture
def schema_session():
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
        EvidenceQrScanLog.__table__,
    ]
    Base.metadata.create_all(engine, tables=tables)

    with Session(engine) as session:
        user = User(
            email="qr-schema-test@example.test",
            full_name="QR Schema Test",
            password="not-a-real-password-hash",
            role="investigator",
            is_active=True,
        )
        department = Department(
            department_id="qr-schema-department",
            name="QR Schema Test Department",
            code="QRTEST",
            is_active=True,
        )
        session.add_all([user, department])
        session.flush()

        evidences = []
        for number in range(1, 5):
            case = Case(
                case_id=f"QR-CASE-{number}",
                case_title=f"QR schema case {number}",
                description="Isolated schema test fixture.",
                case_type="Test",
                department_id=department.department_id,
                created_by=user.email,
                status="Open",
            )
            evidence = Evidence(
                evidence_id=f"QR-EVD-{number}",
                case_id=case.case_id,
                original_filename=f"evidence-{number}.txt",
                stored_filename=f"evidence-{number}.sdems",
                file_type="text/plain",
                file_size=4,
                sha256_hash="0" * 64,
                uploaded_by=user.email,
                status="Collected",
            )
            session.add_all([case, evidence])
            evidences.append(evidence)
        session.commit()

        yield session, user, evidences

    engine.dispose()


def test_qr_models_register_relationships_constraints_and_postgres_index():
    configure_mappers()

    expected_tables = {
        "evidence_qr_codes",
        "evidence_collection_metadata",
        "evidence_qr_scan_logs",
    }
    assert expected_tables.issubset(Base.metadata.tables)

    assert "evidence_records" in inspect(Case).relationships
    assert "case" in inspect(Evidence).relationships
    assert "qr_codes" in inspect(Evidence).relationships
    assert "collection_metadata" in inspect(Evidence).relationships
    assert "qr_scan_logs" in inspect(Evidence).relationships
    assert "created_evidence_qr_codes" in inspect(User).relationships
    assert "created_evidence_collection_metadata" in inspect(User).relationships
    assert "evidence_qr_scans" in inspect(User).relationships

    qr_table = EvidenceQrCode.__table__
    assert qr_table.c.token_hash.nullable is False
    assert "token" not in qr_table.c
    assert any(
        constraint.name == "uq_evidence_qr_codes_token_hash"
        for constraint in qr_table.constraints
    )
    qr_check_names = {
        constraint.name
        for constraint in qr_table.constraints
        if isinstance(constraint, CheckConstraint)
    }
    assert "ck_evidence_qr_codes_token_hash_length" in qr_check_names
    assert next(iter(qr_table.c.evidence_id.foreign_keys)).target_fullname == (
        "evidence.evidence_id"
    )
    assert next(iter(qr_table.c.created_by.foreign_keys)).target_fullname == (
        "users.email"
    )
    active_index = next(
        index
        for index in qr_table.indexes
        if index.name == "uq_evidence_qr_codes_one_active_per_evidence"
    )
    index_sql = str(
        CreateIndex(active_index).compile(dialect=postgresql.dialect())
    )
    assert "UNIQUE INDEX" in index_sql
    assert "WHERE status = 'Active'" in index_sql
    sqlite_index_sql = str(
        CreateIndex(active_index).compile(dialect=sqlite.dialect())
    )
    assert "WHERE status = 'Active'" in sqlite_index_sql

    metadata_table = EvidenceCollectionMetadata.__table__
    assert "uploaded_at" not in metadata_table.c
    assert isinstance(EvidenceQrScanLog.__table__.c.request_context.type, JSON)
    metadata_check_names = {
        constraint.name
        for constraint in metadata_table.constraints
        if isinstance(constraint, CheckConstraint)
    }
    assert {
        "ck_evidence_collection_metadata_latitude",
        "ck_evidence_collection_metadata_longitude",
        "ck_evidence_collection_metadata_coordinate_pair",
        "ck_evidence_collection_metadata_accuracy",
        "ck_evidence_collection_metadata_location_source",
        "ck_evidence_collection_metadata_gps_coordinates",
    }.issubset(metadata_check_names)

    scan_table = EvidenceQrScanLog.__table__
    assert {
        foreign_key.target_fullname
        for column in scan_table.columns
        for foreign_key in column.foreign_keys
    } == {
        "evidence_qr_codes.qr_id",
        "evidence.evidence_id",
        "users.email",
    }


def test_collection_metadata_constraints_and_scan_log_support_anonymous_denials(
    schema_session,
):
    session, user, evidences = schema_session
    uploaded_at = evidences[0].uploaded_at

    valid_metadata = EvidenceCollectionMetadata(
        evidence=evidences[0],
        latitude=51.507351,
        longitude=-0.127758,
        location_accuracy=6.5,
        location_source="GPS",
        collected_at=uploaded_at,
        created_by=user.email,
    )
    session.add(valid_metadata)
    session.flush()
    assert valid_metadata.uploaded_at == uploaded_at

    invalid_metadata = [
        EvidenceCollectionMetadata(
            evidence_id=evidences[1].evidence_id,
            latitude=91,
            longitude=10,
            location_source="GPS",
            created_by=user.email,
        ),
        EvidenceCollectionMetadata(
            evidence_id=evidences[2].evidence_id,
            latitude=10,
            longitude=181,
            location_source="Manual",
            created_by=user.email,
        ),
        EvidenceCollectionMetadata(
            evidence_id=evidences[3].evidence_id,
            location_source="GPS",
            created_by=user.email,
        ),
    ]
    for metadata in invalid_metadata:
        session.add(metadata)
        with pytest.raises(IntegrityError):
            session.flush()
        session.rollback()

    anonymous_denial = EvidenceQrScanLog(
        access_result="Denied",
        denial_reason="invalid_token",
        request_context={"client_kind": "web"},
    )
    session.add(anonymous_denial)
    session.commit()

    assert anonymous_denial.scanned_by is None
    assert anonymous_denial.qr_id is None
    assert anonymous_denial.evidence_id is None
    assert anonymous_denial.request_context == {"client_kind": "web"}


def test_active_qr_index_allows_history_but_rejects_two_active_records(
    schema_session,
):
    session, user, evidences = schema_session
    active = EvidenceQrCode(
        evidence_id=evidences[0].evidence_id,
        token_hash="a" * 64,
        created_by=user.email,
        status="Active",
    )
    session.add(active)
    session.commit()

    competing_active = EvidenceQrCode(
        evidence_id=evidences[0].evidence_id,
        token_hash="b" * 64,
        created_by=user.email,
        status="Active",
    )
    session.add(competing_active)
    with pytest.raises(IntegrityError):
        session.flush()
    session.rollback()

    revoked_history = EvidenceQrCode(
        evidence_id=evidences[0].evidence_id,
        token_hash="c" * 64,
        created_by=user.email,
        status="Revoked",
    )
    session.add(revoked_history)
    session.commit()
