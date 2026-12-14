"""Довідники: поповнюються з анкет; використаний запис видалити не можна."""
from fastapi import APIRouter, Form, Request
from fastapi.responses import RedirectResponse
from sqlmodel import Session, select

from app import review
from app.models import Person, Ref
from app.ui import templates

router = APIRouter()
# код: (назва, поля анкети, підпис додаткової колонки)
KINDS = {
    "rank": ("Звання", ["rezerv.rank"], "Склад (рядовий / офіцер)"),
    "vos": ("ВОС", ["rezerv.vos"], "Назва ВОС"),
    "tck": ("ТЦК та СП", ["rezerv.tck", "oberig.tck"], "Адреса ТЦК"),
    "category": ("Категорії обліку", ["rezerv.category", "oberig.category"], ""),
    "removal": ("Підстави зняття/виключення", ["rezerv.removal_reason", "oberig.removal_reason"], ""),
    "deferral": ("Відстрочки", ["rezerv.deferral_type", "oberig.deferral_type"], ""),
    "vlk": ("Постанови ВЛК", ["rezerv.vlk_decision", "oberig.vlk_decision"], ""),
    "disability": ("Групи інвалідності", ["rezerv.disability_group"], ""),
    "position": ("Посади", [], ""),
}


def _norm(text) -> str:
    return " ".join(str(text or "").split()).casefold()


def _names(ref: Ref) -> set:
    return {_norm(n) for n in [ref.name, *ref.aliases.splitlines()]} - {""}


def used_by(s: Session, ref: Ref) -> list:
    keys, names = KINDS[ref.kind][1], _names(ref)
    return [p for p in s.exec(select(Person).order_by(Person.surname))
            if any(_norm(p.current.get(k)) in names for k in keys)]


def sync(s: Session, kind: str) -> None:
    """Додає з анкет значення, яких ще немає в довіднику."""
    known = set().union(*[_names(r) for r in s.exec(select(Ref).where(Ref.kind == kind))])
    for person in s.exec(select(Person)):
        for key in KINDS[kind][1]:
            value = " ".join(str(person.current.get(key) or "").split())
            if value in ("", "-", "—") or _norm(value) in known:
                continue
            extra = person.current.get("rezerv.vos_name", "") if kind == "vos" else ""
            s.add(Ref(kind=kind, name=value, extra=extra))
            known.add(_norm(value))
    s.commit()


def _page(request, s, kind, message="", used=()):
    rows = sorted(s.exec(select(Ref).where(Ref.kind == kind)), key=lambda r: (r.hidden, _norm(r.name)))
    return templates.TemplateResponse(request, "refs.html", {
        "kind": kind, "kinds": KINDS, "rows": rows, "message": message, "used": used})


@router.get("/refs")
def index(request: Request):
    with Session(review.engine) as s:
        counts = {}
        for kind in KINDS:
            sync(s, kind)
            counts[kind] = len(s.exec(select(Ref).where(Ref.kind == kind)).all())
        return templates.TemplateResponse(request, "refs.html", {"kind": "", "kinds": KINDS, "counts": counts})


def sync_all(s: Session) -> None:
    """Нові значення з щойно збереженої анкети."""
    for kind in KINDS:
        sync(s, kind)


@router.get("/refs/{kind}/list")
def options(kind: str):
    if kind not in KINDS:
        return []
    with Session(review.engine) as s:
        sync(s, kind)
        rows = sorted(s.exec(select(Ref).where(Ref.kind == kind)), key=lambda r: _norm(r.name))
        return [r.model_dump(include={"name", "extra", "aliases", "hidden"}) for r in rows]


@router.get("/refs/{kind}")
def table(request: Request, kind: str):
    if kind not in KINDS:
        return RedirectResponse("/refs", 303)
    with Session(review.engine) as s:
        sync(s, kind)
        return _page(request, s, kind)


@router.post("/refs/{kind}")
def change(request: Request, kind: str, action: str = Form(...), rid: int = Form(0),
           name: str = Form(""), extra: str = Form(""), aliases: str = Form(""), into: int = Form(0)):
    if kind not in KINDS:
        return RedirectResponse("/refs", 303)
    with Session(review.engine) as s:
        ref = s.get(Ref, rid) if rid else None
        if ref and ref.kind != kind:
            ref = None
        name = " ".join(name.split())
        if action in ("add", "save"):
            taken = any(r.id != rid and _norm(name) in _names(r)
                        for r in s.exec(select(Ref).where(Ref.kind == kind)))
            if not name or taken:
                return _page(request, s, kind, "Порожня назва або такий запис уже є.")
            if action == "add":
                ref = Ref(kind=kind, name=name)
            elif ref is None:
                return RedirectResponse(f"/refs/{kind}", 303)
            else:
                # стара назва лишається написанням: анкети з нею далі рахуються
                lines = [a.strip() for a in aliases.splitlines() if a.strip()]
                if _norm(ref.name) != _norm(name) and used_by(s, ref):
                    lines.append(ref.name)
                ref.aliases = "\n".join(dict.fromkeys(lines))
            ref.name, ref.extra = name, extra.strip()
            s.add(ref)
        elif ref and action == "hide":
            ref.hidden = not ref.hidden
            s.add(ref)
        elif ref and action == "delete":
            people = used_by(s, ref)
            if people:
                return _page(request, s, kind, f"«{ref.name}» видалити не можна: є в анкетах. "
                                               "Можна приховати.", people)
            s.delete(ref)
        elif ref and action == "merge":
            target = s.get(Ref, into)
            if target and target.kind == kind and target.id != ref.id:
                lines = target.aliases.splitlines() + [ref.name] + ref.aliases.splitlines()
                target.aliases = "\n".join(dict.fromkeys(lines))
                target.extra = target.extra or ref.extra
                s.add(target)
                s.delete(ref)
        s.commit()
    return RedirectResponse(f"/refs/{kind}", 303)
