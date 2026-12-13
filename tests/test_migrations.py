from sqlalchemy import create_engine, inspect
from sqlmodel import SQLModel

from app.database import init_db


def test_fresh_and_pre_migration_database(tmp_path):
    fresh = create_engine(f"sqlite:///{tmp_path}/fresh.db")
    init_db(fresh)
    init_db(fresh)
    tables = set(inspect(fresh).get_table_names())
    assert set(SQLModel.metadata.tables) <= tables

    old = create_engine(f"sqlite:///{tmp_path}/old.db")
    first = [t for n, t in SQLModel.metadata.tables.items() if n not in ("person", "document", "change")]
    SQLModel.metadata.create_all(old, tables=first)
    init_db(old)
    assert {"person", "document", "alembic_version"} <= set(inspect(old).get_table_names())
