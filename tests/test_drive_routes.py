from fastapi.testclient import TestClient

from app.database import init_db
from app.drive import get_source, load_auth, save_auth
from app.main import app


def test_drive_pages_closed_without_login():
    c = TestClient(app, follow_redirects=False)
    for path in ("/drive", "/drive/connect"):
        r = c.get(path)
        assert r.status_code == 303 and r.headers["location"] == "/login"
    assert c.post("/drive/setup").status_code == 303


def test_token_storage(monkeypatch):
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "cid")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "sec")
    init_db()
    save_auth("acc@example.com", "refresh-1")
    save_auth("acc@example.com", "refresh-2")
    assert load_auth() == ("acc@example.com", "refresh-2")
    assert get_source() is not None
