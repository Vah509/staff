"""Загрузка PDF во «Входящие»: рабочие или тестовые, по переключателю в шапке."""
import os
from pathlib import PurePath

from fastapi import APIRouter, File, Form, Request, UploadFile

from app.drive import TEST_FOLDER, get_source
from app.sources.base import Source, ensure_folder
from app.sources.gdrive import DriveAuthError, DriveError
from app.ui import is_test, templates

MAX_SIZE = 10 * 1024 * 1024
router = APIRouter(prefix="/upload")


def inbox_folder(source: Source, root: str, test: bool) -> str:
    top = ensure_folder(source, root, TEST_FOLDER) if test else root
    return ensure_folder(source, top, "Входящие")


def check_pdf(name: str, data: bytes) -> str | None:
    """Причина отказа или None."""
    if not name.lower().endswith(".pdf") or not data.startswith(b"%PDF"):
        return "це не PDF"
    if len(data) > MAX_SIZE:
        return "більше 10 МБ"
    return None


def free_name(name: str, taken: set[str]) -> str:
    """Имя, которого ещё нет в папке: «a.pdf», «a (1).pdf»… Регистр не учитываем (Windows)."""
    path, result, n = PurePath(name), name, 1
    while result.casefold() in taken:
        result = f"{path.stem} ({n}){path.suffix}"
        n += 1
    return result


def _page(request: Request, test: bool, files: list[UploadFile] = ()):
    done, renamed, failed, waiting, error = [], [], [], [], ""
    source = get_source()
    root = os.environ.get("DRIVE_ROOT_FOLDER_ID", "").strip()
    if source is None or not root:
        error = "Google Диск не налаштовано. Відкрийте розділ «Google Диск»."
    else:
        try:
            inbox = inbox_folder(source, root, test)
            taken = {x.name.casefold() for x in source.list(inbox)} if files else set()
            for f in files:
                data = f.file.read(MAX_SIZE + 1)
                reason = check_pdf(f.filename or "", data)
                if reason:
                    failed.append((f.filename, reason))
                else:
                    name = free_name(f.filename, taken)
                    source.upload(inbox, name, data, "application/pdf")
                    taken.add(name.casefold())
                    done.append(name)
                    if name != f.filename:
                        renamed.append((f.filename, name))
            waiting = sorted(x.name for x in source.list(inbox) if not x.is_folder)
        except DriveAuthError:
            error = "Доступ до Диска минув. Відкрийте «Google Диск» і натисніть «Підключити знову»."
        except DriveError as err:
            error = f"Помилка Диска: {err}"
    ctx = {"test": test, "done": done, "renamed": renamed, "failed": failed, "waiting": waiting, "error": error}
    return templates.TemplateResponse(request, "upload.html", ctx)


@router.get("")
def upload_page(request: Request):
    return _page(request, is_test(request))


@router.post("")
def upload_files(request: Request, mode: str = Form(...), files: list[UploadFile] = File(...)):
    # Режим берём из формы: файлы идут туда, что было написано на экране.
    return _page(request, mode != "work", files)
