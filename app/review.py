"""Экран разбора входящих: список, один файл с PDF рядом, подтвердить или отклонить."""
import io
import os
from datetime import date, datetime
from urllib.parse import urlencode

import pdfplumber
from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse, Response
from sqlmodel import Session, select

from app import intake
from app.database import engine
from app.history import COMMON, SOURCES, conflicts, scoped
from app.parsers import oberig
from app.models import Person
from app.drive import TEST_FOLDER, get_source
from app.parsers.rezerv import DATE_KEYS, LABELS, ParseError
from app.parsers.detect import parse
from app.sources.base import ensure_folder
from app.sources.gdrive import DriveAuthError, DriveError
from app.ui import is_test, templates
from app.upload import inbox_folder
from app.validate import check

router = APIRouter(prefix="/review")
TITLES = {"surname": "Прізвище", "name": "Ім'я", "patronymic": "По батькові",
          **{key: label for label, key in LABELS.items()},
          "sex": "Стать", "birth_place": "Місце народження", "registration_address": "Зареєстрована адреса",
          "passport": "Паспорт", "foreign_passport": "Закордонний паспорт", "education": "Освіта",
          "vlk_protocol": "Номер протоколу ВЛК", "edrpou": "ЄДРПОУ",
          "vos_name": "Назва ВОС", "data_status": "Стан даних", "status_badge": "Статус"}

# (группа, [(поле, ширина из 6 долей колонки: 2 короткое, 3 среднее, 6 длинное)])
GROUPS = [
    ("Людина", [("surname", 2), ("name", 2), ("patronymic", 2), ("birth_date", 3), ("rnokpp", 3)]),
    ("Контакти", [("phone", 2), ("email", 4), ("residence_address", 6)]),
    ("Облік", [("rank", 2), ("vos", 2), ("category", 2), ("vos_name", 6), ("tck", 6), ("registry_number", 3)]),
    ("Строки і ВЛК", [("deferral_type", 6), ("deferral_until", 2), ("valid_until", 2),
                      ("vlk_decision", 4), ("vlk_date", 2)]),
    ("Інше", [("disability_group", 3), ("disability_until", 3), ("disability_reason", 6), ("police_reason", 6),
              ("police_date", 2), ("data_updated", 2), ("status_badge", 6), ("data_status", 6),
              ("removal_reason", 6)]),
    ("Оберіг", [("sex", 2), ("birth_place", 6), ("registration_address", 6), ("passport", 6),
                ("foreign_passport", 6), ("education", 6), ("vlk_protocol", 3), ("edrpou", 3)]),
    ("Служба", [("composition", 3), ("army", 3)]),
]
LONG = {"deferral_type", "birth_place", "registration_address", "passport", "foreign_passport", "education", "residence_address", "vos_name", "tck", "vlk_decision", "police_reason", "disability_reason",
        "removal_reason"}
OFFICERS = ("лейтенант", "капітан", "майор", "полковник", "генерал")


def _suspects(v: dict, missing: list) -> set:
    """Поля, которые стоит сверить с PDF."""
    out = {LABELS[name] for name in missing if name in LABELS}
    if v.get("deferral_type") and not v.get("deferral_until"):
        out.add("deferral_until")
    if v.get("residence_address", "").rstrip().endswith(("кв.", "б.", ",")):
        out.add("residence_address")
    return out


templates.env.globals.update(groups=GROUPS, long_fields=LONG)


def _open(test: bool):
    """(источник, верхняя папка режима, {id: файл во входящих})."""
    source = get_source()
    root = os.environ.get("DRIVE_ROOT_FOLDER_ID", "").strip()
    if source is None or not root:
        raise DriveError("Google Диск не налаштовано")
    inbox = inbox_folder(source, root, test)
    top = ensure_folder(source, root, TEST_FOLDER) if test else root
    return source, top, {f.id: f for f in source.list(inbox) if not f.is_folder}


_cache: dict = {}  # последние скачанные файлы, чтобы не качать один PDF несколько раз


def _download(source, file_id: str) -> bytes:
    key = (type(source).__name__, str(getattr(source, "root", "")), file_id)
    if key not in _cache:
        data = source.download(file_id)
        while len(_cache) >= 4:
            _cache.pop(next(iter(_cache)))
        _cache[key] = data
    return _cache[key]


def _page(request, name, **ctx):
    return templates.TemplateResponse(request, name, ctx)


def _fail(request, err):
    text = ("Доступ до Диска минув. Підключіть його знову." if isinstance(err, DriveAuthError)
            else f"Помилка Диска: {err}")
    return _page(request, "review.html", error=text, files=[], test=is_test(request), msg="")


def _next(queue: list, msg: str):
    if queue:
        return RedirectResponse("/review/file?" + urlencode({"id": queue, "msg": msg}, doseq=True), 303)
    return RedirectResponse("/review?" + urlencode({"msg": msg}), 303)


def _shown(key, value):
    if key in DATE_KEYS:
        try:
            return date.fromisoformat(value).strftime("%d.%m.%Y")
        except ValueError:
            pass
    return value


