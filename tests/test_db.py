from app.database import _normalize, db_status


def test_normalize_postgres_scheme():
    assert _normalize("postgres://u:p@h/d") == "postgresql://u:p@h/d"
    assert _normalize("sqlite:///x.db") == "sqlite:///x.db"


def test_db_status_sqlite():
    assert db_status()["ok"] is True
