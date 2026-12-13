"""Текущий срез по человеку и журнал изменений."""
from datetime import date

from sqlmodel import Session

from app.models import Change, Person

PERSON_KEYS = ("surname", "name", "patronymic")
COMMON = {*PERSON_KEYS, "birth_date", "rnokpp", "composition", "army"}
SOURCES = {"rezerv": "Резерв+", "oberig": "Оберіг"}


def scoped(values: dict, kind: str) -> dict:
    """Дані «Резерв+» і «Оберіг» зберігаються окремо; спільні тільки ті, що про людину."""
    return {k if k in COMMON else f"{kind}.{k}": v for k, v in values.items()}


def conflicts(person: Person | None, values: dict, on: date) -> list[dict]:
    """Поля, где новое значение расходится с текущим. Побеждает более поздняя дата."""
    if not person:
        return []
    out = []
    for key, new in values.items():
        old = person.current.get(key, "")
        if old and old != new:
            since = person.dates.get(key, ["", ""])
            out.append({"key": key, "old": old, "new": new, "since": since[0], "source": since[1],
                        "default": "new" if on.isoformat() >= since[0] else "keep"})
    return out


def record(s: Session, person: Person, values: dict, on: date, author: str, source: str,
           document_id: int | None = None, note: str = "", picks: dict | None = None) -> None:
    """Пишет изменения в журнал и обновляет срез. Отклонённое значение остаётся в истории."""
    default = {c["key"]: c["default"] for c in conflicts(person, values, on)}
    current, dates = dict(person.current), dict(person.dates)
    for key, new in values.items():
        old = current.get(key, "")
        applied = (picks or {}).get(key, default.get(key, "new")) == "new"
        if old != new:
            s.add(Change(person_id=person.id, field=key, old=old, new=new, date_effective=on, applied=applied,
                         author=author, source=source, document_id=document_id, note=note))
        if applied and (new or old):
            current[key] = new
            dates[key] = [on.isoformat(), source]
    person.current, person.dates = current, dates
    for key in PERSON_KEYS:
        setattr(person, key, current.get(key, ""))
    if current.get("birth_date"):
        person.birth_date = date.fromisoformat(current["birth_date"])
    s.add(person)
