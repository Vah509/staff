from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.templating import Jinja2Templates

from app.database import db_status, init_db

APP_VERSION = "v2"
templates = Jinja2Templates(directory=Path(__file__).parent / "templates")


@asynccontextmanager
async def lifespan(_: FastAPI):
    try:
        init_db()
    except Exception as err:  # приложение должно подняться, ошибка БД видна на / и /health/db
        print(f"init_db не удался: {err}")
    yield


app = FastAPI(title="PDF Extractor", lifespan=lifespan)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/health/db")
def health_db():
    return db_status()


@app.get("/")
def index(request: Request):
    return templates.TemplateResponse(request, "index.html", {"version": APP_VERSION, "db": db_status()})
