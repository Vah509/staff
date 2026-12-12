from fastapi.testclient import TestClient

from app import upload
from app.main import app
from app.sources.local import LocalSource

PDF = ("files", ("a.pdf", b"%PDF-1.4 test", "application/pdf"))


def client(monkeypatch, tmp_path):
    monkeypatch.setenv("LOCAL_PASSWORD", "pw")
    monkeypatch.setenv("DRIVE_ROOT_FOLDER_ID", ".")
    monkeypatch.setattr(upload, "get_source", lambda: LocalSource(tmp_path))
    c = TestClient(app)
    c.post("/login/local", data={"password": "pw"})
    return c


def test_upload_goes_to_test_or_work_folder(monkeypatch, tmp_path):
    c = client(monkeypatch, tmp_path)
    bad = ("files", ("b.pdf", b"hello", "application/pdf"))
    html = c.post("/upload", data={"mode": "test"}, files=[PDF, bad]).text
    assert "Завантажено: 1" in html and "це не PDF" in html
    assert (tmp_path / "Тест" / "Входящие" / "a.pdf").exists()
    assert not (tmp_path / "Входящие").exists()
    c.post("/upload", data={"mode": "work"}, files=[PDF])
    assert (tmp_path / "Входящие" / "a.pdf").exists()


def test_upload_closed_without_login():
    c = TestClient(app, follow_redirects=False)
    assert c.post("/upload", data={"mode": "test"}, files=[PDF]).status_code == 303


def test_same_name_gets_index(monkeypatch, tmp_path):
    c = client(monkeypatch, tmp_path)
    c.post("/upload", data={"mode": "test"}, files=[PDF, PDF])
    html = c.post("/upload", data={"mode": "test"}, files=[PDF]).text
    names = sorted(p.name for p in (tmp_path / "Тест" / "Входящие").iterdir())
    assert names == ["a (1).pdf", "a (2).pdf", "a.pdf"]
    assert "збережено як «a (2).pdf»" in html
    assert upload.free_name("A.pdf", {"a.pdf"}) == "A (1).pdf"
