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
        self._token_param = settings.llm_token_param
        self._extra_params = settings.llm_extra_params
        self._client = httpx.AsyncClient(
            base_url=settings.llm_api_base.rstrip("/"),
            headers={
                "Authorization": f"Bearer {settings.llm_api_key}",
                "Content-Type": "application/json",
            },
            timeout=settings.llm_timeout_s,
        )

    def _build_payload(self, *, system: str, user: str) -> dict:
        """Sklada payload pod konkretna rodzine modeli - bez zaszytych zalozen.

        Modele rozumujace (GPT-5, o-series) wymagaja `max_completion_tokens`
        i odrzucaja `temperature`; klasyczne czatowe i lokalne serwery
        (Ollama, vLLM) oczekuja `max_tokens`. Kazda z tych roznic jest
        wartoscia w .env, nie galezia w kodzie.
        """
        payload: dict = {
            "model": self.model,
            self._token_param: self._max_tokens,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
        if self._temperature is not None:
            payload["temperature"] = self._temperature
        # Extra params na koncu - swiadomie moga nadpisac powyzsze.
        payload.update(self._extra_params)
        return payload

    async def complete(self, *, system: str, user: str) -> str:
        payload = self._build_payload(system=system, user=user)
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
            choice = data["choices"][0]
            content = choice["message"]["content"] or ""
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise LLMError(f"Nieoczekiwany ksztalt odpowiedzi LLM: {exc}") from exc

        if not content:
            # Model rozumujacy potrafi wyczerpac caly budzet na rozumowanie
            # i nie zwrocic ani jednego widocznego tokenu. Cicha pusta
            # odpowiedz wygladalaby jak brak trafienia w regulacjach.
            reason = choice.get("finish_reason")
            usage = data.get("usage", {})
            raise LLMError(
                f"LLM zwrocil pusta odpowiedz (finish_reason={reason!r}, usage={usage}). "
                f"Jesli finish_reason='length', podnies LLM_MAX_TOKENS albo obnizy "
                f"reasoning_effort w LLM_EXTRA_PARAMS."
            )

        usage = data.get("usage")
        if usage:
            logger.info(
                "LLM %s: %s tokenow wejscia, %s wyjscia",
                self.model,
                usage.get("prompt_tokens"),
                usage.get("completion_tokens"),
            )
        return content

    async def aclose(self) -> None:
        await self._client.aclose()
