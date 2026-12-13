"""Вигаданий зразок «Оберіг» (потрібен reportlab): python tests/make_oberig.py"""
from pathlib import Path

from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

pdfmetrics.registerFont(TTFont("F", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"))
c = canvas.Canvas(str(Path(__file__).parent / "samples" / "oberig_full.pdf"), pagesize=(596, 842))


def put(x, top, text, size=10, grey=False):
    c.setFillGray(0.51 if grey else 0)
    c.setFont("F", size)
    c.drawString(x, 842 - top - size, text)


def pair(x, top, label, *lines):
    put(x, top, label, 8, True)
    for i, line in enumerate(lines):
        put(x, top + 11 + 12 * i, line)


put(41, 37, "Розширені дані з Єдиного державного реєстру призовників,", 8)
put(439, 120, "Сформовано:", 8, True)
put(439, 132, "01.03.2026 10:00")
put(70, 122, "ЗРАЗОК ІВАН Петрович", 19)
pair(70, 186, "Дата народження", "01.02.1990")
pair(345, 186, "РНОКПП", "1234567890")
pair(70, 543, "Зареєстроване місце проживання", "м. Тестове, вул. Вигадана, б. 1,", "кв. 2")
c.showPage()
put(70, 114, "Документи", 19)
put(70, 150, "Закордонний паспорт", 12.5)
for top, number in ((181, "111111"), (260, "222222")):
    pair(237, top, "Номер паспорта", number)
c.save()
