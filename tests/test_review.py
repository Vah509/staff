from pathlib import Path

from fastapi.testclient import TestClient
from sqlmodel import Session, create_engine, select

from app import intake, review
from app.database import init_db
from app.main import app
from app.models import Document, Person
from app.sources.local import LocalSource

SAMPLE = (Path(__file__).parent / "samples" / "rezerv_full.pdf").read_bytes()


def test_confirm_then_duplicate(monkeypatch, tmp_path):
    monkeypatch.setenv("LOCAL_PASSWORD", "pw")
    monkeypatch.setenv("DRIVE_ROOT_FOLDER_ID", ".")
    engine = create_engine(f"sqlite:///{tmp_path / 'db.sqlite'}")
    init_db(engine)
    disk = tmp_path / "disk"
    monkeypatch.setattr(review, "engine", engine)
    monkeypatch.setattr(review, "get_source", lambda: LocalSource(disk))
    c = TestClient(app)
    c.post("/login/local", data={"password": "pw"})
    c.get("/review")
    inbox = disk / "Тест" / "Входящие"
    (inbox / "a.pdf").write_bytes(SAMPLE)
    fid = "Тест/Входящие/a.pdf"
    page = c.get("/review/file", params={"id": fid}).text
    assert "Тестенко-Приклад" in page and "Підтвердити" in page
    png = c.get("/review/page", params={"id": fid})
    assert png.content.startswith(b"\x89PNG")
    assert c.get("/review/page", params={"id": fid, "n": 9}).status_code == 404
    form = {k: review._shown(k, v) for k, v in review.parse(inbox / "a.pdf").values.items()}
    form.update(id=fid, mode="test", action="confirm")
    assert "Оберіть склад" in c.post("/review/file", data=form).text
    assert (inbox / "a.pdf").exists()
    form.update(composition="рядовий", army="ні")
    assert "Збережено" in c.post("/review/file", data=form).text
    saved = disk / "Тест" / "особові справи" / "Тестенко-Приклад_Т_Т" / "01_02_26_Рез+_Тестенко-Приклад_Т_Т.pdf"
    assert saved.exists() and not (inbox / "a.pdf").exists()

    (inbox / "a.pdf").write_bytes(SAMPLE)
    page = c.get("/review/file", params={"id": fid}).text
    assert "уже є в базі" in page and "<fieldset disabled>" in page and 'value="reject"' not in page
    c.post("/review/file", data={"id": fid, "mode": "test", "action": "duplicate"})
    assert (disk / "Тест" / "Дублікати" / "a.pdf").exists()
    assert "Тестенко" in c.get("/people").text
    assert "Солдат" in c.get("/people/1").text
    c.post("/people/1", data={"rezerv.rank": "Сержант", "on": "2026-06-01", "note": "тест"})
    card = c.get("/people/1").text
    assert "Сержант" in card and "🕘" in card
    assert c.get("/documents/1").status_code == 200
    assert c.get("/documents/1/pdf").content.startswith(b"%PDF")
    (inbox / "junk.pdf").write_bytes(b"x")
    c.post("/review/delete", data={"id": "Тест/Входящие/junk.pdf", "mode": "test"})
    assert not (inbox / "junk.pdf").exists() and (disk / ".trash" / "junk.pdf").exists()
    with Session(engine) as s:
        assert len(s.exec(select(Person)).all()) == 1
        assert sorted(d.status for d in s.exec(select(Document))) == ["confirmed", "duplicate"]


def test_folder_name_collision():
    taken = {"тест_і_п"}
    assert intake.person_folder("Тест", "Іван", "Петрович", taken) == "Тест_Ів_Пе"


def test_block_choice():
    found = [{"key": "vos", "old": "1", "new": "2", "since": "2026-01-01", "source": "document", "default": "new"}]
    blocks = {"Облік": {"i": 2, "items": found, "default": "new"}}
    assert review._picks(blocks, {})[1]
    assert review._picks(blocks, {"ok_2": "on"}) == ({"vos": "new"}, [])
    assert review._picks(blocks, {"ok_2": "on", "block_2": "keep"})[0] == {"vos": "keep"}


def test_every_field_has_a_group():
    grouped = {key for _, fields in review.GROUPS for key, _ in fields}
    assert set(review.TITLES) <= grouped
