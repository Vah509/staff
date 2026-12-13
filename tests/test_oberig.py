from pathlib import Path

from app.parsers.detect import parse
from app.review import _filled

SAMPLES = Path(__file__).parent / "samples"


def test_detect_and_parse_oberig():
    doc = parse(SAMPLES / "oberig_full.pdf")
    assert doc.doc_type == "oberig" and not doc.missing_fields
    v = doc.values
    assert (v["surname"], v["name"], v["patronymic"]) == ("Зразок", "Іван", "Петрович")
    assert v["rnokpp"] == "1234567890" and v["birth_date"] == "1990-02-01"
    assert v["registration_address"] == "м. Тестове, вул. Вигадана, б. 1, кв. 2"
    assert "111111" in v["foreign_passport"] and "222222" in v["foreign_passport"]
    assert _filled(doc, {**v, "rank": ""}).get("rank") is None


def test_detect_rezerv():
    assert parse(SAMPLES / "rezerv_full.pdf").doc_type == "rezerv"


def test_sources_are_separate():
    from app.history import scoped

    assert scoped({"phone": "1", "rnokpp": "2"}, "oberig") == {"oberig.phone": "1", "rnokpp": "2"}


def test_migration_splits_old_data(tmp_path):
    import json
    import sqlalchemy as sa
    from alembic import command
    from alembic.config import Config

    url = f"sqlite:///{tmp_path}/m.db"
    cfg = Config()
    cfg.set_main_option("script_location", str(Path(__file__).parent.parent / "app" / "migrations"))
    db = sa.create_engine(url)

    def up(rev):
        with db.begin() as con:
            cfg.attributes["connection"] = con
            command.upgrade(cfg, rev)

    up("0004")
    cols = {c["name"]: c for c in sa.inspect(db).get_columns("person")}
    row = {n: 0 for n, c in cols.items() if not c["nullable"]}
    row.update(id=1, current=json.dumps({"rank": "Солдат", "surname": "Т"}), dates=json.dumps({"rank": ["2026-01-01", "document"]}))
    with db.begin() as con:
        con.execute(sa.text(f"insert into person ({','.join(row)}) values ({','.join(':' + k for k in row)})"), row)
    up("head")
    with db.connect() as con:
        current = json.loads(con.execute(sa.text("select current from person")).scalar())
    assert current == {"rezerv.rank": "Солдат", "surname": "Т"}
