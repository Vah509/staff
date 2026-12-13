"""Логика разбора: дубликаты, расхождения, папки, запись в базу и перемещение файла."""
import hashlib
import re
from datetime import date, datetime, timezone

from sqlmodel import Session, select

from app.history import record, scoped
from app.models import Document, Person
from app.parsers.rezerv import Parsed
from app.sources.base import Source, ensure_folder
from app.upload import free_name

CASES = "особові справи"
REJECTED = "Відхилені"
DUPLICATES = "Дублікати"
ERRORS = "Ошибки"


def file_hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _confirmed(s: Session, test: bool, rnokpp: str, kind: str = "") -> list[Document]:
    query = select(Document).join(Person).where(
        Person.rnokpp == rnokpp, Document.is_test == test, Document.status == "confirmed")
    if kind:
        query = query.where(Document.doc_type == kind)
    return sorted(s.exec(query), key=lambda d: (d.formed_at is not None, d.formed_at), reverse=True)


def compare(s: Session, test: bool, parsed: Parsed, digest: str) -> tuple[str, list]:
    """('copy' | 'differs' | 'update' | 'new', [(поле, было, стало)])."""
    if s.exec(select(Document).where(Document.file_hash == digest, Document.is_test == test,
                                     Document.status == "confirmed")).first():
        return "copy", []
    docs = _confirmed(s, test, parsed.values.get("rnokpp", ""), parsed.doc_type)
    if not docs:
        return "new", []
    same = next((d for d in docs if d.formed_at == parsed.formed_at), None)
    old = (same or docs[0]).fields
    diff = [(k, old.get(k, ""), parsed.fields.get(k, ""))
            for k in dict.fromkeys([*old, *parsed.fields]) if old.get(k, "") != parsed.fields.get(k, "")]
    if same:
        return ("differs" if diff or same.text != parsed.text else "copy"), diff
    return "update", diff


def has_newer(s: Session, test: bool, parsed: Parsed) -> bool:
    """В базе есть документ этого человека, сформированный позже."""
    return bool(parsed.formed_at) and any(
        d.formed_at and d.formed_at > parsed.formed_at
        for d in _confirmed(s, test, parsed.values.get("rnokpp", "")))


def _clean(value: str) -> str:
    return re.sub(r"[^\w'ʼ’-]", "", value)


def person_folder(surname: str, name: str, patronymic: str, taken: set[str]) -> str:
    """Прізвище_І_Б; при совпадении добавляются следующие буквы."""
    surname, name, patronymic = map(_clean, (surname, name, patronymic))
    result = ""
    for n in range(1, max(len(name), len(patronymic), 1) + 1):
        result = "_".join(x for x in (surname, name[:n], patronymic[:n]) if x)
        if result.casefold() not in taken:
            return result
    return free_name(result, taken)


def _move(source: Source, folder: str, file_id: str, name: str) -> tuple[str, str]:
    name = free_name(name, {f.name.casefold() for f in source.list(folder)})
    return source.move(file_id, folder, name), name


def _document(test, parsed, digest, file_id, file_name, **extra) -> Document:
    return Document(is_test=test, doc_type=parsed.doc_type, formed_at=parsed.formed_at,
                    file_id=file_id, file_name=file_name, file_hash=digest, text=parsed.text,
                    fields=parsed.fields, new_fields=parsed.new_fields,
                    missing_fields=parsed.missing_fields, **extra)


def confirm(s: Session, source: Source, top: str, test: bool, file, parsed: Parsed, digest: str,
            values: dict, composition: str, army: bool,
            author: str, picks: dict) -> str:
    person = s.exec(select(Person).where(Person.rnokpp == values["rnokpp"], Person.is_test == test)).first()
    if not person:
        taken = {p.folder.casefold() for p in s.exec(select(Person).where(Person.is_test == test))}
        folder = person_folder(values["surname"], values["name"], values.get("patronymic", ""), taken)
        person = Person(is_test=test, rnokpp=values["rnokpp"], folder=folder,
                        surname=values["surname"], name=values["name"])
    s.add(person)
    s.flush()

    stamp = parsed.formed_at.strftime("%d_%m_%y") if parsed.formed_at else "без_дати"
    target = ensure_folder(source, ensure_folder(source, top, CASES), person.folder)
    doc = _document(test, parsed, digest, file.id, file.name, person_id=person.id, status="confirmed",
                    composition=composition, army_service=army,
                    values=values,
                    confirmed_by=author, confirmed_at=datetime.now(timezone.utc))
    s.add(doc)
    s.flush()
    record(s, person, scoped({**values, "composition": composition, "army": "так" if army else "ні"}, parsed.doc_type),
           parsed.formed_at.date() if parsed.formed_at else date.today(), author, parsed.doc_type, doc.id, picks=scoped(picks, parsed.doc_type))
    s.flush()  # ошибки базы должны случиться до перемещения файла
    short = person_folder(person.surname, person.name, person.patronymic, set())
    doc.file_id, doc.file_name = _move(source, target, file.id, f"{stamp}_{'Оберіг' if parsed.doc_type == 'oberig' else 'Рез+'}_{short}.pdf")
    s.commit()
    return f"{person.folder}/{doc.file_name}"


def set_aside(s: Session, source: Source, top: str, test: bool, file, parsed: Parsed | None,
              digest: str, action: str) -> str:
    """Отклонить, убрать дубликат или нераспознанный файл."""
    folder_name, status = {"reject": (REJECTED, "rejected"), "duplicate": (DUPLICATES, "duplicate"),
                           "error": (ERRORS, "")}[action]
    new_id, name = _move(source, ensure_folder(source, top, folder_name), file.id, file.name)
    if parsed:
        s.add(_document(test, parsed, digest, new_id, name, status=status, values=parsed.values))
        s.commit()
    return f"{folder_name}/{name}"
