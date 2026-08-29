"""Wybor implementacji LLMClient na podstawie LLM_PROVIDER."""

from __future__ import annotations

from app.config import Settings
from app.llm.base import LLMClient, LLMError
from app.llm.echo import EchoLLMClient
from app.llm.openai_compatible import OpenAICompatibleClient

PROVIDERS = ("echo", "openai_compatible")


def build_llm_client(settings: Settings) -> LLMClient:
    provider = settings.llm_provider.strip().lower()
    if provider == "echo":
        return EchoLLMClient()
    if provider == "openai_compatible":
        return OpenAICompatibleClient(settings)
    raise LLMError(
        f"Nieznany LLM_PROVIDER={settings.llm_provider!r}. Dozwolone: {', '.join(PROVIDERS)}."
    )
