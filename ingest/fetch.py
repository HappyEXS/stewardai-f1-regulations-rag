"""CLI pobierania oficjalnych regulaminow FIA.

    # co jest dostepne (bez pobierania niczego)
    docker compose run --rm app python -m ingest.fetch --list

    # pobierz regulamin sportowy 2026 i od razu zaladuj do bazy
    docker compose run --rm app python -m ingest.fetch --year 2026 --type sporting --ingest

    # pobierz wszystkie sekcje sezonu 2026, bez ingestu
    docker compose run --rm app python -m ingest.fetch --year 2026 --all

Pobieranie i ingest sa idempotentne: istniejacy plik nie jest sciagany ponownie,
a ten sam fragment nie trafia do bazy drugi raz.
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from app.config import REGULATION_TYPES, get_settings
from ingest.fia_source import (
    RegulationDocument,
    download,
    fetch_listing,
    polite_pause,
    select_latest,
)

logger = logging.getLogger("ingest.fetch")

DEFAULT_DEST = Path("/data")


def build_parser() -> argparse.ArgumentParser:
    settings = get_settings()
    parser = argparse.ArgumentParser(
        prog="python -m ingest.fetch",
        description="Pobiera oficjalne regulaminy F1 ze strony FIA.",
    )
    parser.add_argument(
        "--list",
        action="store_true",
        dest="list_only",
        help="wypisz dostepne dokumenty i zakoncz",
    )
    parser.add_argument("--year", type=int, default=None, help="sezon, np. 2026")
    parser.add_argument(
        "--type",
        dest="regulation_type",
        choices=REGULATION_TYPES,
        default=None,
        help="typ regulacji (domyslnie: sporting, chyba ze --all)",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        dest="all_types",
        help="wszystkie typy regulacji dla wybranego roku",
    )
    parser.add_argument(
        "--all-issues",
        action="store_true",
        help="nie ograniczaj do najnowszego wydania kazdego dokumentu",
    )
    parser.add_argument("--out", type=Path, default=DEFAULT_DEST, help="katalog docelowy")
    parser.add_argument("--overwrite", action="store_true", help="pobierz ponownie mimo istniejacego pliku")
    parser.add_argument(
        "--ingest",
        action="store_true",
        help="po pobraniu zaladuj dokumenty do bazy (parse -> chunking -> embeddingi -> zapis)",
    )
    parser.add_argument(
        "--replace",
        action="store_true",
        help="przy --ingest: nadpisz wczesniejsze chunki tego dokumentu",
    )
    parser.add_argument("--chunk-size", type=int, default=settings.chunk_size)
    parser.add_argument("--chunk-overlap", type=int, default=settings.chunk_overlap)
    return parser


def choose(documents: list[RegulationDocument], args: argparse.Namespace) -> list[RegulationDocument]:
    selected = documents if args.all_issues else select_latest(documents)

    if args.year is not None:
        selected = [d for d in selected if d.year == args.year]
    if not args.all_types:
        # Domyslnie interesuje nas modul sportowy - zgodnie z zakresem projektu.
        wanted = args.regulation_type or "sporting"
        selected = [d for d in selected if d.regulation_type == wanted]
    elif args.regulation_type:
        selected = [d for d in selected if d.regulation_type == args.regulation_type]

    return sorted(selected, key=lambda d: (d.year, d.section))


def run_ingest(path: Path, document: RegulationDocument, args: argparse.Namespace) -> int:
    """Wola istniejacy pipeline ingestu - bez duplikowania jego logiki."""
    from ingest.__main__ import main as ingest_main

    argv = [
        "--pdf", str(path),
        "--regulation-type", document.regulation_type,
        "--year", str(document.year),
        "--source-url", document.url,
        "--chunk-size", str(args.chunk_size),
        "--chunk-overlap", str(args.chunk_overlap),
    ]
    if args.replace:
        argv.append("--replace")
    return ingest_main(argv)


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    settings = get_settings()
    logging.basicConfig(
        level=settings.log_level.upper(), format="%(levelname)-8s %(name)s: %(message)s"
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)

    documents = fetch_listing(settings)
    selected = choose(documents, args)

    # --list dziala takze wtedy, gdy filtry nic nie zwrocily - wlasnie po to,
    # zeby zobaczyc, co w ogole jest dostepne.
    if args.list_only:
        latest = select_latest(documents)
        print(f"\nDostepne dokumenty (najnowsze wydania: {len(latest)} z {len(documents)}):\n")
        for document in sorted(latest, key=lambda d: (-d.year, d.section)):
            print(f"  {document}")
        print(f"\nPo filtrach ({len(selected)}):\n")
        for document in selected:
            print(f"  {document}\n      {document.url}")
        return 0

    if not selected:
        logger.error(
            "Zaden dokument nie pasuje do filtrow (rok=%s, typ=%s). "
            "Uruchom z --list, zeby zobaczyc dostepne.",
            args.year,
            args.regulation_type or ("wszystkie" if args.all_types else "sporting"),
        )
        return 1

    logger.info("Do pobrania: %d dokumentow", len(selected))
    downloaded: list[tuple[Path, RegulationDocument]] = []
    for index, document in enumerate(selected):
        if index:
            polite_pause(settings)
        path = download(document, args.out, settings, overwrite=args.overwrite)
        downloaded.append((path, document))

    if not args.ingest:
        print("\nPobrane pliki:")
        for path, document in downloaded:
            print(f"  {path}  <- {document}")
        print("\nZaladuj je do bazy przez --ingest albo recznie:")
        for path, document in downloaded:
            print(
                f"  python -m ingest --pdf {path} --regulation-type {document.regulation_type} "
                f"--year {document.year} --source-url {document.url}"
            )
        return 0

    failures = 0
    for path, document in downloaded:
        logger.info("=== Ingest: %s", document)
        if run_ingest(path, document, args) != 0:
            logger.error("Ingest nie powiodl sie dla %s", path.name)
            failures += 1
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
