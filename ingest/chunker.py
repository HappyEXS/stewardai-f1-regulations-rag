"""Chunking swiadomy numeracji artykulow.

Regulaminy FIA sa numerowane hierarchicznie (26., 26.1, 26.4.2). Numer artykulu
jest najwazniejsza metadana calego systemu - to on trafia do cytatu w odpowiedzi,
wiec chunking nie moze go zgubic. Dlatego najpierw tniemy tekst na sekcje po
naglowkach artykulow, a dopiero wewnatrz sekcji na kawalki o zadanej dlugosci.
"""

from __future__ import annotations

import logging
import re
from collections import Counter
from dataclasses import dataclass

logger = logging.getLogger(__name__)

#: Naglowek artykulu: numer hierarchiczny na poczatku linii, po nim tresc.
#: Wymagamy duzej litery/nawiasu po numerze, zeby nie lapac "2.4 s" z tabelek
#: ani numerow stron. To heurystyka - swiadomie konserwatywna.
#:
#: Dwa warianty numeracji, celowo o roznej surowosci:
#:
#:  - z prefiksem literowym (dokumenty sekcyjne, sezon 2026+): "B5.10.6".
#:    Kropka jest WYMAGANA, bo bez niej wzorzec lapie "F1 Cars must..." i
#:    przypisuje temu fragmentowi artykul "F1". Prawdziwe naglowki najwyzszego
#:    poziomu i tak zapisane sa jako "ARTICLE B1:", wiec nic nie tracimy.
#:  - bez prefiksu (wydania do 2025): "26.4", takze samo "26".
ARTICLE_RE = re.compile(
    r"^[ \t]{0,8}("
    r"[A-F]\d{1,2}(?:\.\d{1,3}){1,3}"  # B5.10.6 - kropka obowiazkowa
    r"|\d{1,2}(?:\.\d{1,3}){0,3}"  # 26.4 albo 26
    r")[ \t]+(?=[A-Z(\"'“])"
)

#: Naglowki zalacznikow, ktore tez chcemy zachowac jako "artykul".
APPENDIX_RE = re.compile(r"^[ \t]{0,8}(APPENDIX\s+[A-Z0-9]+)\b", re.IGNORECASE)

#: Zabezpieczenie przed datami w naglowkach stron ("05 August 2026"), ktore
#: inaczej wygladaja dokladnie jak numer artykulu z trescia od duzej litery.
#: strip_repeated_lines() usuwa je juz wczesniej, ale chunker bywa wolany
#: na pojedynczym fragmencie (--seed), gdzie ta sciezka nie dziala.
_MONTH_AFTER_NUMBER_RE = re.compile(
    r"^[ \t]{0,8}\d{1,2}[ \t]+"
    r"(January|February|March|April|May|June|July|August|September|October|November|December)\b",
    re.IGNORECASE,
)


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
    if _MONTH_AFTER_NUMBER_RE.match(line):
        return None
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


#: Cyfry sprowadzamy do "#", zeby "Page 12 of 98" i "Page 13 of 98"
#: liczyly sie jako ta sama linia boilerplate'u.
_DIGIT_RUN_RE = re.compile(r"\d+")

#: ...ale TYLKO dla krotkich linii. Naglowki i stopki sa krotkie; dluzsza linia
#: rozniaca sie od innej wylacznie liczba to zwykle tresc (np. wiersz tabeli
#: z limitem czasu albo kwota), ktorej nie wolno wyciac.
_BOILERPLATE_MAX_LEN = 80


def _boilerplate_key(line: str) -> str:
    collapsed = " ".join(line.split()).lower()
    if len(collapsed) > _BOILERPLATE_MAX_LEN:
        return collapsed
    return _DIGIT_RUN_RE.sub("#", collapsed)


def strip_repeated_lines(
    pages: list[tuple[int, str]],
    *,
    min_pages: int = 5,
    threshold: float = 0.5,
) -> list[tuple[int, str]]:
    """Usuwa linie powtarzajace sie na wiekszosci stron (naglowki i stopki).

    W prawdziwym regulaminie FIA kazda strona zaczyna sie od "05 August 2026"
    i "Issue 08". To psuje trzy rzeczy naraz:
      1. wykrywanie artykulow - "05 August" wyglada jak naglowek artykulu "05"
         i nadpisuje prawdziwy numer na kazdej stronie,
      2. jakosc embeddingow - ten sam balast w kazdym chunku rozmywa wektor,
      3. koszt - stopka jedzie do promptu razem z trescia.

    Prog 0.5 jest bezpieczny: tresc regulaminu nie powtarza sie doslownie
    na polowie stron, a naglowek strony wystepuje na kazdej.
    """
    if len(pages) < min_pages:
        return pages

    counts: Counter[str] = Counter()
    for _, text in pages:
        # Zbior, nie lista: linia powtorzona kilka razy na jednej stronie
        # liczy sie jako jedna strona.
        counts.update({_boilerplate_key(line) for line in text.splitlines() if line.strip()})

    limit = len(pages) * threshold
    boilerplate = {key for key, count in counts.items() if key and count > limit}
    if not boilerplate:
        return pages

    logger.info(
        "Usuwam %d powtarzalnych linii naglowka/stopki (prog: >%.0f%% stron)",
        len(boilerplate),
        threshold * 100,
    )
    cleaned: list[tuple[int, str]] = []
    for page_number, text in pages:
        kept = [
            line
            for line in text.splitlines()
            # Naglowek artykulu nigdy nie jest boilerplate'em, choćby statystyka
            # tak mowila. Wyciecie go kosztuje metadana, ktora trafia do cytatu -
            # to najdrozszy mozliwy blad tego modulu.
            if find_article_marker(line) is not None
            or _boilerplate_key(line) not in boilerplate
        ]
        cleaned.append((page_number, "\n".join(kept)))
    return cleaned


def chunk_pages(
    pages: list[tuple[int, str]],
    *,
    size: int,
    overlap: int,
) -> list[Chunk]:
    """Zamienia strony (numer, tekst) na chunki z metadanymi artykulu i strony."""
    result: list[Chunk] = []
    carried_article: str | None = None

    for page_number, page_text in strip_repeated_lines(pages):
        if not page_text or not page_text.strip():
            continue
        for section in split_into_sections(page_text, initial_article=carried_article):
            carried_article = section.article
            for piece in chunk_text(section.text, size=size, overlap=overlap):
                result.append(
                    Chunk(content=piece, article=section.article, page=page_number)
                )
    return result
