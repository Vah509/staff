"""Визначення типу документа за текстом, не за назвою файлу."""
import pdfplumber

from app.parsers import oberig, rezerv


def parse(source) -> rezerv.Parsed:
    try:
        with pdfplumber.open(source) as pdf:
            head = " ".join((pdf.pages[0].extract_text() or "").split())
            if oberig.MARK in head:
                return oberig.parse(pdf.pages)
    except Exception as err:
        raise rezerv.ParseError(f"не вдалося прочитати PDF: {err}") from err
    if hasattr(source, "seek"):
        source.seek(0)
    return rezerv.parse(source)
