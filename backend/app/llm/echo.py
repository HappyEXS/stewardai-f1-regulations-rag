"""Zastepczy 'LLM' do smoke-testu calego przeplywu bez zadnego klucza API.

Nie generuje tekstu - skleja odpowiedz z fragmentow, ktore zwrocil retrieval,
zachowujac format cytowania. Dzieki temu `docker compose up` + ingest + zapytanie
dzialaja od razu po sklonowaniu repo, a podmiana na prawdziwego dostawce to
zmiana LLM_PROVIDER w .env.
"""

from __future__ import annotations

import re


class EchoLLMClient:
    model = "echo (bez LLM - deterministyczny podglad kontekstu)"

    async def complete(self, *, system: str, user: str) -> str:
        blocks = re.findall(r"^\[(\d+)\]\s*\(([^)]*)\)\s*(.+)$", user, flags=re.MULTILINE)
        if not blocks:
            return (
                "Nie znajduje tego w regulacjach.\n\n"
                "(Tryb echo: retrieval nie zwrocil zadnego fragmentu.)"
            )
        lines = [
            "Tryb echo - ponizej fragmenty regulacji dopasowane do pytania. "
            "Ustaw LLM_PROVIDER=openai_compatible i LLM_API_KEY, zeby dostac "
            "syntezowana odpowiedz.",
            "",
        ]
        for _, meta, text in blocks:
            snippet = text.strip()
            if len(snippet) > 400:
                snippet = snippet[:400].rstrip() + "..."
            lines.append(f"- {snippet} [{meta}]")
        return "\n".join(lines)

    async def aclose(self) -> None:
        return None
