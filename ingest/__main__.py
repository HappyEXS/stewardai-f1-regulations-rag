"""Ingest - OSOBNY skrypt, nie dzialajaca usluga.

Faza offline calego systemu: PDF -> chunki z numerem artykulu -> embeddingi ->
Postgres. Uruchamiany na zadanie, w tym samym obrazie co aplikacja:

    docker compose run --rm app python -m ingest --seed
    docker compose run --rm app python -m ingest --pdf /data/fia_sporting_2026.pdf \
        --regulation-type sporting --year 2026 --source-url https://www.fia.com/...

Ingest jest idempotentny: powtorne uruchomienie na tym samym pliku nie tworzy
duplikatow (klucz: sha256 tresci + metadanych). --replace nadpisuje caly zestaw.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

from app.config import REGULATION_TYPES, get_settings
from app.db.migrate import run_migrations
from app.embeddings.encoder import Encoder
from ingest.chunker import Chunk, chunk_pages, chunk_text
from ingest.loader import load_chunks
from ingest.pdf import parse_pdf

logger = logging.getLogger("ingest")

SAMPLE_PATH = Path(__file__).resolve().parent / "samples" / "sporting_2026_sample.json"


def build_parser() -> argparse.ArgumentParser:
    settings = get_settings()
    parser = argparse.ArgumentParser(
        prog="python -m ingest",
        description="Ladowanie regulacji do bazy wektorowej StewardAI.",
    )
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--pdf", type=Path, help="sciezka do PDF-a z regulacjami")
    source.add_argument(
        "--seed",
        action="store_true",
        help=f"zaladuj wbudowane fragmenty demo ({SAMPLE_PATH.name})",
    )
    parser.add_argument(
        "--regulation-type",
        choices=REGULATION_TYPES,
        default=settings.default_regulation_type,
    )
    parser.add_argument("--year", type=int, default=settings.default_year)
    parser.add_argument("--source-url", default=None, help="link do zrodla, trafia do cytatu")
    parser.add_argument("--chunk-size", type=int, default=settings.chunk_size)
    parser.add_argument("--chunk-overlap", type=int, default=settings.chunk_overlap)
    parser.add_argument(
        "--replace",
        action="store_true",
        help="usun wczesniejsze chunki dla (regulation_type, year, source_url) przed zapisem",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="tylko parsowanie i chunking - bez embeddingow i bez zapisu do bazy",
    )
    return parser


def load_sample(args: argparse.Namespace) -> tuple[list[Chunk], str, int, str | None]:
    data = json.loads(SAMPLE_PATH.read_text(encoding="utf-8"))
    chunks: list[Chunk] = []
    for fragment in data["fragments"]:
        # Fragmenty demo sa krotkie, ale i tak przepuszczamy je przez chunk_text -
        # ta sama sciezka co PDF, wiec demo testuje realny kod, nie skrot.
        for piece in chunk_text(
            fragment["content"], size=args.chunk_size, overlap=args.chunk_overlap
        ):
            chunks.append(
                Chunk(content=piece, article=fragment.get("article"), page=fragment.get("page"))
            )
    # regulation_type i year zawsze maja wartosc z CLI (domyslnie z configu).
    # Z pliku bierzemy tylko source_url, jesli nie podano go w wywolaniu.
    source_url = args.source_url or data.get("source_url")
    return chunks, args.regulation_type, args.year, source_url


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    settings = get_settings()
    logging.basicConfig(
        level=settings.log_level.upper(), format="%(levelname)-8s %(name)s: %(message)s"
    )

    if args.seed:
        chunks, regulation_type, year, source_url = load_sample(args)
        origin = SAMPLE_PATH.name
    else:
        pages = parse_pdf(args.pdf)
        chunks = chunk_pages(pages, size=args.chunk_size, overlap=args.chunk_overlap)
        regulation_type, year, source_url = (
            args.regulation_type,
            args.year,
            args.source_url,
        )
        origin = args.pdf.name

    if not chunks:
        logger.error("%s: zero chunkow do zaladowania", origin)
        return 1

    with_article = sum(1 for c in chunks if c.article)
    logger.info(
        "%s -> %d chunkow (%d z numerem artykulu), %s %s",
        origin,
        len(chunks),
        with_article,
        regulation_type,
        year,
    )

    if args.dry_run:
        for chunk in chunks[:5]:
            preview = " ".join(chunk.content.split())[:120]
            logger.info("  [art=%s s.%s] %s...", chunk.article, chunk.page, preview)
        logger.info("--dry-run: nic nie zapisano")
        return 0

    # Schemat moze jeszcze nie istniec, jesli ingest odpalono przed aplikacja.
    import asyncio

    asyncio.run(run_migrations(settings))

    encoder = Encoder(settings)
    logger.info("Licze embeddingi dla %d chunkow...", len(chunks))
    embeddings = encoder.encode_passages([c.content for c in chunks])

    stats = load_chunks(
        settings=settings,
        chunks=chunks,
        embeddings=embeddings,
        regulation_type=regulation_type,
        year=year,
        source_url=source_url,
        replace=args.replace,
    )
    logger.info(
        "Gotowe: zapisano %d, pominieto jako duplikaty %d, usunieto wczesniejszych %d",
        stats.inserted,
        stats.skipped,
        stats.deleted,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
