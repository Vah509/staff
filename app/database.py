# DATABASE_URL: Railway -> PostgreSQL, ПК и тесты -> SQLite (по умолчанию local.db).
import os
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect
from sqlmodel import Session, create_engine, text


def _normalize(url: str) -> str:
    # SQLAlchemy 2 не понимает схему postgres://
    if url.startswith("postgres://"):
        return "postgresql://" + url[len("postgres://"):]
    return url


DATABASE_URL = _normalize(os.environ.get("DATABASE_URL", "sqlite:///./local.db"))
IS_SQLITE = DATABASE_URL.startswith("sqlite")
engine = create_engine(
    DATABASE_URL,
    echo=False,
    pool_pre_ping=True,
    connect_args={"check_same_thread": False} if IS_SQLITE else {},
)


def init_db(target=None) -> None:
    """Доводит схему базы до последней миграции."""
    config = Config()
    config.set_main_option("script_location", str(Path(__file__).parent / "migrations"))
    with (target or engine).begin() as connection:
        config.attributes["connection"] = connection
        tables = inspect(connection).get_table_names()
        if tables and "alembic_version" not in tables:
            command.stamp(config, "0001")  # база создана до миграций
        command.upgrade(config, "head")


def db_status() -> dict:
    kind = "sqlite" if IS_SQLITE else "postgresql"
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return {"ok": True, "engine": kind}
    except Exception as err:
        return {"ok": False, "engine": kind, "error": str(err)[:200]}


def get_session():
    with Session(engine) as session:
        yield session
