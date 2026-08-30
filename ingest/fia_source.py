"""Pobieranie oficjalnych regulaminow F1 z serwisu FIA.

FIA **nie udostepnia publicznego API** (api.fia.com to alias tego samego
serwisu Drupal i zwraca HTML, nie JSON). Zrodlem prawdy jest strona z lista
dokumentow, a same regulaminy to PDF-y pod /system/files/documents/.

Metadane wyciagamy z nazw plikow, nie z okolicznego HTML-a - to znacznie
odporniejsze na przebudowy szablonu strony. FIA uzywa dwoch schematow:

  1. WSPOLCZESNY (sezon 2026+): jeden dokument podzielony na sekcje A-F
     fia_2026_f1_regulations_-_section_b_sporting_-_iss_08_-_2026-08-05.pdf
         ^^^^                          ^^^^^^^^^^^^^^^^    ^^

  2. STARSZY (do sezonu 2025): osobny plik na kazdy rodzaj regulacji
     fia_2025_formula_1_sporting_regulations_-_issue_5_-_2025-04-30.pdf
     2025_fia_formula_1_pu_financial_regulations_-_issue_8_-_2025-07-31.pdf
     (rok wystepuje przed albo po "fia_", wydanie to "issue_N", nie "iss_NN")

Czesc starszych plikow finansowych NIE MA roku w nazwie
(fia_formula_1_financial_regulations_-_issue_23_-_2025-02-26.pdf). Takie
pomijamy z ostrzezeniem, zamiast wnioskowac sezon z daty publikacji - blednie
przypisany rok trafilby wprost do cytatu w odpowiedzi.

Uprzejmosc wobec serwera: robots.txt fia.com deklaruje `Crawl-delay: 10`
i respektujemy go (FIA_CRAWL_DELAY_S). Sciezki /regulation i /system/files
nie sa objete zadna regula Disallow.
"""

from __future__ import annotations

import logging
import re
import time
from dataclasses import dataclass
from pathlib import Path

import httpx

from app.config import Settings

logger = logging.getLogger(__name__)

#: Litera sekcji (schemat wspolczesny) -> regulation_type.
#: D i E to obie regulacje finansowe (zespoly / producenci jednostek napedowych),
#: wiec maja ten sam typ, ale pozostaja osobnymi dokumentami.
SECTION_TO_TYPE: dict[str, str] = {
    "a": "general",
    "b": "sporting",
    "c": "technical",
    "d": "financial",
    "e": "financial",
    "f": "operational",
}

#: Slowo w nazwie (schemat starszy) -> regulation_type. Kolejnosc ma znaczenie
#: tylko o tyle, ze etykieta "pu_financial" i tak trafia do `series` w calosci.
_LEGACY_TYPE_MARKERS: tuple[tuple[str, str], ...] = (
    ("sporting", "sporting"),
    ("technical", "technical"),
    ("operational", "operational"),
    ("financial", "financial"),
    ("general", "general"),
)

# Schemat wspolczesny. Uwagi na realne warianty:
#  - wydanie zapisywane jako iss_8 albo iss_08,
#  - etykieta sekcji miewa wlasny separator "_-_" ("section_d_financial_-_f1_teams"),
#  - Drupal doklada sufiks po dacie przy ponownym uploadzie ("..._2026-08-05_7.pdf").
_SECTION_RE = re.compile(
    r"https://[^\"'\s]*?/fia_(?P<year>\d{4})_f1_regulations_-_section_"
    r"(?P<section>[a-f])_(?P<label>[a-z0-9_-]*?)"
    r"_-_iss_(?P<issue>\d+)"
    r"(?:_-_(?P<date>\d{4}-\d{2}-\d{2}))?"
    r"[^\"'\s]*?\.pdf",
    re.IGNORECASE,
)

