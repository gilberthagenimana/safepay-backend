import argparse
import os
import sys
from sqlalchemy import text
from sqlalchemy.engine import URL

# Add the parent directory to Python path so we can import app
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.database import Base, engine
from app.main import DEV_COLUMN_PATCHES
import app.models  # noqa: F401  load all models onto Base

# NOTE (PHASE 1 safety):
# This script performs SCHEMA CHANGES (CREATE TABLE/CREATE TYPE/CREATE INDEX
# via Base.metadata.create_all, plus DEV_COLUMN_PATCHES ALTERs). It is NOT
# called by FastAPI startup. To prevent accidental execution it does nothing
# unless explicitly opted in with `--i-approve-schema-changes`.
# It does NOT drop tables, delete data, reset the DB, or run Alembic.
# Prefer a reviewed Alembic migration on a Neon NON-pooled endpoint; run this
# only on a backup/branch if at all. No SQL is executed without the flag.
#
# An approval flag ALONE is not enough (PHASE 1.1): this script additionally
# REFUSES to run against a PRODUCTION Neon POOLED DATABASE_URL (host under
# `*.neon.tech` containing `-pooler`). Use a reviewed migration on a Neon
# NON-pooled (direct) endpoint + a backup/branch. No URL/credentials printed.


def _is_production_neon_pooled(url: URL | None) -> bool:
    """True if `url` targets a Neon `*.neon.tech` POOLED (PgBouncer) endpoint.

    Does not print or expose the URL. `-pooler.` marks Neon pooled hosts;
    Neon migrations/DDL must use the DIRECT (non-pooled) `ep-...` endpoint.
    """
    host = (getattr(url, "host", None) or "").strip().lower()
    if not host:
        return False
    return host.endswith(".neon.tech") and "-pooler" in host


def run(*, allow_schema_changes: bool = False) -> None:
    if not allow_schema_changes:
        print(
            "Refusing to run schema changes. Nothing was executed.\n"
            "Re-run with `--i-approve-schema-changes` to explicitly opt in."
        )
        raise SystemExit(2)

    # An approval flag alone is insufficient: refuse production Neon pooled.
    if _is_production_neon_pooled(engine.url):
        print(
            "Refusing schema changes against a production Neon POOLED endpoint. "
            "Nothing was executed.\n"
            "Use a reviewed migration on a Neon NON-pooled (direct) endpoint, "
            "with a backup/branch. DATABASE_URL was not printed."
        )
        raise SystemExit(3)

    print("Connecting to database and creating new tables...")
    Base.metadata.create_all(bind=engine)
    print("Tables created successfully.")

    print("Running DEV_COLUMN_PATCHES...")
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        for sql in DEV_COLUMN_PATCHES:
            try:
                print(f"Executing: {sql}")
                conn.execute(text(sql))
            except Exception as exc:
                print(f"Patch failed (likely already applied): {exc}")
    print("Migration complete!")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--i-approve-schema-changes",
        action="store_true",
        help="Explicitly opt in to schema changes. Without this flag nothing is executed.",
    )
    args = parser.parse_args()
    run(allow_schema_changes=args.i_approve_schema_changes)
