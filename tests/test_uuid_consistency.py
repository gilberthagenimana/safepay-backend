"""UUID consistency across models, Pydantic schemas, JWT auth, and audit writing.

`users.id` is a native `UUID` column (`sqlalchemy.Uuid(as_uuid=False)`): the
database type is `uuid`, the Python type stays `str`. Every foreign key that
references `users.id` must use the same `Uuid(as_uuid=False)` type so
PostgreSQL will accept `FOREIGN KEY(...) REFERENCES users(id)`, and UUID
values must flow through JWT `sub`, auth dependencies, Pydantic DTOs, and
audit-log rows as strings.
"""

from __future__ import annotations

import uuid

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

import app.models  # noqa: F401  (register every model on Base.metadata)
from app.auth.dependencies import _load_user
from app.database.base import Base
from app.models.audit_log import AuditAction, AuditLog
from app.models.user import User
from app.schemas.audit import AuditLogDTO
from app.schemas.user import UserResponse
from app.services.audit import log_audit
from app.services.security import create_access_token, decode_access_token


@pytest.fixture
def db_session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[User.__table__, AuditLog.__table__])
    with Session(engine) as session:
        yield session
    engine.dispose()


def _make_user(db: Session) -> User:
    user = User(
        full_name="UUID Test",
        email="uuid.test@example.com",
        phone="0781234567",
        hashed_password="not-a-real-hash",
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def test_create_user_assigns_uuid_string_pk(db_session: Session):
    user = _make_user(db_session)
    assert isinstance(user.id, str)
    assert str(uuid.UUID(user.id)) == user.id  # canonical UUID string
    # Pydantic schema reads the ORM object without type errors
    dto = UserResponse.model_validate(user)
    assert dto.id == user.id


def test_create_read_and_nullable_audit_log(db_session: Session):
    user = _make_user(db_session)

    log_audit(
        db_session,
        actor=user,
        action=AuditAction.USER_ROLE_CHANGED,
        entity_type="user",
        entity_id=user.id,
    )
    db_session.commit()

    rows = db_session.query(AuditLog).all()
    assert len(rows) == 1
    loaded = rows[0]
    assert loaded.actor_user_id == user.id
    assert AuditLogDTO.model_validate(loaded).actor_user_id == user.id

    # nullable actor_user_id: system action with no actor
    log_audit(db_session, actor=None, action=AuditAction.REPORT_GENERATED)
    db_session.commit()
    nulls = [r for r in db_session.query(AuditLog).all() if r.actor_user_id is None]
    assert len(nulls) == 1
    assert AuditLogDTO.model_validate(nulls[0]).actor_user_id is None


def test_jwt_sub_round_trips_uuid_and_auth_loads_user(db_session: Session):
    user = _make_user(db_session)

    token, _ = create_access_token(subject=user.id, role=user.role)
    payload = decode_access_token(token)
    assert payload["sub"] == user.id
    assert str(uuid.UUID(payload["sub"])) == payload["sub"]

    loaded = _load_user(db_session, payload)
    assert loaded.id == user.id


def test_auth_rejects_invalid_uuid_sub(db_session: Session):
    _make_user(db_session)
    with pytest.raises(HTTPException) as exc_info:
        _load_user(db_session, {"sub": "not-a-uuid"})
    assert exc_info.value.status_code == 401

    # a syntactically valid UUID that doesn't exist is also rejected
    with pytest.raises(HTTPException) as exc_info2:
        _load_user(db_session, {"sub": str(uuid.uuid4())})
    assert exc_info2.value.status_code == 401

    # missing sub
    with pytest.raises(HTTPException):
        _load_user(db_session, {})
