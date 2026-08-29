"""Chunking swiadomy numeracji artykulow.

Regulaminy FIA sa numerowane hierarchicznie (26., 26.1, 26.4.2). Numer artykulu
jest najwazniejsza metadana calego systemu - to on trafia do cytatu w odpowiedzi,
wiec chunking nie moze go zgubic. Dlatego najpierw tniemy tekst na sekcje po
naglowkach artykulow, a dopiero wewnatrz sekcji na kawalki o zadanej dlugosci.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

#: Naglowek artykulu: numer hierarchiczny na poczatku linii, po nim tresc.
#: Wymagamy duzej litery/nawiasu po numerze, zeby nie lapac "2.4 s" z tabelek
#: ani numerow stron. To heurystyka - swiadomie konserwatywna.
ARTICLE_RE = re.compile(r"^[ \t]{0,8}(\d{1,2}(?:\.\d{1,3}){0,3})[ \t]+(?=[A-Z(\"'“])")

#: Naglowki zalacznikow, ktore tez chcemy zachowac jako "artykul".
APPENDIX_RE = re.compile(r"^[ \t]{0,8}(APPENDIX\s+[A-Z0-9]+)\b", re.IGNORECASE)


@dataclass
class Chunk:
    content: str
    article: str | None
    page: int | None


@dataclass
class Section:
    article: str | None
    text: str


def find_article_marker(line: str) -> str | None:
    """Zwraca numer artykulu, jesli linia jest jego naglowkiem."""
    match = ARTICLE_RE.match(line)
    if match:
        return match.group(1)
    match = APPENDIX_RE.match(line)
    if match:
        return " ".join(match.group(1).split()).upper()
    return None


def split_into_sections(text: str, initial_article: str | None = None) -> list[Section]:
    """Tnie tekst na sekcje, kazda z przypisanym numerem artykulu.

    `initial_article` przenosi kontekst z poprzedniej strony - artykul czesto
    przechodzi przez lamanie strony i bez tego pierwszy chunk kolejnej strony
    zostalby bez numeru.
    """
    sections: list[Section] = []
    current_article = initial_article
    buffer: list[str] = []

    def flush() -> None:
        if buffer and "".join(buffer).strip():
            sections.append(Section(article=current_article, text="\n".join(buffer).strip()))
        buffer.clear()

    for line in text.splitlines():
        marker = find_article_marker(line)
        if marker is not None:
            flush()
            current_article = marker
        buffer.append(line)

    flush()
    return sections


def chunk_text(text: str, size: int, overlap: int) -> list[str]:
    """Tnie tekst na kawalki <= `size` znakow, lamiac na granicach akapitow/zdan.

    Overlap powtarza ogon poprzedniego kawalka, zeby zdanie przeciete na styku
    dwoch chunkow bylo w calosci obecne przynajmniej w jednym z nich.
    """
    if size <= 0:
        raise ValueError("chunk_size musi byc dodatni")
    if overlap < 0 or overlap >= size:
        raise ValueError("chunk_overlap musi byc w przedziale [0, chunk_size)")

    normalized = re.sub(r"\n{3,}", "\n\n", text.strip())
    if not normalized:
        return []
    if len(normalized) <= size:
        return [normalized]

    chunks: list[str] = []
    start = 0
    while start < len(normalized):
        end = min(start + size, len(normalized))
        if end < len(normalized):
            # Szukamy najlepszej granicy w ostatniej 1/3 okna: akapit > zdanie > spacja.
            window_start = start + (2 * size) // 3
            for pattern in ("\n\n", ". ", "\n", " "):
                cut = normalized.rfind(pattern, window_start, end)
                if cut != -1:
                    end = cut + len(pattern)
                    break
        piece = normalized[start:end].strip()
        if piece:
            chunks.append(piece)
        if end >= len(normalized):
            break
        start = max(end - overlap, start + 1)
    return chunks


def chunk_pages(
    pages: list[tuple[int, str]],
    *,
    size: int,
    overlap: int,
) -> list[Chunk]:
    """Zamienia strony (numer, tekst) na chunki z metadanymi artykulu i strony."""
    result: list[Chunk] = []
    carried_article: str | None = None

    for page_number, page_text in pages:
        if not page_text or not page_text.strip():
            continue
        for section in split_into_sections(page_text, initial_article=carried_article):
            carried_article = section.article
            for piece in chunk_text(section.text, size=size, overlap=overlap):
                result.append(
                    Chunk(content=piece, article=section.article, page=page_number)
                )
    return result
