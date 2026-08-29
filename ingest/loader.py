"""Zapis chunkow do Postgresa - idempotentny."""

from __future__ import annotations

import hashlib
import logging
from dataclasses import dataclass

import psycopg

from app.config import Settings
from app.db.pool import vector_literal
from ingest.chunker import Chunk

logger = logging.getLogger(__name__)

INSERT_SQL = """
    INSERT INTO chunks
        (content, embedding, regulation_type, year, article, source_url, page, content_hash)
    VALUES
        (%(content)s, %(embedding)s::vector, %(regulation_type)s, %(year)s,
         %(article)s, %(source_url)s, %(page)s, %(content_hash)s)
    ON CONFLICT (content_hash) DO NOTHING
"""

DELETE_SQL = """
    DELETE FROM chunks
    WHERE regulation_type = %(regulation_type)s
      AND year = %(year)s
      AND source_url IS NOT DISTINCT FROM %(source_url)s
"""


@dataclass
class IngestStats:
    parsed: int = 0
    inserted: int = 0
    skipped: int = 0
    deleted: int = 0


def content_hash(
    *, content: str, regulation_type: str, year: int, article: str | None
) -> str:
    """Klucz idempotencji.

    Obejmuje tresc I metadane, wiec ten sam akapit wystepujacy w regulaminie
    2026 i 2027 to dwa rozne rekordy, a powtorzony ingest tego samego pliku
    nie tworzy duplikatow.
    """
    payload = "\x1f".join([regulation_type, str(year), article or "", content])
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def load_chunks(
    *,
    settings: Settings,
    chunks: list[Chunk],
    embeddings: list[list[float]],
    regulation_type: str,
    year: int,
    source_url: str | None,
    replace: bool = False,
) -> IngestStats:
    if len(chunks) != len(embeddings):
        raise ValueError("Liczba chunkow i wektorow musi byc rowna")

    stats = IngestStats(parsed=len(chunks))
    with psycopg.connect(settings.database_url) as conn:
        with conn.cursor() as cur:
            if replace:
                cur.execute(
                    DELETE_SQL,
                    {
                        "regulation_type": regulation_type,
                        "year": year,
                        "source_url": source_url,
                    },
                )
                stats.deleted = cur.rowcount or 0
                logger.info("--replace: usunieto %d wczesniejszych chunkow", stats.deleted)

            for chunk, vector in zip(chunks, embeddings, strict=True):
                cur.execute(
                    INSERT_SQL,
                    {
                        "content": chunk.content,
                        "embedding": vector_literal(vector),
                        "regulation_type": regulation_type,
                        "year": year,
                        "article": chunk.article,
                        "source_url": source_url,
                        "page": chunk.page,
                        "content_hash": content_hash(
                            content=chunk.content,
                            regulation_type=regulation_type,
                            year=year,
                            article=chunk.article,
                        ),
                    },
                )
                # rowcount == 0 oznacza ON CONFLICT DO NOTHING, czyli duplikat.
                if cur.rowcount:
                    stats.inserted += 1
                else:
                    stats.skipped += 1
        conn.commit()
    return stats
