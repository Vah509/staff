"""Список людей, карточка с историей, ручная правка, экран документа."""
from datetime import date

from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse, Response
from sqlmodel import Session, select

from app import review
from app.history import COMMON, SOURCES, conflicts, record
from app.models import Change, Document, Person
from app.sources.gdrive import DriveError
from app.ui import is_test, templates
from app.validate import check

router = APIRouter()
_ABC = {c: i for i, c in enumerate("абвгґдеєжзиіїйклмнопрстуфхцчшщьюя")}


def _order(p):
    """Український алфавіт: за кодами символів Є, І, Ї, Ґ опинилися б не на місці."""
    return [[_ABC.get(c, -1) for c in part.lower()] for part in (p.surname, p.name, p.patronymic)]
EDITABLE = [k for k in review.TITLES if k not in ("rnokpp", "status_badge", "data_status")]
TITLES = {**review.TITLES, "composition": "Склад", "army": "Служив в армії"}


def _page(request, name, **ctx):
    return templates.TemplateResponse(request, name, {"titles": TITLES, "shown": review._shown, **ctx})


def _sections(person, keys):
    """[(префікс, назва блоку, поля)]; блок без даних не показується."""
    out = [("", "Людина", [k for k in keys if k in COMMON])]
    for kind, title in SOURCES.items():
        if any(k.startswith(kind + ".") for k in person.current):
            out.append((kind + ".", f"«{title}»", [k for k in review._keys(kind) if k not in COMMON and k in keys]))
    return out


@router.get("/fields")
def field_lengths(request: Request):
    """Найбільша довжина кожного поля за всіма документами."""
    top = {}
    with Session(review.engine) as s:
        for doc in s.exec(select(Document)):
            for k, v in (doc.values or {}).items():
                top[k] = max(top.get(k, 0), len(str(v)))
    text = "\n".join(f"{TITLES.get(k, k)}: {n}" for k, n in sorted(top.items(), key=lambda i: -i[1]))
    return Response(text or "Ще немає документів", media_type="text/plain; charset=utf-8")


@router.get("/people")
def people(request: Request):
    with Session(review.engine) as s:
        rows = s.exec(select(Person).where(Person.is_test == is_test(request))).all()
    return _page(request, "people.html", people=sorted(rows, key=_order))


@router.get("/people/{pid}")
def card(request: Request, pid: int, edit: bool = False):
    with Session(review.engine) as s:
        person = s.get(Person, pid)
        if not person:
            return Response(status_code=404)
        history = {}
        for c in s.exec(select(Change).where(Change.person_id == pid)
                        .order_by(Change.date_effective.desc(), Change.id.desc())):
            history.setdefault(c.field, []).append(c)
        docs = s.exec(select(Document).where(Document.person_id == pid).order_by(Document.formed_at.desc())).all()
    return _page(request, "person.html", person=person, history=history, docs=docs, edit=edit,
                 keys=[k for k in TITLES if k != "rnokpp"], editable=EDITABLE, errors=[], form={},
                 today=date.today().isoformat(),
                 sections=_sections(person, EDITABLE if edit else list(TITLES)))


@router.post("/people/{pid}")
async def save(request: Request, pid: int):
    form = await request.form()
    with Session(review.engine) as s:
        person = s.get(Person, pid)
        if not person:
            return Response(status_code=404)
        values, errors = {}, []
        sections = _sections(person, EDITABLE)
        for prefix, _, fields in sections:
            for key in fields:
                if prefix + key in form:
                    values[prefix + key] = review._iso(key, form[prefix + key].strip(), errors)
        warnings = []
        for prefix, _, _ in sections:
            view = {k: v for k, v in {**person.current, **values}.items() if "." not in k}
            view.update({k[len(prefix):]: v for k, v in {**person.current, **values}.items()
                         if prefix and k.startswith(prefix)})
            more, warn = check({**view, "rnokpp": person.rnokpp}, None)
            errors += [e for e in more if e not in errors]
            warnings += [w for w in warn if w not in warnings]
        on = date.fromisoformat(form.get("on") or date.today().isoformat())
        changed = {k: v for k, v in values.items() if v != person.current.get(k, "")}
        warnings += [f"{TITLES[c['key'].split('.')[-1]]}: є новіші дані (з {c['since']})"
                     for c in conflicts(person, changed, on) if c["default"] == "keep"]
        if warnings and not form.get("checked"):
            errors += warnings + ["Позначте «Перевірено», якщо все вірно"]
        if errors:
            return _page(request, "person.html", person=person, history={}, docs=[], edit=True, keys=[],
                         editable=EDITABLE, errors=errors, form=dict(form), today=form.get("on"),
                         sections=sections)
        # ручную правку человек делает осознанно: применяется всегда
        record(s, person, changed, on, request.session.get("email", ""), "manual",
               note=form.get("note", "").strip(), picks={k: "new" for k in changed})
        s.commit()
        from app.refs import sync_all
        sync_all(s)
    return RedirectResponse(f"/people/{pid}", 303)


@router.get("/documents/{did}")
def document(request: Request, did: int):
    with Session(review.engine) as s:
        doc = s.get(Document, did)
    if not doc:
        return Response(status_code=404)
    return _page(request, "document.html", doc=doc)


@router.get("/documents/{did}/pdf")
def document_pdf(did: int):
    with Session(review.engine) as s:
        doc = s.get(Document, did)
    try:
        data = review.get_source().download(doc.file_id)
    except (AttributeError, OSError, ValueError, DriveError):
        return Response("Оригіналу документа немає", media_type="text/plain; charset=utf-8")
    return Response(data, media_type="application/pdf", headers={"Content-Disposition": "inline"})
