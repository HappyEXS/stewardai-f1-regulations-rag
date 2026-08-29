"""Miejsce na reranking - swiadomie NIE zaimplementowane na etapie szkieletu.

Kontrakt jest juz ustalony i wpiety w `retrieval.search()`, wiec dolozenie
prawdziwego rerankera nie zmieni ani sygnatury retrievalu, ani pipeline'u.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol, runtime_checkable

if TYPE_CHECKING:
    from app.rag.retrieval import RetrievedChunk


@runtime_checkable
class Reranker(Protocol):
    async def rerank(
        self, *, query: str, chunks: list["RetrievedChunk"], top_k: int
    ) -> list["RetrievedChunk"]:
        ...


class NoopReranker:
    """Zachowuje kolejnosc z RRF i przycina do top_k."""

    async def rerank(
        self, *, query: str, chunks: list["RetrievedChunk"], top_k: int
    ) -> list["RetrievedChunk"]:
        return chunks[:top_k]


# TODO(reranking): podmienic na cross-encoder (np. BAAI/bge-reranker-v2-m3
# lokalnie na CPU) albo API rerankujace. Wtedy:
#   - retrieval pobiera wiecej kandydatow (RETRIEVAL_CANDIDATES w gore),
#   - reranker skraca do top_k po realnej trafnosci, nie po pozycji w RRF,
#   - wybor implementacji idzie przez env, tak jak przy LLM_PROVIDER.
_RERANKER: Reranker = NoopReranker()


def get_reranker() -> Reranker:
    return _RERANKER
