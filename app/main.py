import os
import secrets
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware

from app.auth import AuthMiddleware, router as auth_router
from app.database import db_status, init_db
from app.drive import router as drive_router

APP_VERSION = "v5"
templates = Jinja2Templates(directory=Path(__file__).parent / "templates")


@asynccontextmanager
async def lifespan(_: FastAPI):
    try:
        init_db()
    except Exception as err:  # приложение должно подняться, ошибка БД видна на / и /health/db
        print(f"init_db не удался: {err}")
    yield


app = FastAPI(title="PDF Extractor", lifespan=lifespan)

_secret = os.environ.get("SESSION_SECRET")
if not _secret:
    print("SESSION_SECRET не задан: сессии сбросятся при перезапуске")
    _secret = secrets.token_hex(32)

# Порядок важен: последний добавленный слой внешний, сессия должна быть снаружи AuthMiddleware.
app.add_middleware(AuthMiddleware)
app.add_middleware(
    SessionMiddleware,
    secret_key=_secret,
    max_age=30 * 24 * 3600,
    same_site="lax",
    https_only=os.environ.get("COOKIE_SECURE", "1") != "0",
)
app.include_router(auth_router)
app.include_router(drive_router)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/health/db")
def health_db():
    return db_status()


@app.get("/privacy")
def privacy(request: Request):
    return templates.TemplateResponse(request, "privacy.html", {})


@app.get("/")
def index(request: Request):
    ctx = {"version": APP_VERSION, "db": db_status(), "email": request.session.get("email")}
    return templates.TemplateResponse(request, "index.html", ctx)
