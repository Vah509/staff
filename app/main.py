from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.templating import Jinja2Templates

APP_VERSION = "v1"
app = FastAPI(title="PDF Extractor")
templates = Jinja2Templates(directory=Path(__file__).parent / "templates")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/")
def index(request: Request):
    return templates.TemplateResponse(request, "index.html", {"version": APP_VERSION})