# Schemat starszy. Rok bywa przed "fia_" albo po nim - oba warianty wystepuja
# realnie na stronie, dlatego dwie nazwane grupy zamiast jednej.
_LEGACY_RE = re.compile(
    r"https://[^\"'\s]*?/(?:fia_(?P<year_after>\d{4})_|(?P<year_before>\d{4})_fia_)"
    r"formula_1_(?P<label>[a-z0-9_]*?)regulations_-_issue_(?P<issue>\d+)"
    r"(?:_-_(?P<date>\d{4}-\d{2}-\d{2}))?"
    r"[^\"'\s]*?\.pdf",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class RegulationDocument:
    url: str
    year: int
    #: Stabilny identyfikator serii dokumentu w obrebie sezonu: litera sekcji
    #: ("b") w schemacie wspolczesnym albo etykieta ("pu_financial") w starszym.
    #: To klucz deduplikacji wydan - dzieki niemu regulacje finansowe zespolow
    #: i producentow PU nie zjadaja sie nawzajem mimo wspolnego typu.
    series: str
    regulation_type: str
    issue: int
    published: str | None
    section: str | None = None

    @property
    def filename(self) -> str:
        """Stabilna nazwa lokalna - to po niej wykrywamy, ze plik juz mamy.

        Schemat wspolczesny zachowuje litere sekcji (jest czescia tozsamosci
        dokumentu), starszy uzywa samej etykiety, zeby nie powtarzac
        "sporting_sporting".
        """
        label = f"section_{self.section}_{self.regulation_type}" if self.section else self.series
        return f"fia_{self.year}_{label}_iss{self.issue:02d}.pdf"

    def __str__(self) -> str:
        where = f"sekcja {self.section.upper()}" if self.section else self.series
        date = f" [{self.published}]" if self.published else ""
        return f"{self.year} {where} ({self.regulation_type}) wyd. {self.issue:02d}{date}"


def _legacy_type(label: str) -> tuple[str, str] | None:
    """(regulation_type, series) dla starszego schematu; None jesli nierozpoznany."""
    normalized = label.strip("_").lower()
    for marker, regulation_type in _LEGACY_TYPE_MARKERS:
        if marker in normalized:
            # series zachowuje pelna etykiete, wiec "pu_financial" != "financial".
            return regulation_type, normalized
    return None


def parse_listing(html: str) -> list[RegulationDocument]:
    """Wyciaga dokumenty regulaminowe z HTML-a listy.

    Nierozpoznane pliki sa pomijane - na stronie FIA leza obok siebie takze
    zalaczniki, formularze i dokumenty innych mistrzostw.
    """
    documents: dict[str, RegulationDocument] = {}

    for match in _SECTION_RE.finditer(html):
        section = match.group("section").lower()
        regulation_type = SECTION_TO_TYPE.get(section)
        if regulation_type is None:
            logger.warning("Nieznana sekcja %r - pomijam %s", section, match.group(0))
            continue
        document = RegulationDocument(
            url=match.group(0),
            year=int(match.group("year")),
            series=section,
            section=section,
            regulation_type=regulation_type,
            issue=int(match.group("issue")),
            published=match.group("date"),
        )
        # Ten sam URL potrafi wystapic wielokrotnie na stronie.
        documents[document.url] = document

    for match in _LEGACY_RE.finditer(html):
        if match.group(0) in documents:
            continue
        resolved = _legacy_type(match.group("label"))
        if resolved is None:
            logger.warning("Nierozpoznany typ regulacji - pomijam %s", match.group(0))
            continue
        regulation_type, series = resolved
        year = match.group("year_after") or match.group("year_before")
        document = RegulationDocument(
            url=match.group(0),
            year=int(year),
            series=series,
            section=None,
            regulation_type=regulation_type,
            issue=int(match.group("issue")),
            published=match.group("date"),
        )
        documents[document.url] = document

    return list(documents.values())


def select_latest(documents: list[RegulationDocument]) -> list[RegulationDocument]:
    """Zostawia najnowsze wydanie kazdej serii dokumentu w kazdym sezonie.

    FIA publikuje poprawki w trakcie sezonu (wyd. 04 ... 08 dla sezonu 2026).
    Ingest starszego wydania obok nowszego zapelnilby baze sprzecznymi zapisami,
    a retrieval nie ma jak rozstrzygnac, ktory z nich obowiazuje.
    """
    best: dict[tuple[int, str], RegulationDocument] = {}
    for document in documents:
        key = (document.year, document.series)
        current = best.get(key)
        if current is None or document.issue > current.issue:
            best[key] = document
    return sorted(best.values(), key=lambda d: (d.year, d.series))


def fetch_listing(settings: Settings) -> list[RegulationDocument]:
    logger.info("Pobieram liste dokumentow: %s", settings.fia_listing_url)
    response = httpx.get(
        settings.fia_listing_url,
        headers={"User-Agent": settings.fia_user_agent},
        timeout=settings.fia_http_timeout_s,
        follow_redirects=True,
    )
    response.raise_for_status()
    documents = parse_listing(response.text)
    if not documents:
        raise RuntimeError(
            f"Nie znalazlem zadnego regulaminu pod {settings.fia_listing_url}. "
            f"FIA prawdopodobnie zmienila schemat nazw plikow albo adres listy - "
            f"sprawdz FIA_LISTING_URL i wzorce w ingest/fia_source.py."
        )
    logger.info("Znaleziono %d dokumentow (wszystkie wydania)", len(documents))
    return documents


def download(
    document: RegulationDocument,
    destination: Path,
    settings: Settings,
    *,
    overwrite: bool = False,
) -> Path:
    """Pobiera PDF do `destination`. Istniejacy plik pomija (idempotencja)."""
    destination.mkdir(parents=True, exist_ok=True)
    target = destination / document.filename

    if target.exists() and not overwrite:
        logger.info("%s - juz pobrany (%s), pomijam", document, target.name)
        return target

    logger.info("Pobieram %s -> %s", document, target.name)
    with httpx.stream(
        "GET",
        document.url,
        headers={"User-Agent": settings.fia_user_agent},
        timeout=settings.fia_http_timeout_s,
        follow_redirects=True,
    ) as response:
        response.raise_for_status()
        # Zapis przez plik tymczasowy: przerwane pobieranie nie zostawia
        # obcietego PDF-a, ktory ingest wzialby za poprawny.
        partial = target.with_suffix(".part")
        with partial.open("wb") as handle:
            for chunk in response.iter_bytes(chunk_size=65536):
                handle.write(chunk)
        partial.replace(target)

    logger.info("Zapisano %s (%.1f MB)", target.name, target.stat().st_size / (1024 * 1024))
    return target


def polite_pause(settings: Settings) -> None:
    """Crawl-delay z robots.txt fia.com miedzy kolejnymi pobraniami."""
    if settings.fia_crawl_delay_s > 0:
        logger.debug("Czekam %.0fs (crawl-delay)", settings.fia_crawl_delay_s)
        time.sleep(settings.fia_crawl_delay_s)
