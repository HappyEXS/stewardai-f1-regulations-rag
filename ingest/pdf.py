"""Ekstrakcja tekstu z PDF-a, strona po stronie."""

from __future__ import annotations

import logging
from pathlib import Path

logger = logging.getLogger(__name__)


def parse_pdf(path: Path) -> list[tuple[int, str]]:
    """Zwraca [(numer_strony_1-based, tekst), ...].

    Numer strony trafia do metadanych chunku, wiec cytat w odpowiedzi da sie
    zweryfikowac w oryginalnym dokumencie.
    """
    from pypdf import PdfReader

    if not path.is_file():
        raise FileNotFoundError(f"Nie znaleziono pliku PDF: {path}")

    reader = PdfReader(str(path))
    pages: list[tuple[int, str]] = []
    for index, page in enumerate(reader.pages, start=1):
        try:
            text = page.extract_text() or ""
        except Exception as exc:  # noqa: BLE001 - jedna zla strona nie psuje ingestu
            logger.warning("Strona %d: nie udalo sie wyciagnac tekstu (%s)", index, exc)
            text = ""
        pages.append((index, text))

    non_empty = sum(1 for _, t in pages if t.strip())
    logger.info("PDF %s: %d stron, %d z tekstem", path.name, len(pages), non_empty)
    if non_empty == 0:
        raise ValueError(
            f"{path.name}: zero tekstu do wyciagniecia. To prawdopodobnie skan - "
            f"potrzebny bylby OCR, ktorego szkielet nie zawiera."
        )
    return pages
