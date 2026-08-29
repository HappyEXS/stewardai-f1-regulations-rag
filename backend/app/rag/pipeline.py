"""Sklejenie przeplywu: pytanie -> retrieval -> prompt -> LLM -> odpowiedz + zrodla."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass

from psycopg_pool import AsyncConnectionPool

from app.config import Settings
from app.embeddings.encoder import Encoder
from app.llm.base import LLMClient
from app.rag.prompt import NO_ANSWER_PHRASE, SYSTEM_PROMPT, build_user_prompt
from app.rag.retrieval import RetrievalFilters, RetrievedChunk, search

logger = logging.getLogger(__name__)


@dataclass
class AskResult:
    answer: str
    sources: list[RetrievedChunk]
    no_answer: bool
    model: str
    latency_ms: int


async def ask(
    *,
    pool: AsyncConnectionPool,
    encoder: Encoder,
    llm: LLMClient,
    settings: Settings,
    question: str,
    filters: RetrievalFilters | None = None,
    top_k: int | None = None,
) -> AskResult:
    started = time.perf_counter()

    chunks: list[RetrievedChunk] = await search(
        pool=pool,
        encoder=encoder,
        settings=settings,
        query=question,
        filters=filters,
        top_k=top_k,
    )

    # Pusty retrieval: nie ma czego cytowac, wiec nie wolamy LLM-a.
    # Oszczedza to token i eliminuje najczestsza okazje do halucynacji.
    if not chunks:
        return AskResult(
            answer=NO_ANSWER_PHRASE,
            sources=[],
            no_answer=True,
            model=llm.model,
            latency_ms=int((time.perf_counter() - started) * 1000),
        )

    answer = await llm.complete(
        system=SYSTEM_PROMPT,
        user=build_user_prompt(question, chunks),
    )
    answer = answer.strip()

    no_answer = answer.rstrip(".").strip().lower() == NO_ANSWER_PHRASE.rstrip(".").lower()
    return AskResult(
        answer=answer,
        # Przy odmowie nie pokazujemy zrodel - nic z nich nie zostalo uzyte.
        sources=[] if no_answer else chunks,
        no_answer=no_answer,
        model=llm.model,
        latency_ms=int((time.perf_counter() - started) * 1000),
    )
