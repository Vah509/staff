"""Проверки формата. Ошибки не дают сохранить, предупреждения подтверждает человек."""
import re
from datetime import date


def rnokpp_warnings(code: str, birth: str) -> list[str]:
    out = []
    d = [int(c) for c in code]
    if sum(a * b for a, b in zip((-1, 5, 7, 9, 4, 6, 10, 5, 7), d)) % 11 % 10 != d[9]:
        out.append("РНОКПП: не сходиться контрольна цифра")
    if birth and (date.fromisoformat(birth) - date(1899, 12, 31)).days != int(code[:5]):
        out.append("РНОКПП не відповідає даті народження")
    return out


def check(v: dict, formed: date | None) -> tuple[list[str], list[str]]:
    """v: значения с датами в ISO."""
    errors, warn = [], []
    if not (v.get("surname") and v.get("name")):
        errors.append("Вкажіть прізвище та ім'я")
    birth = v.get("birth_date", "")
    if not birth:
        errors.append("Вкажіть дату народження")
    code = v.get("rnokpp", "")
    if not re.fullmatch(r"\d{10}", code):
        errors.append("РНОКПП: потрібно 10 цифр")
    else:
        warn += rnokpp_warnings(code, birth)
    for key, pattern, text in (
        ("registry_number", r"\d{21}", "Номер в реєстрі: очікується 21 цифра"),
        ("vos", r"\d{6}", "ВОС: очікується 6 цифр"),
        ("phone", r"380\d{9}", "Телефон: очікується 380 і ще 9 цифр"),
        ("email", r"[^@\s]+@[^@\s]+\.[^@\s]+", "Email: неправильний формат"),
    ):
        if v.get(key) and not re.fullmatch(pattern, v[key]):
            warn.append(text)
    for key in ("surname", "name", "patronymic"):
        if re.search(r"[A-Za-z0-9]", v.get(key, "")):
            warn.append("ПІБ: є латиниця або цифри")
            break
    if birth and v.get("vlk_date", "") and v["vlk_date"] < birth:
        warn.append("Дата ВЛК раніше дати народження")
    if formed and v.get("valid_until") and v["valid_until"] < formed.isoformat():
        warn.append("«Дійсний до» раніше дати формування")
    return errors, warn
