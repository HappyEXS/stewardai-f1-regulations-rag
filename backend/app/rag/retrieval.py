"""Retrieval hybrydowy: pgvector + full-text search Postgresa, scalane RRF.

Obie sciezki pobieraja niezaleznie po RETRIEVAL_CANDIDATES kandydatow, a scalanie
odbywa sie w Pythonie (Reciprocal Rank Fusion). Fuzja po stronie aplikacji jest
tu swiadoma: jest testowalna bez bazy i zostawia naturalne miejsce na reranker
miedzy scaleniem a obcieciem do top_k.

Filtry metadanych przyjmuja LISTY od poczatku - dzis wolane z jedna wartoscia
('sporting'), ale dodanie regulacji technicznych i finansowych nie wymaga
zmiany sygnatury ani SQL-a.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from psycopg_pool import AsyncConnectionPool

from app.config import Settings
from app.db.pool import vector_literal
from app.embeddings.encoder import Encoder
from app.rag.fusion import rrf_fuse

logger = logging.getLogger(__name__)

_COLUMNS = "id, content, regulation_type, year, article, source_url, page"

_VECTOR_SQL = f"""
    SELECT {_COLUMNS}, (embedding <=> %(qvec)s::vector) AS distance
    FROM chunks
    WHERE (%(types)s::text[] IS NULL OR regulation_type = ANY(%(types)s::text[]))
      AND (%(years)s::int[]  IS NULL OR year            = ANY(%(years)s::int[]))
    ORDER BY embedding <=> %(qvec)s::vector
    LIMIT %(limit)s
"""

_FTS_SQL = f"""
    SELECT {", ".join("c." + c for c in _COLUMNS.split(", "))},
           ts_rank_cd(c.content_tsv, q.query) AS rank_score
    FROM chunks c, websearch_to_tsquery(%(lang)s::regconfig, %(query)s) AS q(query)
    WHERE c.content_tsv @@ q.query
      AND (%(types)s::text[] IS NULL OR c.regulation_type = ANY(%(types)s::text[]))
      AND (%(years)s::int[]  IS NULL OR c.year            = ANY(%(years)s::int[]))
    ORDER BY rank_score DESC
    LIMIT %(limit)s
"""

@dataclass
class RetrievedChunk:
    id: int
    content: str
    regulation_type: str
    year: int
    article: str | None
    source_url: str | None
    page: int | None
    score: float = 0.0
    vector_rank: int | None = None
    fts_rank: int | None = None

    @property
    def citation(self) -> str:
        """Etykieta cytatu wstrzykiwana do promptu i zwracana w zrodlach."""
        label = f"{self.regulation_type.capitalize()} Regulations {self.year}"
        if self.article:
            label += f", Art. {self.article}"
        if self.page is not None:
            label += f", s. {self.page}"
        return label

@dataclass
class RetrievalFilters:
    """Filtry metadanych. None = brak ograniczenia."""

    regulation_types: list[str] | None = None
    years: list[int] | None = None

async def _fetch(pool: AsyncConnectionPool, query: str, params: dict) -> list[dict]:
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(query, params)
        return await cur.fetchall()

async def search(
    *,
    pool: AsyncConnectionPool,
    encoder: Encoder,
    settings: Settings,
    query: str,
    filters: RetrievalFilters | None = None,
    top_k: int | None = None,
) -> list[RetrievedChunk]:
    filters = filters or RetrievalFilters()
    top_k = top_k or settings.retrieval_top_k
    candidates = settings.retrieval_candidates

    common = {
        "types": filters.regulation_types,
        "years": filters.years,
        "limit": candidates,
    }

    query_vector = await encoder.aencode_query(query)
    vector_rows = await _fetch(
        pool, _VECTOR_SQL, {**common, "qvec": vector_literal(query_vector)}
    )
    fts_rows = await _fetch(
        pool, _FTS_SQL, {**common, "lang": settings.fts_language, "query": query}
    )

    by_id: dict[int, RetrievedChunk] = {}
    for position, row in enumerate(vector_rows, start=1):
        chunk = _to_chunk(row)
        chunk.vector_rank = position
        by_id[chunk.id] = chunk
    for position, row in enumerate(fts_rows, start=1):
        chunk = by_id.get(row["id"]) or _to_chunk(row)
        chunk.fts_rank = position
        by_id[chunk.id] = chunk

    scores = rrf_fuse(
        [[r["id"] for r in vector_rows], [r["id"] for r in fts_rows]],
        k=settings.rrf_k,
    )
    for chunk_id, score in scores.items():
        by_id[chunk_id].score = score

    fused = sorted(by_id.values(), key=lambda c: c.score, reverse=True)

    # --- HOOK: reranking ---
    # Tu wchodzi Reranker (cross-encoder / API rerank). Domyslnie NoopReranker
    # tylko przycina liste, wiec zachowanie jest identyczne jak bez niego.
    from app.rag.rerank import get_reranker

    reranked = await get_reranker().rerank(query=query, chunks=fused, top_k=top_k)

    logger.debug(
        "retrieval: query=%r vector=%d fts=%d fused=%d -> %d",
        query,
        len(vector_rows),
        len(fts_rows),
        len(fused),
        len(reranked),
    )
    return reranked

def _to_chunk(row: dict) -> RetrievedChunk:
    return RetrievedChunk(
        id=row["id"],
        content=row["content"],
        regulation_type=row["regulation_type"],
        year=row["year"],
        article=row["article"],
        source_url=row["source_url"],
        page=row["page"],
    )
