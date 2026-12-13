"""Генерирует вымышленные образцы по макету Резерв+. Запуск вручную (нужен reportlab):
python tests/make_samples.py"""
from pathlib import Path

from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

H = 842
OUT = Path(__file__).parent / "samples"
pdfmetrics.registerFont(TTFont("F", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"))


def build(path, deferral=True, unknown=False):
    c = canvas.Canvas(str(path), pagesize=(596, H))

    def put(x, top, text, size=10, grey=False):
        c.setFillGray(0.51 if grey else 0)
        c.setFont("F", size)
        c.drawString(x, H - top - size, text)

    def pair(x, top, label, *lines):
        put(x, top, label, 8, True)
        for i, line in enumerate(lines):
            put(x, top + 12 + 12 * i, line)

    put(138, 29, "Військово-обліковий документ", 8)
    put(138, 43, "Сформовано: 01.02.2026, 09:15", 8, True)
    put(48, 67, "Військовозобовʼязаний", 8)
    put(41, 91, "ТЕСТЕНКО-ПРИКЛАД ТАРАС", 17.5)
    put(41, 114, "Тарасович", 17.5)
    pair(41, 142, "Дата народження", "02.03.1990")
    pair(201, 142, "Дійсний до *", "01.03.2027")
    pair(356, 142, "РНОКПП", "3293300016")
    pair(41, 178, "Категорія обліку", "Військовозобов'язаний")
    pair(201, 178, "Підстава зняття\\виключення", "—")
    pair(41, 221, "ТЦК та СП", "Тестовий районний територіальний центр комплектування та",
         "соціальної підтримки")
    pair(41, 267, "Звання", "Солдат")
    pair(320, 267, "Номер в реєстрі Оберіг", "000000000000000000001")
    pair(476, 267, "ВОС", "000000")
    put(41, 301, "Тестова спеціальність,Технік")
    if deferral:
        pair(41, 332, "Тип відстрочки:", "п.4 ч.3 ст.23")
        pair(477, 332, "Відстрочка до", "01.03.2027")
    pair(41, 375, "Причина звернення до Нацполіції", "-")
    pair(477, 375, "Дата звернення:", "—")
    pair(41, 418, "Постанова ВЛК", "Придатний")
    pair(477, 418, "Дата ВЛК", "05.06.2025")
    pair(41, 452, "Група інвалідності", "-")
    pair(477, 452, "Діє до", "—")
    pair(41, 486, "Причина інвалідності", "-")
    pair(41, 531, "Адреса проживання", "Україна, Тестова область, с", "Прикладне, вул. Тестова,",
         "б. 1")
    pair(270, 531, "Телефон", "380000000000")
    pair(41, 606, "Email", "TEST@EXAMPLE.COM")
    put(63, 663, "Дані уточнено вчасно", 8)
    pair(270, 657, "Дата уточнення даних", "07.08.2025")
    if unknown:
        pair(356, 606, "Нове поле", "значення")
    put(41, 799, "* Вигаданий зразок для тестів.", 7, True)
    c.save()


if __name__ == "__main__":
    build(OUT / "rezerv_full.pdf")
    build(OUT / "rezerv_new_field.pdf", deferral=False, unknown=True)
