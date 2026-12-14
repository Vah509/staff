from sqlmodel import Session, create_engine, select

from app import refs
from app.database import init_db
from app.models import Person, Ref


def test_sync_usage_and_delete_rule(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path}/r.db")
    init_db(engine)
    monkeypatch.setattr(refs.review, "engine", engine)
    with Session(engine) as s:
        s.add(Person(rnokpp="1", surname="Тест", name="Т", current={"rezerv.rank": "Солдат"}))
        s.commit()
        refs.sync(s, "rank")
        refs.sync(s, "rank")
        rank = s.exec(select(Ref)).one()
        assert [p.surname for p in refs.used_by(s, rank)] == ["Тест"]
        rid = rank.id
    refs.change(None, "rank", "save", rid, "Солдат резерву", "рядовий", "", 0)
    with Session(engine) as s:
        rank = s.get(Ref, rid)
        assert rank.aliases == "Солдат" and refs.used_by(s, rank)
        s.add(Ref(kind="rank", name="Майор"))
        s.commit()
        spare = s.exec(select(Ref).where(Ref.name == "Майор")).one().id
    refs.change(None, "rank", "delete", spare, "", "", "", 0)
    with Session(engine) as s:
        assert s.get(Ref, spare) is None and s.get(Ref, rid)


def test_options_list(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path}/o.db")
    init_db(engine)
    monkeypatch.setattr(refs.review, "engine", engine)
    with Session(engine) as s:
        s.add(Person(rnokpp="1", surname="Тест", name="Т", current={"oberig.tck": "ТЦК А"}))
        s.commit()
    assert [r["name"] for r in refs.options("tck")] == ["ТЦК А"]
