"""Endpointy HTTP. Wszystko pod /api - reszta sciezek to frontend (pliki statyczne)."""

from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException, Request

from app.api.schemas import (
    AskRequest,
    AskResponse,
    HealthResponse,
    ReadyResponse,
    Source,
)
from app.llm.base import LLMError
from app.rag.pipeline import ask as run_ask
from app.rag.retrieval import RetrievalFilters, RetrievedChunk

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api")

SNIPPET_CHARS = 320


def _to_source(chunk: RetrievedChunk) -> Source:
    text = " ".join(chunk.content.split())
    snippet = text if len(text) <= SNIPPET_CHARS else text[:SNIPPET_CHARS].rstrip() + "..."
    return Source(
        id=chunk.id,
        regulation_type=chunk.regulation_type,
        year=chunk.year,
        article=chunk.article,
        page=chunk.page,
        source_url=chunk.source_url,
        citation=chunk.citation,
        snippet=snippet,
        score=round(chunk.score, 6),
        vector_rank=chunk.vector_rank,
        fts_rank=chunk.fts_rank,
    )


@router.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    """Lekki healthcheck dla platformy wdrozeniowej - bez dotykania bazy,
    zeby chwilowy problem z Postgresem nie ubijal instancji."""
    return HealthResponse(status="ok")


@router.get("/ready", response_model=ReadyResponse)
async def ready(request: Request) -> ReadyResponse:
    """Glebszy check: baza odpowiada, model zaladowany, ile mamy chunkow."""
    state = request.app.state
    try:
        async with state.pool.connection() as conn, conn.cursor() as cur:
            await cur.execute("SELECT count(*) AS n FROM chunks")
            row = await cur.fetchone()
            count = int(row["n"])
        database = "ok"
    except Exception as exc:  # noqa: BLE001 - raportujemy, nie ukrywamy
        logger.warning("readiness: baza niedostepna: %s", exc)
        raise HTTPException(status_code=503, detail=f"baza niedostepna: {exc}") from exc

    return ReadyResponse(
        status="ok",
        database=database,
        embedding_model=state.settings.embedding_model,
        embedding_dim=state.encoder.dim,
        llm_model=state.llm.model,
        chunks=count,
    )


@router.post("/ask", response_model=AskResponse)
async def ask_endpoint(payload: AskRequest, request: Request) -> AskResponse:
    state = request.app.state
    try:
        regulation_types = payload.validated_types()
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    try:
        result = await run_ask(
            pool=state.pool,
            encoder=state.encoder,
            llm=state.llm,
            settings=state.settings,
            question=payload.question,
            filters=RetrievalFilters(regulation_types=regulation_types, years=payload.years),
            top_k=payload.top_k,
            language=payload.language,
        )
    except LLMError as exc:
        logger.error("blad LLM: %s", exc)
        raise HTTPException(status_code=502, detail=f"Blad dostawcy LLM: {exc}") from exc

    return AskResponse(
        answer=result.answer,
        sources=[_to_source(c) for c in result.sources],
        no_answer=result.no_answer,
        model=result.model,
        latency_ms=result.latency_ms,
    )


@router.post("/search", response_model=list[Source])
async def search_endpoint(payload: AskRequest, request: Request) -> list[Source]:
    """Podglad samego retrievalu, bez LLM - do debugowania jakosci wyszukiwania."""
    from app.rag.retrieval import search

    state = request.app.state
    try:
        regulation_types = payload.validated_types()
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    chunks = await search(
        pool=state.pool,
        encoder=state.encoder,
        settings=state.settings,
        query=payload.question,
        filters=RetrievalFilters(regulation_types=regulation_types, years=payload.years),
        top_k=payload.top_k,
    )
    return [_to_source(c) for c in chunks]
