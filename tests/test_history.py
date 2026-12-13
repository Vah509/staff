from datetime import date

from sqlmodel import Session, create_engine, select

from app.database import init_db
from app.history import conflicts, record
from app.models import Change, Person
from app.validate import check


def test_latest_wins_and_history(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path}/h.db")
    init_db(engine)
    with Session(engine) as s:
        p = Person(rnokpp="1", surname="А", name="Б")
        s.add(p)
        s.flush()
        record(s, p, {"rank": "Солдат"}, date(2026, 5, 1), "x", "manual")
        assert conflicts(p, {"rank": "Сержант"}, date(2026, 4, 1))[0]["default"] == "keep"
        record(s, p, {"rank": "Сержант"}, date(2026, 4, 1), "x", "document")
        assert p.current["rank"] == "Солдат"
        record(s, p, {"rank": "Сержант"}, date(2026, 6, 1), "x", "document")
        s.commit()
        assert p.current["rank"] == "Сержант"
        assert [c.applied for c in s.exec(select(Change))] == [True, False, True]


def test_format_checks():
    errors, warnings = check({"surname": "А", "name": "Б", "birth_date": "2000-01-01",
                              "rnokpp": "1234567890", "vos": "12"}, None)
    assert not errors
    assert any("ВОС" in w for w in warnings) and any("РНОКПП" in w for w in warnings)
