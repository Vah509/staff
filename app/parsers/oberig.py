"""Парсер «Оберіг» (Розширені дані з Єдиного державного реєстру).

Сірий підпис, значення під ним у тій самій колонці. Порожні поля не потрапляють
у values, щоб «Оберіг» не затирав дані з «Резерв+».
"""
import re
from datetime import datetime

from app.parsers.rezerv import Parsed, _date, _is_grey, _segments, _title

DOC_TYPE = "oberig"
MARK = "Розширені дані з Єдиного державного реєстру"
SIMPLE = {
    "Дата народження": "birth_date", "Стать": "sex", "РНОКПП": "rnokpp",
    "Категорія обліку": "category", "Відстрочка до": "deferral_until",
    "Тип відстрочки": "deferral_type", "Підстава зняття/виключення": "removal_reason",
    "Місце народження": "birth_place", "ТЦК та СП": "tck",
    "Номер протоколу ВЛК": "vlk_protocol", "Дата ВЛК": "vlk_date",
    "Постанова ВЛК": "vlk_decision", "Зареєстроване місце проживання": "registration_address",
    "Адреса проживання": "residence_address", "Телефон": "phone", "Email": "email",
    "Дата уточнення даних": "data_updated", "ЄДРПОУ": "edrpou",
}
GROUPED = {"Паспорт громадянина України (ID-картка)": "passport",
           "Закордонний паспорт": "foreign_passport", "Шкільна освітa": "education",
           "Вища освітa": "education"}
DATES = {"birth_date", "deferral_until", "vlk_date", "data_updated"}


def parse(pages) -> Parsed:
    """pages: відкриті сторінки pdfplumber."""
    section, label_at, found, groups, last = "", {}, {}, {}, (None, 0)
    name, formed, text = [], None, []
    for page in pages:
        text.append(page.extract_text() or "")
        label_at = {}
        for seg in _segments(page):
            size, x, value = seg["size"], round(seg["x0"]), seg["text"]
            if seg["top"] > 790 or size < 7.5:
                continue
            if size > 14:
                if page.page_number == 1 and seg["top"] < 180 and not section:
                    name.append(value)
                else:
                    section, label_at = value, {}
            elif size > 11:
                section, label_at = value, {}
            elif _is_grey(seg):
                if not value.startswith("Сформовано"):
                    label_at[x] = value.rstrip(" :")
            elif re.fullmatch(r"\d\d\.\d\d\.\d{4} \d\d:\d\d", value) and not section:
                formed = datetime.strptime(value, "%d.%m.%Y %H:%M")
            elif size > 9 and label_at:
                col = next((k for k in label_at if abs(k - x) < 4), None)
                if col is None:
                    continue
                key = (section, label_at[col])
                # перенесений рядок того самого значення чи наступне значення
                entry = found.setdefault(key, [])
                spot = (key, page.page_number, col)
                if spot == last[0] and seg["top"] - last[1] < 16:
                    entry[-1] += " " + value
                else:
                    entry.append(value)
                last = (spot, seg["top"])
    fields, values = {}, {}
    for (sect, label), items in found.items():
        items = [i for i in items if i not in ("-", "—")]
        if not items:
            continue
        joined = "; ".join(items)
        fields[f"{sect}: {label}" if sect in GROUPED else label] = joined
        if sect in GROUPED:
            groups.setdefault(GROUPED[sect], []).append(f"{label}: {joined}")
        elif key := SIMPLE.get(label):
            values[key] = _date(joined) if key in DATES else joined
    values.update({k: ", ".join(v) for k, v in groups.items()})
    full = " ".join(name).split()
    values.update(surname=_title(full[0]) if full else "",
                  name=_title(full[1]) if len(full) > 1 else "",
                  patronymic=" ".join(map(_title, full[2:])))
    missing = [n for n, k in (("РНОКПП", "rnokpp"), ("Дата народження", "birth_date"),
                              ("ПІБ", "surname")) if not values.get(k)]
    if formed is None:
        missing.append("Сформовано")
    return Parsed(DOC_TYPE, formed, values, fields, "\n".join(text), [], missing)
