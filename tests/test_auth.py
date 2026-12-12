from fastapi.testclient import TestClient

from app.auth import is_allowed
from app.main import app


def client():
    return TestClient(app, follow_redirects=False)


def test_health_is_open():
    assert client().get("/health").status_code == 200
    assert client().get("/privacy").status_code == 200


def test_pages_closed_without_login():
    for path in ("/", "/health/db"):
        r = client().get(path)
        assert r.status_code == 303 and r.headers["location"] == "/login"


def test_local_password_login(monkeypatch):
    monkeypatch.setenv("LOCAL_PASSWORD", "pw")
    c = client()
    assert c.post("/login/local", data={"password": "bad"}).headers["location"] == "/login?error=password"
    assert c.get("/").status_code == 303
    assert c.post("/login/local", data={"password": "pw"}).headers["location"] == "/"
    assert c.get("/").status_code == 200
    c.post("/logout")
    assert c.get("/").status_code == 303


def test_local_login_disabled_without_password(monkeypatch):
    monkeypatch.delenv("LOCAL_PASSWORD", raising=False)
    assert client().post("/login/local", data={"password": ""}).headers["location"] == "/login?error=password"


def test_allowed_emails(monkeypatch):
    monkeypatch.setenv("ALLOWED_EMAILS", "A@gmail.com, b@gmail.com")
    assert is_allowed("a@GMAIL.com") and not is_allowed("c@gmail.com") and not is_allowed("")
    monkeypatch.setenv("ALLOWED_EMAILS", "")
    assert not is_allowed("a@gmail.com")
