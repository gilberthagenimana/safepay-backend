
"""SQLAlchemy engine + session factory + FastAPI dependency."""

from __future__ import annotations

import os
from collections.abc import Generator

from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from app.config import settings


# SQLite needs check_same_thread=False when used with FastAPI.
connect_args: dict[str, object] = {}

if settings.database_url.startswith("sqlite"):
    connect_args = {"check_same_thread": False}


# SQL echo is opt-in via SQL_ECHO=1.
SQL_ECHO = os.getenv("SQL_ECHO", "").lower() in ("1", "true", "yes")


# Create SQLAlchemy engine.
engine = create_engine(
    settings.database_url,
    echo=SQL_ECHO,
    future=True,
    connect_args=connect_args,
    pool_pre_ping=True,
    pool_size=10,
    max_overflow=20,
)


# Set the PostgreSQL schema for every new database connection.
def set_postgres_search_path(dbapi_connection, connection_record):
    """Ensure PostgreSQL uses the public schema."""
    cursor = dbapi_connection.cursor()
    try:
        cursor.execute("SET search_path TO public")
    finally:
        cursor.close()


# Register the connection event only for PostgreSQL.
if settings.database_url.startswith("postgres"):
    event.listen(engine, "connect", set_postgres_search_path)


# Create database session factory.
SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
    expire_on_commit=False,
    class_=Session,
)


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency that yields a database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