def _iso(key, raw, errors):
    """ДД.ММ.РРРР из формы -> ISO."""
    if key in DATE_KEYS and raw:
        try:
            return datetime.strptime(raw, "%d.%m.%Y").date().isoformat()
        except ValueError:
            errors.append(f"{TITLES[key]}: потрібно ДД.ММ.РРРР")
    return raw


def _keys(kind: str) -> list:
    """Поля форми для типу документа."""
    own = {*oberig.SIMPLE.values(), *oberig.GROUPED.values()} if kind == "oberig" else {
        *LABELS.values(), "vos_name", "data_status", "status_badge"}
    return [k for k in TITLES if k in own or k in COMMON]


def _filled(parsed, values: dict) -> dict:
    """«Оберіг» доповнює: порожнє поле не стирає те, що вже є в картці."""
    if parsed.doc_type != "oberig":
        return values
    return {k: v for k, v in values.items() if v}


def _verify(s, test, parsed, values, extra):
    """Ошибки, предупреждения и расхождения с текущими данными человека."""
    formed = parsed.formed_at.date() if parsed.formed_at else None
    errors, warnings = check(values, formed)
    person = s.exec(select(Person).where(Person.rnokpp == values.get("rnokpp"), Person.is_test == test)).first()
    return errors, warnings, [
        {**c, "key": c["key"].split(".")[-1]}
        for c in conflicts(person, scoped({**values, **extra}, parsed.doc_type), formed or date.today())], person


def _blocks(found: list, person, parsed) -> dict:
    """Расхождения по блокам формы: один выбор на блок."""
    result = {}
    for i, (title, fields) in enumerate(GROUPS):
        keys = {k for k, _ in fields}
        items = [c for c in found if c["key"] in keys]
        if not items:
            continue
        since = sorted({(c["source"], c["since"]) for c in items})
        result[title] = {
            "i": i, "items": items,
            "default": "keep" if all(c["default"] == "keep" for c in items) else "new",
            "new": f"«{SOURCES[parsed.doc_type]}», " + _doc_label(parsed.formed_at.date().isoformat() if parsed.formed_at else "",
                              parsed.values.get("valid_until", "")),
            "old": "; ".join(("вручну, діє з " + _shown("birth_date", d)) if source == "manual" else
                             f"«{SOURCES.get(source, 'документ')}», " + _doc_label(
                                 d, person.current.get("rezerv.valid_until", "") if source == "rezerv" else "")
                             for source, d in since),
        }
    return result


def _doc_label(formed: str, valid: str) -> str:
    text = "сформовано " + (_shown("birth_date", formed) or "—")
    if valid:
        text += ", дійсний до " + _shown("valid_until", valid)
        if valid < date.today().isoformat():
            text += " (прострочений)"
    return text


def _picks(blocks: dict, form) -> tuple[dict, list]:
    picks, errors = {}, []
    for title, b in blocks.items():
        if not form.get(f"ok_{b['i']}"):
            errors.append(f"Підтвердіть блок «{title}»")
        choice = form.get(f"block_{b['i']}", b["default"])
        for c in b["items"]:
            take = choice == "new" and (c["default"] == "new" or b["default"] == "keep"
                                        or bool(form.get("pick_" + c["key"])))
            picks[c["key"]] = "new" if take else "keep"
    return picks, errors


def _show(request, source, test, queue, files, msg="", errors=(), form=None):
    file = files[queue[0]]
    data = _download(source, file.id)
    ctx = {"file": file, "queue": queue, "test": test, "msg": msg, "errors": errors,
           "titles": TITLES, "parsed": None, "form": form or {}}
    try:
        parsed = parse(io.BytesIO(data))
    except ParseError as err:
        return _page(request, "review_file.html", **{**ctx, "errors": [str(err)]})
    with Session(engine) as s:
        ctx["state"] = intake.compare(s, test, parsed, intake.file_hash(data))[0]
        values = dict(parsed.values)
        extra = {}
        if form:
            values.update({k: _iso(k, form.get(k, "").strip(), []) for k in TITLES})
            extra = {k: form[k] for k in ("composition", "army") if k in form}
        values = _filled(parsed, values)
        _, ctx["warnings"], found, person = _verify(s, test, parsed, values, extra)
        ctx["conflicts"] = found
        ctx["blocks"] = _blocks(found, person, parsed)
        ctx["known"] = {k: person.current[k] for k in ("composition", "army") if person and person.current.get(k)}
        ctx["older"] = intake.has_newer(s, test, parsed)
        if ctx["state"] == "copy":  # уже в базе: сравнивать и менять нечего
            ctx.update(warnings=[], conflicts=[], blocks={}, older=False)
        ctx["shown"] = _shown
    ctx["parsed"] = parsed
    ctx["suspects"] = set() if ctx["state"] == "copy" else _suspects(parsed.values, parsed.missing_fields)
    rank = parsed.values.get("rank", "").lower()
    if not form and rank and "composition" not in ctx["known"]:  # предложение, можно изменить
        ctx["form"] = {"composition": "офіцер" if any(o in rank for o in OFFICERS) else "рядовий"}
    ctx["inputs"] = [(k, TITLES[k], (form or {}).get(k, _shown(k, parsed.values.get(k, "")))) for k in _keys(parsed.doc_type)]
    ctx["source"] = SOURCES[parsed.doc_type]
    return _page(request, "review_file.html", **ctx)


