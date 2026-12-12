# Вход через Google (OpenID Connect) + запасной вход по паролю для ПК.
# Закрыто всё, кроме OPEN_PATHS. Пускаем только адреса из ALLOWED_EMAILS.
import os
import secrets
from pathlib import Path

from authlib.integrations.starlette_client import OAuth
from fastapi import APIRouter, Form, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from starlette.middleware.base import BaseHTTPMiddleware

OPEN_PATHS = {"/health", "/privacy", "/login", "/login/local", "/auth/google", "/auth/callback"}
templates = Jinja2Templates(directory=Path(__file__).parent / "templates")
router = APIRouter()

oauth = OAuth()
if os.environ.get("GOOGLE_CLIENT_ID") and os.environ.get("GOOGLE_CLIENT_SECRET"):
    oauth.register(
        name="google",
        client_id=os.environ["GOOGLE_CLIENT_ID"],
        client_secret=os.environ["GOOGLE_CLIENT_SECRET"],
        server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
        client_kwargs={"scope": "openid email"},
    )


def is_allowed(email: str) -> bool:
    allowed = {e.strip().lower() for e in os.environ.get("ALLOWED_EMAILS", "").split(",") if e.strip()}
    return bool(email) and email.strip().lower() in allowed


class AuthMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        path = request.url.path
        if path in OPEN_PATHS or path.startswith("/static/") or request.session.get("email"):
            return await call_next(request)
        return RedirectResponse("/login", status_code=303)


@router.get("/login")
def login_page(request: Request, error: str = ""):
    if request.session.get("email"):
        return RedirectResponse("/", status_code=303)
    ctx = {
        "google": oauth.create_client("google") is not None,
        "local": bool(os.environ.get("LOCAL_PASSWORD")),
        "error": error,
    }
    return templates.TemplateResponse(request, "login.html", ctx)


@router.get("/auth/google")
async def auth_google(request: Request):
    client = oauth.create_client("google")
    if client is None:
        return RedirectResponse("/login?error=google", status_code=303)
    base = os.environ.get("PUBLIC_URL", "").rstrip("/")
    redirect_uri = f"{base}/auth/callback" if base else str(request.url_for("auth_callback"))
    return await client.authorize_redirect(request, redirect_uri)


@router.get("/auth/callback", name="auth_callback")
async def auth_callback(request: Request):
    client = oauth.create_client("google")
    if client is None:
        return RedirectResponse("/login?error=google", status_code=303)
    try:
        token = await client.authorize_access_token(request)
    except Exception:
        return RedirectResponse("/login?error=oauth", status_code=303)
    info = token.get("userinfo") or {}
    email = (info.get("email") or "").lower()
    if info.get("email_verified") and is_allowed(email):
        request.session.clear()
        request.session["email"] = email
        return RedirectResponse("/", status_code=303)
    return RedirectResponse("/login?error=denied", status_code=303)


@router.post("/login/local")
def login_local(request: Request, password: str = Form("")):
    expected = os.environ.get("LOCAL_PASSWORD", "")
    if expected and secrets.compare_digest(password.encode(), expected.encode()):
        request.session.clear()
        request.session["email"] = "local"
        return RedirectResponse("/", status_code=303)
    return RedirectResponse("/login?error=password", status_code=303)


@router.post("/logout")
def logout(request: Request):
    request.session.clear()
    return RedirectResponse("/login", status_code=303)
