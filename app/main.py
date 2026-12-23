import os
import secrets
from contextlib import asynccontextmanager

from fastapi import FastAPI, Form, Request
from fastapi.responses import RedirectResponse
from starlette.middleware.sessions import SessionMiddleware

from app.auth import AuthMiddleware, router as auth_router
from app.database import db_status, init_db
from app.drive import router as drive_router
from app.firms import router as firms_router
from app.people import router as people_router
from app.refs import router as refs_router
from app.review import router as review_router
from app.ui import is_test, templates
from app.upload import router as upload_router
from app.telegram import router as telegram_router



@asynccontextmanager
async def lifespan(_: FastAPI):
    try:
        init_db()
    except Exception as err:  # приложение должно подняться, ошибка БД видна на / и /health/db
        print(f"init_db не удался: {err}")
    yield


app = FastAPI(title="Staff", lifespan=lifespan)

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
app.include_router(upload_router)
app.include_router(review_router)
app.include_router(people_router)
app.include_router(refs_router)
app.include_router(firms_router)
app.include_router(telegram_router)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/health/db")
def health_db():
    return db_status()


@app.post("/mode")
def toggle_mode(request: Request, back: str = Form("/")):
    request.session["test"] = not is_test(request)
    return RedirectResponse(back if back in ("/", "/upload", "/review", "/people", "/drive", "/telegram") else "/drive", status_code=303)


@app.get("/privacy")
def privacy(request: Request):
    return templates.TemplateResponse(request, "privacy.html", {})


@app.get("/")
def index(request: Request):
    ctx = {"db": db_status(), "email": request.session.get("email")}
    return templates.TemplateResponse(request, "index.html", ctx)
