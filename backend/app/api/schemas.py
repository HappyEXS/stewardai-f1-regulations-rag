"""Kontrakt HTTP - to, co widzi frontend."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from app.config import REGULATION_TYPES


class AskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=2000)
    # Filtry sa listami od poczatku - dzis frontend wysyla ["sporting"] albo nic,
    # ale API nie wymaga zmiany, gdy dojda regulacje techniczne i finansowe.
    regulation_types: list[str] | None = Field(default=None)
    years: list[int] | None = Field(default=None)
    top_k: int | None = Field(default=None, ge=1, le=20)
    # Jezyk odpowiedzi wymuszany przez interfejs. Bez tego model dopasowuje sie
    # do jezyka pytania i przy angielskim korpusie potrafi zwrocic zdanie mieszane.
    language: Literal["pl", "en"] | None = None

    def validated_types(self) -> list[str] | None:
        if not self.regulation_types:
            return None
        unknown = set(self.regulation_types) - set(REGULATION_TYPES)
        if unknown:
            raise ValueError(f"Nieznany regulation_type: {', '.join(sorted(unknown))}")
        return self.regulation_types


class Source(BaseModel):
    id: int
    regulation_type: str
    year: int
    article: str | None = None
    page: int | None = None
    source_url: str | None = None
    citation: str
    snippet: str
    score: float
    vector_rank: int | None = None
    fts_rank: int | None = None


class AskResponse(BaseModel):
    answer: str
    sources: list[Source]
    no_answer: bool
    model: str
    latency_ms: int


class HealthResponse(BaseModel):
    status: str
    service: str = "stewardai"


class ReadyResponse(BaseModel):
    status: str
    database: str
    embedding_model: str
    embedding_dim: int
    llm_model: str
    chunks: int
