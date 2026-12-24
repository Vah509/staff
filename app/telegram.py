"""Telegram-бот: налаштування, прив'язка і перенесення файлів із Cloudflare у «Вхідні»."""
import os
import re
import secrets
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import httpx
from fastapi import APIRouter, Form, Request
from fastapi.responses import RedirectResponse

from app.drive import _page as settings_page, get_source
from app.firms import nick
from app.sources.gdrive import DriveAuthError, DriveError
from app.ui import is_test, templates
from app.upload import free_name, inbox_folder

router = APIRouter(prefix="/telegram")


class BotError(Exception):
    pass


def _config():
    url = os.environ.get("BOT_WORKER_URL", "").strip().rstrip("/")
    secret = os.environ.get("BOT_SECRET", "").strip()
    return (url, secret) if url and secret else None


def worker(path: str, body: dict | None = None, params: dict | None = None):
    url, secret = _config()
    try:
        r = httpx.request("GET" if body is None else "POST", url + path, json=body, params=params,
                          headers={"Authorization": f"Bearer {secret}"}, timeout=30)
        r.raise_for_status()
    except httpx.HTTPError as err:
        raise BotError(f"Cloudflare не відповідає: {type(err).__name__}. Перевірте адресу та пароль зв’язку.")
    return r.content if path == "/api/file" else r.json()


def telegram(token: str, method: str, body: dict | None = None) -> dict:
    try:
        r = httpx.post(f"https://api.telegram.org/bot{token}/{method}", json=body or {}, timeout=30).json()
    except (httpx.HTTPError, ValueError):  # текст помилки містить токен, не показуємо його
        raise BotError("Telegram не відповідає")
    if not r.get("ok"):
        raise BotError(f"Telegram: {r.get('description', 'помилка')}")
    return r["result"]


def _time(iso: str | None) -> str:
    if not iso:
        return ""
    moment = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    return moment.astimezone(ZoneInfo("Europe/Kyiv")).strftime("%d.%m.%Y %H:%M")


def _expired(received: str) -> bool:
    """Незабраний файл Cloudflare видаляє через 30 днів, а запис у журналі лишається."""
    moment = datetime.fromisoformat(received.replace("Z", "+00:00"))
    return datetime.now(timezone.utc) - moment > timedelta(days=30)


def _page(request: Request, msg: str = "", error: str = ""):
    ctx = {"ready": bool(_config()), "waiting": [], "log": [], "msg": msg, "error": error,
           "bot": "", "test": is_test(request)}
    if ctx["ready"]:
        try:
            state = worker("/api/state")
            ctx["waiting"] = state["files"]
            ctx["log"] = [{**x, "by": nick(x["by"]), "received": _time(x["received"]),
                           "downloaded": _time(x.get("downloaded"))}
                          for x in sorted(state["log"], key=lambda x: x["received"], reverse=True)
                          if x.get("downloaded") or not _expired(x["received"])]
        except BotError as err:
            ctx["error"] = error or str(err)
    return templates.TemplateResponse(request, "telegram.html", ctx)


@router.get("")
def page(request: Request):
    return _page(request)


@router.post("/connect")
def connect(request: Request, token: str = Form(...)):
    if not _config():
        return settings_page(request)
    url, secret = _config()
    if not re.fullmatch(r"[A-Za-z0-9_-]{16,256}", secret):
        return settings_page(request, tg_error="Пароль зв’язку: від 16 знаків, тільки латинські літери, цифри, «-» та «_».")
    token = token.strip()
    try:
        bot = telegram(token, "getMe")
        worker("/api/config", {"token": token})
        telegram(token, "setWebhook", {"url": url + "/tg", "secret_token": secret,
                                       "allowed_updates": ["message", "callback_query"]})
    except BotError as err:
        return settings_page(request, tg_error=str(err))
    request.session["bot"] = bot["username"]
    return settings_page(request, tg_msg=f"Бота @{bot['username']} підключено.")


@router.post("/link")
def link(request: Request, bot: str = Form(...)):
    bot = bot.strip().lstrip("@")
    if not _config() or not re.fullmatch(r"\w{5,32}", bot):
        return settings_page(request, tg_error="Вкажіть ім’я бота, наприклад my_staff_bot")
    code = secrets.token_urlsafe(12)
    try:
        worker("/api/code", {"code": code, "email": request.session.get("email", "")})
    except BotError as err:
        return settings_page(request, tg_error=str(err))
    return RedirectResponse(f"https://t.me/{bot}?start={code}", 303)


@router.post("/fetch")
def fetch(request: Request, mode: str = Form(...)):
    source, root = get_source(), os.environ.get("DRIVE_ROOT_FOLDER_ID", "").strip()
    if not _config():
        return _page(request)
    if source is None or not root:
        return _page(request, error="Google Диск не налаштовано")
    done, error = [], ""
    try:
        files = worker("/api/state")["files"]
        inbox = inbox_folder(source, root, mode != "work")
        taken = {x.name.casefold() for x in source.list(inbox)}
        try:
            for f in files:
                name = free_name(f["name"].replace("/", "_"), taken)
                source.upload(inbox, name, worker("/api/file", params={"id": f["id"]}), "application/pdf")
                taken.add(name.casefold())
                done.append(f["id"])
        finally:  # з Cloudflare видаляється тільки те, що вже на Диску
            if done:
                worker("/api/done", {"ids": done})
    except DriveAuthError:
        error = "Доступ до Диска минув. Підключіть його знову."
    except (DriveError, BotError) as err:
        error = str(err)
    return _page(request, f"Отримано файлів: {len(done)}" if done else "" if error else "Нових файлів немає", error)
