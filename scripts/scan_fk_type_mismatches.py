"""Scan the whole SQLAlchemy model registry for UUID/VARCHAR foreign-key mismatches.

Requirement: every FK column must use the SAME database type as the referenced
PK column (e.g. `users.id` is native `uuid`, so all `users.id` FKs must be
`Uuid`, NOT `String(36)`). Prints any mismatch and exits non-zero if found.
Read-only; touches no database.

Usage:
    python scripts/scan_fk_type_mismatches.py
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import app.main  # noqa: F401  (importing app.main registers ALL models on Base.metadata)
from app.database.base import Base
from sqlalchemy.dialects import postgresql

PG = postgresql.dialect()


def _compiled(type_) -> str:
    try:
        return type_.compile(dialect=PG)
    except Exception as exc:  # pragma: no cover
        return f"<compile error: {exc}>"


def main() -> int:
    tables = Base.metadata.tables
    mismatches = []
    n_fks = 0
    for table in tables.values():
        for col in table.columns:
            for fk in col.foreign_keys:
                n_fks += 1
                ref = fk.column
                child = _compiled(col.type)
                parent = _compiled(ref.type)
                if child != parent:
                    mismatches.append(
                        (f"{table.name}.{col.name}", child, f"{ref.table.name}.{ref.name}", parent)
                    )

    print(f"registered_tables={len(tables)} foreign_keys={n_fks} mismatches={len(mismatches)}")
    for child_col, child_t, parent_col, parent_t in mismatches:
        print(f"MISMATCH {child_col}: {child_t}  ->  {parent_col}: {parent_t}")

    users_id = tables["users"].c["id"].type
    print(f"users.id type={_compiled(users_id)} as_uuid={getattr(users_id, 'as_uuid', None)}")
    return 1 if mismatches else 0


if __name__ == "__main__":
    raise SystemExit(main())
