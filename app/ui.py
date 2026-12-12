"""Общее для экранов: шаблоны, версия и время деплоя."""
import os
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi.templating import Jinja2Templates

APP_VERSION = "v6"
# Файл пишется при сборке образа (Dockerfile); локально берётся время запуска.
BUILD_FILE = Path(__file__).parent.parent / "build_time.txt"
_started = datetime.now(timezone.utc)


def deployed_at() -> str:
    try:
        moment = datetime.fromtimestamp(int(BUILD_FILE.read_text().strip()), timezone.utc)
    except (OSError, ValueError):
        moment = _started
    zone = ZoneInfo(os.environ.get("APP_TZ", "Europe/Kyiv"))
    return moment.astimezone(zone).strftime("%d.%m.%Y %H:%M")


templates = Jinja2Templates(directory=Path(__file__).parent / "templates")
templates.env.globals.update(app_version=APP_VERSION, deployed_at=deployed_at)
