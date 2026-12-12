from fastapi.testclient import TestClient

from app import ui
from app.drive import SUBFOLDERS, TEST_FOLDER, prepare_folders
from app.main import app
from app.sources.local import LocalSource


def test_prepare_folders_twice(tmp_path):
    source = LocalSource(tmp_path)
    assert prepare_folders(source, "") == prepare_folders(source, "")
    for name in SUBFOLDERS:
        assert (tmp_path / name).is_dir() and (tmp_path / TEST_FOLDER / name).is_dir()


def test_menu_version_and_deploy_time(monkeypatch, tmp_path):
    build = tmp_path / "build_time.txt"
    build.write_text("1767225600")  # 01.01.2026 00:00 UTC
    monkeypatch.setattr(ui, "BUILD_FILE", build)
    monkeypatch.setenv("LOCAL_PASSWORD", "pw")
    c = TestClient(app)
    c.post("/login/local", data={"password": "pw"})
    for path in ("/", "/drive"):
        html = c.get(path).text
        assert "Google Диск" in html and "Вийти" in html
        assert ui.APP_VERSION in html and "2026-01-01T00:00:00+00:00" in html


def test_test_mode_toggle(monkeypatch):
    monkeypatch.setenv("LOCAL_PASSWORD", "pw")
    c = TestClient(app)
    c.post("/login/local", data={"password": "pw"})
    assert "Тест ✓" in c.get("/").text
    assert "Тест вимк." in c.post("/mode", data={"back": "/"}).text
    assert "Тест ✓" in c.post("/mode", data={"back": "https://example.com"}).text
