from pathlib import Path

from app.parsers.detect import parse
from app.review import _filled

SAMPLES = Path(__file__).parent / "samples"


def test_detect_and_parse_oberig():
    doc = parse(SAMPLES / "oberig_full.pdf")
    assert doc.doc_type == "oberig" and not doc.missing_fields
    v = doc.values
    assert (v["surname"], v["name"], v["patronymic"]) == ("Зразок", "Іван", "Петрович")
    assert v["rnokpp"] == "1234567890" and v["birth_date"] == "1990-02-01"
    assert v["registration_address"] == "м. Тестове, вул. Вигадана, б. 1, кв. 2"
    assert "111111" in v["foreign_passport"] and "222222" in v["foreign_passport"]
    assert _filled(doc, {**v, "rank": ""}).get("rank") is None


def test_detect_rezerv():
    assert parse(SAMPLES / "rezerv_full.pdf").doc_type == "rezerv"
