"""Подключение Google Диска проектного аккаунта и проверка рабочей папки."""
import os
from datetime import datetime, timezone

from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse
from sqlmodel import Session

from app.auth import oauth
from app.crypto import decrypt, encrypt
from app.database import engine
from app.models import DriveAuth
from app.sources.base import Source, ensure_folder
from app.sources.gdrive import FOLDER_MIME, DriveAuthError, DriveError, GoogleDriveSource
from app.ui import templates

SCOPE = "openid email https://www.googleapis.com/auth/drive"
SUBFOLDERS = ["Входящие", "Обработано", "Ошибки", "Отчёты"]
TEST_FOLDER = "Тест"
router = APIRouter(prefix="/drive")

if os.environ.get("GOOGLE_CLIENT_ID") and os.environ.get("GOOGLE_CLIENT_SECRET"):
    oauth.register(
        name="drive",
        client_id=os.environ["GOOGLE_CLIENT_ID"],
        client_secret=os.environ["GOOGLE_CLIENT_SECRET"],
        server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
        client_kwargs={"scope": SCOPE},
    )


def save_auth(email: str, refresh_token: str) -> None:
    with Session(engine) as s:
        row = s.get(DriveAuth, 1)
        if row:
            row.account_email = email
            row.refresh_token_enc = encrypt(refresh_token)
            row.updated_at = datetime.now(timezone.utc)
        else:
            row = DriveAuth(id=1, account_email=email, refresh_token_enc=encrypt(refresh_token))
        s.add(row)
        s.commit()


def load_auth() -> tuple[str, str] | None:
    try:
        with Session(engine) as s:
            row = s.get(DriveAuth, 1)
            return (row.account_email, decrypt(row.refresh_token_enc)) if row else None
    except Exception:  # нет таблицы или сменился ключ шифрования: считаем, что не подключено
        return None


def prepare_folders(source: Source, root: str) -> dict[str, dict[str, str]]:
    """Рабочие и тестовые подпапки; повторный вызов ничего не дублирует."""
    trees = {"work": root, "test": ensure_folder(source, root, TEST_FOLDER)}
    return {mode: {n: ensure_folder(source, top, n) for n in SUBFOLDERS} for mode, top in trees.items()}


def get_source() -> GoogleDriveSource | None:
    auth = load_auth()
    if not auth:
        return None
    return GoogleDriveSource(os.environ["GOOGLE_CLIENT_ID"], os.environ["GOOGLE_CLIENT_SECRET"], auth[1])


def _page(request: Request, **extra):
    auth = load_auth()
    ctx = {
        "account": auth[0] if auth else None,
        "root_set": bool(os.environ.get("DRIVE_ROOT_FOLDER_ID", "").strip()),
        "can_connect": oauth.create_client("drive") is not None,
        "msg": "",
        "detail": "",
        "result": None,
        "bot_ready": bool(os.environ.get("BOT_WORKER_URL", "").strip() and os.environ.get("BOT_SECRET", "").strip()),
        **extra,
    }
    return templates.TemplateResponse(request, "drive.html", ctx)


@router.get("")
def drive_page(request: Request, msg: str = ""):
    return _page(request, msg=msg)


@router.get("/connect")
async def drive_connect(request: Request):
    client = oauth.create_client("drive")
    if client is None:
        return RedirectResponse("/drive?msg=noclient", status_code=303)
    base = os.environ.get("PUBLIC_URL", "").rstrip("/")
    redirect_uri = f"{base}/drive/callback" if base else str(request.url_for("drive_callback"))
    hint = os.environ.get("DRIVE_ACCOUNT", "")
    extra = {"login_hint": hint} if hint else {}
    return await client.authorize_redirect(request, redirect_uri, access_type="offline", prompt="consent", **extra)


@router.get("/callback", name="drive_callback")
async def drive_callback(request: Request):
    client = oauth.create_client("drive")
    if client is None:
        return RedirectResponse("/drive?msg=noclient", status_code=303)
    try:
        token = await client.authorize_access_token(request)
    except Exception:
        return RedirectResponse("/drive?msg=oauth", status_code=303)
    email = ((token.get("userinfo") or {}).get("email") or "").lower()
    expected = os.environ.get("DRIVE_ACCOUNT", "").strip().lower()
    if expected and email != expected:
        return RedirectResponse("/drive?msg=wrongaccount", status_code=303)
    refresh = token.get("refresh_token")
    if not refresh:
        return RedirectResponse("/drive?msg=norefresh", status_code=303)
    try:
        save_auth(email, refresh)
    except Exception:
        return RedirectResponse("/drive?msg=savefail", status_code=303)
    return RedirectResponse("/drive?msg=connected", status_code=303)


@router.post("/setup")
def drive_setup(request: Request):
    source = get_source()
    root = os.environ.get("DRIVE_ROOT_FOLDER_ID", "").strip()
    if source is None:
        return _page(request, msg="notconnected")
    if not root:
        return _page(request, msg="noroot")
    try:
        info = source.get_file(root)
        if info.get("mimeType") != FOLDER_MIME or info.get("trashed"):
            return _page(request, msg="badroot")
        folders = prepare_folders(source, root)
        inbox = {m: sum(not f.is_folder for f in source.list(ids["Входящие"])) for m, ids in folders.items()}
    except DriveAuthError:
        return _page(request, msg="reauth")
    except DriveError as err:
        return _page(request, msg="error", detail=str(err))
    return _page(request, msg="ok", result={"root": info["name"], "folders": SUBFOLDERS, "test": TEST_FOLDER, "inbox": inbox})


@router.post("/disconnect")
def drive_disconnect():
    with Session(engine) as s:
        row = s.get(DriveAuth, 1)
        if row:
            s.delete(row)
            s.commit()
    return RedirectResponse("/drive?msg=disconnected", status_code=303)
