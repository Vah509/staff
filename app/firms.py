"""Фірми з відповідальними особами та нікнейми користувачів."""
import os
from datetime import date

from fastapi import APIRouter, Form, Request
from fastapi.responses import RedirectResponse, Response
from sqlmodel import Session, select

from app import review
from app.models import Firm, Official, User
from app.ui import templates

router = APIRouter()
ROLES = {"director": "Директор", "military": "Відповідальний за військовий облік"}


def acting(officials, on: date) -> dict:
    """{роль: особа, чинна на дату}."""
    return {o.role: o for o in sorted(officials, key=lambda o: (o.since, o.id or 0)) if o.since <= on}


def nick(email: str) -> str:
    """Нікнейм замість адреси; якщо не заданий, сама адреса."""
    with Session(review.engine) as s:
        user = s.exec(select(User).where(User.email == email)).first()
    return user.nick if user and user.nick else email


templates.env.globals["nick"] = nick


def _back(url):
    return RedirectResponse(url, 303)


@router.get("/firms")
def firms(request: Request):
    allowed = {e.strip().lower() for e in os.environ.get("ALLOWED_EMAILS", "").split(",") if e.strip()}
    allowed |= {request.session.get("email", "")} - {""}
    with Session(review.engine) as s:
        known = {u.email for u in s.exec(select(User))}
        for email in allowed - known:
            s.add(User(email=email))
        s.commit()
        ctx = {"firms": s.exec(select(Firm).order_by(Firm.name)).all(),
               "users": s.exec(select(User).order_by(User.email)).all()}
    return templates.TemplateResponse(request, "firms.html", ctx)


@router.post("/users/{uid}")
def save_user(uid: int, nickname: str = Form("")):
    with Session(review.engine) as s:
        user = s.get(User, uid)
        if user:
            user.nick = nickname.strip()
            s.add(user)
            s.commit()
    return _back("/firms")


@router.post("/firms")
def add_firm(name: str = Form(...)):
    if not name.strip():
        return _back("/firms")
    with Session(review.engine) as s:
        firm = Firm(name=name.strip())
        s.add(firm)
        s.commit()
        return _back(f"/firms/{firm.id}")


@router.get("/firms/{fid}")
def card(request: Request, fid: int):
    with Session(review.engine) as s:
        firm = s.get(Firm, fid)
        if not firm:
            return Response(status_code=404)
        people = s.exec(select(Official).where(Official.firm_id == fid)
                        .order_by(Official.since.desc(), Official.id.desc())).all()
    current = {o.id for o in acting(people, date.today()).values()}
    ctx = {"firm": firm, "officials": people, "current": current, "roles": ROLES}
    return templates.TemplateResponse(request, "firm.html", ctx)


@router.post("/firms/{fid}")
def save_firm(fid: int, name: str = Form(...), code: str = Form(""), details: str = Form("")):
    with Session(review.engine) as s:
        firm = s.get(Firm, fid)
        if firm and name.strip():
            firm.name, firm.code, firm.details = name.strip(), code.strip(), details.strip()
            s.add(firm)
            s.commit()
    return _back(f"/firms/{fid}")


@router.post("/firms/{fid}/officials")
def add_official(fid: int, role: str = Form(...), full_name: str = Form(...), position: str = Form(""),
                 since: date = Form(...)):
    with Session(review.engine) as s:
        if s.get(Firm, fid) and role in ROLES and full_name.strip():
            s.add(Official(firm_id=fid, role=role, full_name=full_name.strip(),
                           position=position.strip(), since=since))
            s.commit()
    return _back(f"/firms/{fid}")


@router.post("/officials/{oid}/delete")
def delete_official(oid: int):
    with Session(review.engine) as s:
        item = s.get(Official, oid)
        if not item:
            return Response(status_code=404)
        fid = item.firm_id
        s.delete(item)
        s.commit()
    return _back(f"/firms/{fid}")
