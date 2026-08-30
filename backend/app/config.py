"""Jedyne miejsce w aplikacji, ktore czyta zmienne srodowiskowe.

Nic ponizej nie zawiera zahardkodowanego hosta, portu ani klucza - kazda
wartosc pochodzi z env, a domyslne wartosci sa dobrane pod lokalny dev
(docker-compose). Przeniesienie na produkcje = podmiana wartosci w env.
"""

from __future__ import annotations

from functools import lru_cache

from typing import Any

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Typy regulacji odwzorowuja realny podzial regulaminu F1 publikowanego przez FIA:
#   Section A -> general      (General Provisions / General Regulatory Provisions)
#   Section B -> sporting     (Sporting Regulations)          <- modul pierwszy
#   Section C -> technical    (Technical Regulations)
#   Section D -> financial    (Financial Regulations - Teams)
#   Section E -> financial    (Financial Regulations - PU Manufacturers)
#   Section F -> operational  (Operational Regulations)
# Migracja uzgadnia CHECK z ta lista przy kazdym starcie, wiec dopisanie
# kolejnego typu nie wymaga recznego ALTER TABLE.
REGULATION_TYPES: tuple[str, ...] = (
    "sporting",
    "technical",
    "financial",
    "general",
    "operational",
)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # --- serwer ---
    port: int = 8000
    log_level: str = "INFO"

    # --- baza ---
    database_url: str = "postgresql://stewardai:stewardai@db:5432/stewardai"
    db_pool_min: int = 1
    db_pool_max: int = 5

    # --- embeddingi ---
    embedding_model: str = "intfloat/multilingual-e5-base"
    embedding_dim: int = 768
    embedding_query_prefix: str = "query:"
    embedding_passage_prefix: str = "passage:"
    embedding_batch_size: int = 16

    # --- LLM ---
    llm_provider: str = "echo"
    llm_api_base: str = "https://api.openai.com/v1"
    llm_api_key: str = ""
    llm_model: str = "gpt-4o-mini"
    # None = nie wysylaj parametru wcale. Modele rozumujace (rodzina GPT-5,
    # o-series) odrzucaja temperature; klasyczne (gpt-4o-mini) jej oczekuja.
    llm_temperature: float | None = None
    llm_max_tokens: int = 1200
    # Nazwa parametru limitu tokenow. OpenAI zdeprecjonowalo `max_tokens`
    # i modele rozumujace go NIE przyjmuja; lokalne serwery (Ollama, vLLM,
    # starsze bramki) rozumieja tylko stara nazwe. Stad wybor w env.
    llm_token_param: str = "max_completion_tokens"
    # Dowolne dodatkowe pola payloadu, jako JSON. Pozwala sterowac kosztem
    # bez dotykania kodu, np. {"reasoning_effort":"minimal","verbosity":"low"}.
    llm_extra_params: dict[str, Any] = {}
    llm_timeout_s: float = 60.0

    # --- retrieval ---
    retrieval_top_k: int = 6
    retrieval_candidates: int = 60
    rrf_k: int = 60
    fts_language: str = "english"

    # --- zrodlo dokumentow FIA ---
    # Strona z lista regulaminow F1. Zadnego hosta w kodzie - gdyby FIA
    # przeniosla liste, zmieniasz wartosc w .env.
    fia_listing_url: str = "https://www.fia.com/regulation/category/110"
    fia_http_timeout_s: float = 60.0
    # robots.txt fia.com deklaruje Crawl-delay: 10 - respektujemy go.
    fia_crawl_delay_s: float = 10.0
    fia_user_agent: str = "StewardAI/0.1 (RAG nad regulacjami FIA; kontakt: ustaw w .env)"

    # --- ingest ---
    chunk_size: int = 1200
    chunk_overlap: int = 150
    default_regulation_type: str = "sporting"
    default_year: int = 2026

    @field_validator("llm_temperature", mode="before")
    @classmethod
    def _empty_temperature_means_unset(cls, v: object) -> object:
        # Pusta wartosc w .env ma znaczyc "nie wysylaj", a nie blad parsowania.
        if isinstance(v, str) and not v.strip():
            return None
        return v

    @field_validator("llm_token_param")
    @classmethod
    def _check_token_param(cls, v: str) -> str:
        allowed = {"max_completion_tokens", "max_tokens"}
        if v not in allowed:
            raise ValueError(f"LLM_TOKEN_PARAM={v!r} - dozwolone: {', '.join(sorted(allowed))}")
        return v

    @field_validator("database_url")
    @classmethod
    def _normalize_database_url(cls, v: str) -> str:
        # Render/Heroku podaja "postgres://", psycopg oczekuje "postgresql://".
        if v.startswith("postgres://"):
            return "postgresql://" + v[len("postgres://") :]
        return v

    @field_validator("fts_language")
    @classmethod
    def _sanitize_fts_language(cls, v: str) -> str:
        # Trafia do DDL jako literal - dopuszczamy wylacznie nazwy slownikow.
        cleaned = v.strip().lower()
        if not cleaned.replace("_", "").isalnum():
            raise ValueError(f"FTS_LANGUAGE ma nieprawidlowa wartosc: {v!r}")
        return cleaned

    @field_validator("default_regulation_type")
    @classmethod
    def _check_regulation_type(cls, v: str) -> str:
        if v not in REGULATION_TYPES:
            raise ValueError(
                f"DEFAULT_REGULATION_TYPE={v!r} - dozwolone: {', '.join(REGULATION_TYPES)}"
            )
        return v

    @property
    def embedding_prefixes(self) -> tuple[str, str]:
        """(query_prefix, passage_prefix) z pojedyncza spacja separujaca, jesli niepuste."""

        def norm(p: str) -> str:
            p = p.strip()
            return f"{p} " if p else ""

        return norm(self.embedding_query_prefix), norm(self.embedding_passage_prefix)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
