import uuid

import pytest
from sqlalchemy import Uuid, create_engine
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import Session

import app.models
from app.database.base import Base
from app.models.audit_log import AuditAction, AuditLog
from app.models.user import User
from app.schemas.audit import AuditLogDTO


@pytest.fixture
def db_session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(
        engine,
        tables=[User.__table__, AuditLog.__table__],
    )
    with Session(engine) as session:
        yield session
    engine.dispose()


def test_user_id_and_all_user_foreign_keys_use_native_uuid():
    user_id_type = User.__table__.c.id.type
    assert isinstance(user_id_type, Uuid)
    assert user_id_type.as_uuid is False
    assert user_id_type.compile(dialect=postgresql.dialect()) == "UUID"

    user_foreign_keys = [
        column
        for table in Base.metadata.tables.values()
        for column in table.columns
        if any(fk.column.table.name == "users" for fk in column.foreign_keys)
    ]
    assert user_foreign_keys
    for column in user_foreign_keys:
        assert isinstance(column.type, Uuid), f"{column} is not UUID typed"
        assert column.type.compile(dialect=postgresql.dialect()) == "UUID"


def test_user_and_associated_audit_log_round_trip(db_session: Session):
    user = User(
        full_name="Test User",
        phone="0781234567",
        hashed_password="test-hash",
    )
    db_session.add(user)
    db_session.flush()
    assert str(uuid.UUID(user.id)) == user.id

    audit = AuditLog(
        actor_user_id=user.id,
        actor_email=None,
        actor_role="user",
        action=AuditAction.USER_ROLE_CHANGED,
        entity_type="user",
        entity_id=user.id,
    )
    db_session.add(audit)
    db_session.commit()

    loaded = db_session.get(AuditLog, audit.id)
    assert loaded is not None
    assert loaded.actor_user_id == user.id
    assert loaded.action is AuditAction.USER_ROLE_CHANGED
    assert AuditLogDTO.model_validate(loaded).actor_user_id == user.id


def test_audit_log_allows_null_actor_user_id(db_session: Session):
    audit = AuditLog(
        actor_user_id=None,
        action=AuditAction.REPORT_GENERATED,
    )
    db_session.add(audit)
    db_session.commit()

    loaded = db_session.get(AuditLog, audit.id)
    assert loaded is not None
    assert loaded.actor_user_id is None
    assert AuditLogDTO.model_validate(loaded).actor_user_id is None
