"""Список людей, карточка с историей, ручная правка, экран документа."""
from datetime import date

from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse, Response
from sqlmodel import Session, select

from app import review
from app.history import conflicts, record
from app.models import Change, Document, Person
from app.sources.gdrive import DriveError
from app.ui import is_test, templates
from app.validate import check

router = APIRouter()
EDITABLE = [k for k in review.TITLES if k not in ("rnokpp", "status_badge", "data_status")]
TITLES = {**review.TITLES, "composition": "Склад", "army": "Служив в армії"}


def _page(request, name, **ctx):
    return templates.TemplateResponse(request, name, {"titles": TITLES, "shown": review._shown, **ctx})


@router.get("/people")
def people(request: Request):
    with Session(review.engine) as s:
        rows = s.exec(select(Person).where(Person.is_test == is_test(request)).order_by(Person.surname)).all()
    return _page(request, "people.html", people=rows)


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
                 today=date.today().isoformat())


@router.post("/people/{pid}")
async def save(request: Request, pid: int):
    form = await request.form()
    with Session(review.engine) as s:
        person = s.get(Person, pid)
        if not person:
            return Response(status_code=404)
        values, errors = {}, []
        for key in EDITABLE:
            if key not in form:
                continue
            raw = form[key].strip()
            values[key] = review._iso(key, raw, errors)
        merged = {**person.current, **values, "rnokpp": person.rnokpp}
        more, warnings = check(merged, None)
        errors += more
        on = date.fromisoformat(form.get("on") or date.today().isoformat())
        changed = {k: v for k, v in values.items() if v != person.current.get(k, "")}
        warnings += [f"{TITLES[c['key']]}: є новіші дані (з {c['since']})"
                     for c in conflicts(person, changed, on) if c["default"] == "keep"]
        if warnings and not form.get("checked"):
            errors += warnings + ["Позначте «Перевірено», якщо все вірно"]
        if errors:
            return _page(request, "person.html", person=person, history={}, docs=[], edit=True, keys=[],
                         editable=EDITABLE, errors=errors, form=dict(form), today=form.get("on"))
        # ручную правку человек делает осознанно: применяется всегда
        record(s, person, changed, on, request.session.get("email", ""), "manual",
               note=form.get("note", "").strip(), picks={k: "new" for k in changed})
        s.commit()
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
