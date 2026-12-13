"""Парсер «Військово-обліковий документ» из Резерв+ (PDF с текстовым слоем).

Разбор по позициям: подписи полей серые, значения чёрные и стоят под подписью
в той же колонке. Неизвестная подпись попадает в new_fields, ничего не теряется.
"""
import re
from dataclasses import dataclass, field
from datetime import datetime

import pdfplumber

DOC_TYPE = "rezerv"

# подпись в документе -> ключ в values
LABELS = {
    "Дата народження": "birth_date",
    "Дійсний до": "valid_until",
    "РНОКПП": "rnokpp",
    "Категорія обліку": "category",
    "Підстава зняття\\виключення": "removal_reason",
    "ТЦК та СП": "tck",
    "Звання": "rank",
    "Номер в реєстрі Оберіг": "registry_number",
    "ВОС": "vos",
    "Тип відстрочки": "deferral_type",
    "Відстрочка до": "deferral_until",
    "Причина звернення до Нацполіції": "police_reason",
    "Дата звернення": "police_date",
    "Постанова ВЛК": "vlk_decision",
    "Дата ВЛК": "vlk_date",
    "Група інвалідності": "disability_group",
    "Діє до": "disability_until",
    "Причина інвалідності": "disability_reason",
    "Адреса проживання": "residence_address",
    "Телефон": "phone",
    "Email": "email",
    "Дата уточнення даних": "data_updated",
}
# Этих полей может не быть (например, у человека без отсрочки).
OPTIONAL = {"deferral_type", "deferral_until", "email", "phone"}
DATE_KEYS = {"birth_date", "valid_until", "deferral_until", "police_date",
             "vlk_date", "disability_until", "data_updated"}


class ParseError(ValueError):
    """Файл не похож на документ Резерв+ или в нём нет текста."""


@dataclass
class Parsed:
    doc_type: str
    formed_at: datetime | None
    values: dict
    fields: dict
    text: str
    new_fields: list = field(default_factory=list)
    missing_fields: list = field(default_factory=list)


def _is_grey(word) -> bool:
    color = word["non_stroking_color"] or (0,)
    return 0.3 < color[0] < 0.8


def _segments(page) -> list[dict]:
    """Куски строк; соседние куски (апостроф другим шрифтом) склеиваются."""
    words = page.extract_words(keep_blank_chars=True, x_tolerance=1.5,
                               extra_attrs=["size", "non_stroking_color"])
    result = []
    for w in sorted(words, key=lambda w: (round(w["top"]), w["x0"])):
        prev = result[-1] if result else None
        if (prev and abs(prev["top"] - w["top"]) < 2 and abs(w["x0"] - prev["x1"]) < 2
                and _is_grey(prev) == _is_grey(w)):
            prev["text"] += w["text"]
            prev["x1"] = w["x1"]
        else:
            result.append(dict(w))
    for seg in result:
        seg["text"] = seg["text"].strip()
    return [s for s in result if s["text"]]


def _date(value: str) -> str:
    """ДД.ММ.РРРР -> ISO; непонятное значение оставляется как есть для проверки."""
    try:
        return datetime.strptime(value, "%d.%m.%Y").date().isoformat()
    except ValueError:
        return value


def _title(word: str) -> str:
    return re.sub(r"(^|-)(\w)", lambda m: m[1] + m[2].upper(), word.lower())


def parse(source) -> Parsed:
    """source: путь или открытый бинарный файл."""
    try:
        with pdfplumber.open(source) as pdf:
            text = "\n".join(p.extract_text() or "" for p in pdf.pages)
            segments = _segments(pdf.pages[0])
    except Exception as err:
        raise ParseError(f"не вдалося прочитати PDF: {err}") from err
    if "Військово-обліковий документ" not in text:
        raise ParseError("це не документ Резерв+ або це скан без текстового шару")

    labels = [s for s in segments if _is_grey(s) and 7.5 < s["size"] < 9]
    labels = [s for s in labels if not s["text"].startswith("Сформовано")]
    blocks = {id(s): [] for s in labels}
    last_top, extra = {}, []
    for seg in segments:
        if _is_grey(seg) or not 9 < seg["size"] < 12:
            continue
        above = [l for l in labels if abs(l["x0"] - seg["x0"]) < 4 and l["top"] < seg["top"]]
        if not above:
            extra.append(seg["text"])
            continue
        key = id(max(above, key=lambda l: l["top"]))
        # большой разрыв: это отдельная строка без подписи (название ВОС)
        if seg["top"] - last_top.get(key, seg["top"]) > 16 or (
                blocks[key] == [] and seg["top"] - max(above, key=lambda l: l["top"])["top"] > 18):
            extra.append(seg["text"])
            continue
        blocks[key].append(seg["text"])
        last_top[key] = seg["top"]

    fields, values, new_fields = {}, {}, []
    for label in labels:
        name = label["text"].rstrip(" :*")
        value = " ".join(blocks[id(label)])
        value = "" if value in ("-", "—") else value
        fields[name] = value
        key = LABELS.get(name)
        if key:
            values[key] = _date(value) if key in DATE_KEYS else value
        else:
            new_fields.append(name)

    full_name = " ".join(s["text"] for s in segments if s["size"] > 14).split()
    for i, key in enumerate(("surname", "name")):
        values[key] = _title(full_name[i]) if len(full_name) > i else ""
    values["patronymic"] = " ".join(_title(w) for w in full_name[2:])
    values["vos_name"] = " ".join(extra)
    values["data_status"] = next(
        (s["text"] for s in segments if s["text"].startswith("Дані ") and not _is_grey(s)), "")
    # плашка статуса над ПІБ
    name_top = min((s["top"] for s in segments if s["size"] > 14), default=0)
    values["status_badge"] = next(
        (s["text"] for s in segments if not _is_grey(s) and s["size"] < 9
         and 55 < s["top"] < name_top), "")

    formed_at = None
    if m := re.search(r"Сформовано:\s*(\d\d\.\d\d\.\d{4}), (\d\d:\d\d)", text):
        formed_at = datetime.strptime(f"{m[1]} {m[2]}", "%d.%m.%Y %H:%M")

    missing = [n for n, k in LABELS.items() if k not in values and k not in OPTIONAL]
    missing += [n for n, k in (("ПІБ", "name"), ("ПІБ", "surname")) if not values[k]][:1]
    if formed_at is None:
        missing.append("Сформовано")
    if values.get("rnokpp") and not re.fullmatch(r"\d{10}", values["rnokpp"]):
        missing.append("РНОКПП")
    return Parsed(DOC_TYPE, formed_at, values, fields, text, new_fields, missing)
