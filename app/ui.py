"""Общее для экранов: шаблоны, версия и время деплоя."""
from datetime import datetime, timezone
from pathlib import Path

from fastapi.templating import Jinja2Templates

APP_VERSION = "v10"
# Файл пишется при сборке образа (Dockerfile); локально берётся время запуска.
BUILD_FILE = Path(__file__).parent.parent / "build_time.txt"
_started = datetime.now(timezone.utc)


def deployed_at() -> datetime:
    """Момент деплоя в UTC; в местное время его переводит браузер."""
    try:
        return datetime.fromtimestamp(int(BUILD_FILE.read_text().strip()), timezone.utc)
    except (OSError, ValueError):
        return _started


def is_test(request) -> bool:
    """Тестовый режим включён, пока пользователь сам не выключил его."""
    return request.session.get("test", True)


templates = Jinja2Templates(directory=Path(__file__).parent / "templates")
templates.env.globals.update(app_version=APP_VERSION, deployed_at=deployed_at, is_test=is_test)
