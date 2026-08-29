"""Klient dowolnego API zgodnego z OpenAI /chat/completions.

Pokrywa OpenAI, OpenRouter, Groq, Together, DeepSeek, vLLM i Ollama - roznica
sprowadza sie do LLM_API_BASE / LLM_API_KEY / LLM_MODEL w .env.
"""

from __future__ import annotations

import logging

import httpx

from app.config import Settings
from app.llm.base import LLMError

logger = logging.getLogger(__name__)


class OpenAICompatibleClient:
    def __init__(self, settings: Settings) -> None:
        if not settings.llm_api_key:
            raise LLMError(
                "LLM_PROVIDER=openai_compatible wymaga ustawionego LLM_API_KEY. "
                "Do smoke-testu bez klucza uzyj LLM_PROVIDER=echo."
            )
        self.model = settings.llm_model
        self._temperature = settings.llm_temperature
        self._max_tokens = settings.llm_max_tokens
        self._client = httpx.AsyncClient(
            base_url=settings.llm_api_base.rstrip("/"),
            headers={
                "Authorization": f"Bearer {settings.llm_api_key}",
                "Content-Type": "application/json",
            },
            timeout=settings.llm_timeout_s,
        )

    async def complete(self, *, system: str, user: str) -> str:
        payload = {
            "model": self.model,
            "temperature": self._temperature,
            "max_tokens": self._max_tokens,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
        try:
            response = await self._client.post("/chat/completions", json=payload)
        except httpx.HTTPError as exc:
            raise LLMError(f"Nie udalo sie polaczyc z LLM: {exc}") from exc

        if response.status_code >= 400:
            # Nie logujemy naglowkow - moglyby zawierac klucz.
            raise LLMError(
                f"LLM zwrocil {response.status_code}: {response.text[:500]}"
            )

        try:
            data = response.json()
            return data["choices"][0]["message"]["content"] or ""
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise LLMError(f"Nieoczekiwany ksztalt odpowiedzi LLM: {exc}") from exc

    async def aclose(self) -> None:
        await self._client.aclose()
