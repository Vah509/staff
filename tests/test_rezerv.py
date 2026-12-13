import io
from datetime import datetime
from pathlib import Path

import pytest

from app.parsers.rezerv import ParseError, parse

SAMPLES = Path(__file__).parent / "samples"


def test_full_document():
    doc = parse(SAMPLES / "rezerv_full.pdf")
    v = doc.values
    assert doc.formed_at == datetime(2026, 2, 1, 9, 15)
    assert (v["surname"], v["name"], v["patronymic"]) == ("Тестенко-Приклад", "Тарас", "Тарасович")
    assert v["rnokpp"] == "3293300016"
    assert v["birth_date"] == "1990-03-02"
    assert v["rank"] == "Солдат"
    assert v["vos"] == "000000"
    assert v["vos_name"] == "Тестова спеціальність,Технік"
    assert v["tck"].endswith("соціальної підтримки")
    assert v["residence_address"] == "Україна, Тестова область, с Прикладне, вул. Тестова, б. 1"
    assert v["deferral_type"] == "п.4 ч.3 ст.23"
    assert v["removal_reason"] == "" and v["police_date"] == ""
    assert v["status_badge"] == "Військовозобовʼязаний"
    assert v["data_status"] == "Дані уточнено вчасно"
    assert doc.new_fields == [] and doc.missing_fields == []


def test_new_field_and_no_deferral():
    doc = parse(SAMPLES / "rezerv_new_field.pdf")
    assert doc.new_fields == ["Нове поле"]
    assert doc.fields["Нове поле"] == "значення"
    assert "deferral_type" not in doc.values
    assert doc.missing_fields == []


def test_not_a_pdf():
    with pytest.raises(ParseError):
        parse(io.BytesIO(b"not a pdf"))
