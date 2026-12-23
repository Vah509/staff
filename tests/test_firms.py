from datetime import date

from sqlmodel import Session, create_engine, select

from app import firms, people
from app.database import init_db
from app.models import Official, Person, User


def test_acting_by_date():
    old = Official(id=1, firm_id=1, role="director", full_name="А", since=date(2025, 1, 1))
    new = Official(id=2, firm_id=1, role="director", full_name="Б", since=date(2026, 3, 1))
    assert firms.acting([new, old], date(2026, 2, 28))["director"] is old
    assert firms.acting([new, old], date(2026, 3, 1))["director"] is new
    assert firms.acting([old], date(2024, 1, 1)) == {}


def test_nick(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path}/f.db")
    init_db(engine)
    monkeypatch.setattr(firms.review, "engine", engine)
    with Session(engine) as s:
        s.add(User(email="a@example.com"))
        s.commit()
        uid = s.exec(select(User)).one().id
    assert firms.nick("a@example.com") == "a@example.com"
    firms.save_user(uid, " Оля ")
    assert firms.nick("a@example.com") == "Оля"


def test_ukrainian_order():
    rows = [Person(rnokpp=str(i), surname=n, name="Т") for i, n in enumerate(["Яр", "Іваненко", "Ера", "Єва", "Жук"])]
    assert [p.surname for p in sorted(rows, key=people._order)] == ["Ера", "Єва", "Жук", "Іваненко", "Яр"]
