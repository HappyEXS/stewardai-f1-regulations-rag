"""Kontrakt dostawcy LLM.

Cala logika RAG rozmawia wylacznie z tym interfejsem. Podmiana dostawcy to
nowa klasa implementujaca `LLMClient` + wpis w `factory.py` - zero zmian
w retrievalu, promptach czy endpointach.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable


class LLMError(RuntimeError):
    """Blad po stronie dostawcy LLM (siec, autoryzacja, limit, zly format)."""


@runtime_checkable
class LLMClient(Protocol):
    #: Nazwa modelu raportowana w odpowiedzi API - do debugowania.
    model: str

    async def complete(self, *, system: str, user: str) -> str:
        """Zwraca tekst odpowiedzi. Rzuca LLMError przy kazdym niepowodzeniu."""
        ...

    async def aclose(self) -> None:
        """Zwalnia zasoby (np. pule polaczen HTTP) przy zamykaniu aplikacji."""
        ...
