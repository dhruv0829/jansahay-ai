"""Copy a local SQLite JanSahay database into an empty PostgreSQL database.

Set DATABASE_URL to the PostgreSQL target and optionally SOURCE_SQLITE_PATH to
the SQLite file. The script preserves primary keys and password hashes, refuses
partially populated targets, and can be rerun after a successful migration.
"""

import os
from pathlib import Path

from sqlalchemy import MetaData, Table, create_engine, func, select, text

from app.database.session import Base, engine as target_engine, ensure_schemas
from app.models import models as _models  # noqa: F401 - register every mapped table


def _qualified_name(table):
    return f"{table.schema}.{table.name}" if table.schema else table.name


def migrate(source_path: str | None = None) -> dict:
    if target_engine.dialect.name != "postgresql":
        raise RuntimeError("DATABASE_URL must point to PostgreSQL for this migration.")

    sqlite_path = Path(source_path or os.getenv(
        "SOURCE_SQLITE_PATH",
        Path(__file__).resolve().parents[2] / "jansahay.db",
    )).expanduser().resolve()
    if not sqlite_path.is_file():
        raise FileNotFoundError(f"SQLite source database not found: {sqlite_path}")

    source_engine = create_engine(f"sqlite:///{sqlite_path.as_posix()}")
    source_metadata = MetaData()
    migrated_counts = {}

    try:
        with source_engine.connect() as source, target_engine.begin() as target:
            ensure_schemas(target)
            Base.metadata.create_all(bind=target)

            tables = Base.metadata.sorted_tables
            source_counts = {}
            target_counts = {}
            for table in tables:
                source_table = Table(table.name, source_metadata, autoload_with=source)
                source_counts[table.key] = source.scalar(
                    select(func.count()).select_from(source_table)
                )
                target_counts[table.key] = target.scalar(
                    select(func.count()).select_from(table)
                )

            if any(target_counts.values()):
                if target_counts == source_counts:
                    return {"status": "already_migrated", "counts": source_counts}
                raise RuntimeError(
                    "PostgreSQL target contains data and does not exactly match the SQLite source. "
                    "No rows were copied. Use a clean target or reconcile it manually."
                )

            for table in tables:
                source_table = source_metadata.tables[table.name]
                rows = source.execute(select(source_table)).mappings().all()
                common_columns = {column.name for column in table.columns} & set(source_table.columns.keys())
                if rows and common_columns:
                    payload = [
                        {key: value for key, value in row.items() if key in common_columns}
                        for row in rows
                    ]
                    target.execute(table.insert(), payload)
                migrated_counts[table.key] = len(rows)

                primary_key = next(iter(table.primary_key.columns), None)
                if primary_key is not None and primary_key.name == "id" and rows:
                    # Keep PostgreSQL's generated id sequence ahead of preserved IDs.
                    target.execute(
                        text(
                            "SELECT setval(pg_get_serial_sequence(:table_name, :column_name), "
                            "(SELECT MAX(id) FROM \"" + table.schema + "\".\"" + table.name
                            + "\"), true)"
                        ),
                        {"table_name": _qualified_name(table), "column_name": "id"},
                    )

        return {"status": "migrated", "source": str(sqlite_path), "counts": migrated_counts}
    finally:
        source_engine.dispose()


if __name__ == "__main__":
    print(migrate())