@router.get("")
def review_list(request: Request, msg: str = ""):
    test = is_test(request)
    try:
        files = sorted(_open(test)[2].values(), key=lambda f: f.name)
    except DriveError as err:
        return _fail(request, err)
    return _page(request, "review.html", files=files, test=test, msg=msg, error="")


@router.get("/file")
def review_file(request: Request, msg: str = ""):
    test = is_test(request)
    try:
        source, _, files = _open(test)
        queue = [i for i in request.query_params.getlist("id") if i in files]
        if not queue:
            return _next([], msg or "Оберіть файли")
        return _show(request, source, test, queue, files, msg)
    except DriveError as err:
        return _fail(request, err)


@router.get("/pdf")
def review_pdf(request: Request, id: str):
    try:
        source, _, files = _open(is_test(request))
        if id not in files:
            return Response(status_code=404)
        return Response(_download(source, id), media_type="application/pdf",
                        headers={"Content-Disposition": "inline"})
    except DriveError:
        return Response(status_code=502)


@router.get("/page")
def review_page(request: Request, id: str, n: int = 1):
    """Страница PDF картинкой: телефон не показывает PDF внутри страницы."""
    try:
        source, _, files = _open(is_test(request))
        if id not in files:
            return Response(status_code=404)
        with pdfplumber.open(io.BytesIO(_download(source, id))) as pdf:
            if not 1 <= n <= len(pdf.pages):
                return Response(status_code=404)
            out = io.BytesIO()
            pdf.pages[n - 1].to_image(resolution=130).original.save(out, "PNG")
        return Response(out.getvalue(), media_type="image/png")
    except DriveError:
        return Response(status_code=502)
    except Exception:  # повреждённый файл: предпросмотра нет
        return Response(status_code=422)


@router.post("/delete")
async def review_delete(request: Request):
    """Отмеченные входящие файлы — в корзину Google Диска (30 дней можно вернуть)."""
    form = await request.form()
    try:
        source, _, files = _open(form.get("mode") != "work")
        chosen = [i for i in form.getlist("id") if i in files]
        for file_id in chosen:
            source.trash(file_id)
        return _next([], f"Видалено файлів: {len(chosen)}" if chosen else "Оберіть файли")
    except DriveError as err:
        return _fail(request, err)


@router.post("/file")
async def review_action(request: Request):
    form = await request.form()
    test = form.get("mode") != "work"  # как было написано на экране
    action = form.get("action", "")
    queue = form.getlist("id")
    try:
        source, top, files = _open(test)
        if not queue or queue[0] not in files:
            return _next([i for i in queue[1:] if i in files], "Файл уже оброблено")
        file, rest = files[queue[0]], [i for i in queue[1:] if i in files]
        if action == "skip":
            return _next(rest, "")
        data = source.download(file.id)
        digest = intake.file_hash(data)
        try:
            parsed = parse(io.BytesIO(data))
        except ParseError:
            parsed = None
        with Session(engine) as s:
            if action in ("reject", "duplicate") and parsed or action == "error":
                where = intake.set_aside(s, source, top, test, file, parsed, digest, action)
                return _next(rest, f"Переміщено: {where}")
            if action != "confirm" or not parsed:
                return _next(queue, "")
            values = {**parsed.values, **{k: form.get(k, "").strip() for k in _keys(parsed.doc_type)}}
            values = _filled(parsed, values)
            errors = []
            values.update({k: _iso(k, values[k], errors) for k in DATE_KEYS if k in values})
            extra = {k: form[k] for k in ("composition", "army") if form.get(k)}
            more, warnings, found, person = _verify(s, test, parsed, values, extra)
            # склад и армия уже есть в карточке: второй раз не спрашиваем
            saved = {k: person.current.get(k, "") for k in ("composition", "army")} if person else {}
            chosen = {k: form.get(k) or saved.get(k, "") for k in ("composition", "army")}
            picks, unconfirmed = _picks(_blocks(found, person, parsed), form)
            errors += unconfirmed
            errors += more
            if warnings and not form.get("checked"):
                errors.append("Перегляньте попередження та позначте «Перевірено»")
            if chosen["composition"] not in ("рядовий", "офіцер"):
                errors.append("Оберіть склад")
            if chosen["army"] not in ("так", "ні"):
                errors.append("Вкажіть, чи служив в армії")
            if intake.compare(s, test, parsed, digest)[0] == "copy":
                errors.append("Цей документ уже є в базі: перемістіть у «Дублікати»")
            if errors:
                return _show(request, source, test, queue, files, errors=errors, form=dict(form))
            where = intake.confirm(s, source, top, test, file, parsed, digest, values, chosen["composition"],
                                   chosen["army"] == "так", request.session.get("email", ""), picks)
            from app.refs import sync_all  # refs імпортує review
            sync_all(s)
        return _next(rest, f"Збережено: {where}")
    except DriveError as err:
        return _fail(request, err)
