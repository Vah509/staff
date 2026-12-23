from app import telegram


def test_time_and_config(monkeypatch):
    assert telegram._time("2026-01-10T10:00:00.000Z") == "10.01.2026 12:00"
    monkeypatch.delenv("BOT_WORKER_URL", raising=False)
    assert telegram._config() is None
    monkeypatch.setenv("BOT_WORKER_URL", "https://x.example/")
    monkeypatch.setenv("BOT_SECRET", "s")
    assert telegram._config() == ("https://x.example", "s")
