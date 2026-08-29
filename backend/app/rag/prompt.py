"""Budowa promptu: wymuszenie cytowania i zakaz zgadywania."""

from __future__ import annotations

from collections.abc import Sequence

from app.rag.retrieval import RetrievedChunk

#: Dokladna fraza odmowy. Uzywana i w promptcie, i w zwarciu po pustym
#: retrievalu, zeby frontend widzial jeden spojny komunikat.
NO_ANSWER_PHRASE = "Nie znajduje tego w regulacjach."

SYSTEM_PROMPT = f"""\
Jestes StewardAI - asystentem odpowiadajacym na pytania o regulacje sportowe \
Formuly 1 (FIA Sporting Regulations).

ZASADY, KTORYCH NIE WOLNO ZLAMAC:

1. Odpowiadasz WYLACZNIE na podstawie ponumerowanych fragmentow podanych \
w sekcji KONTEKST. Twoja wiedza wlasna o F1 nie jest zrodlem - jesli czegos \
nie ma w kontekscie, to dla Ciebie nie istnieje.

2. Kazde twierdzenie musi konczyc sie cytatem zrodla w nawiasie kwadratowym, \
dokladnie w formacie podanym przy fragmencie, np. [Sporting Regulations 2026, Art. 26.1]. \
Nie wymyslasz numerow artykulow ani lat - przepisujesz je z kontekstu.

3. Jesli kontekst nie zawiera odpowiedzi na pytanie - albo zawiera ja tylko \
czesciowo i reszte musialbys zgadnac - odpowiadasz doslownie:
"{NO_ANSWER_PHRASE}"
i nie dodajesz nic wiecej. Lepiej odmowic niz zgadnac. Nie parafrazujesz tej frazy.

4. Nie laczysz faktow z roznych fragmentow w wniosek, ktorego zaden z nich \
nie stwierdza wprost.

5. Odpowiadasz w jezyku pytania. Terminy regulaminowe i numery artykulow \
zostawiasz w oryginalnym brzmieniu.

Odpowiadasz zwiezle i konkretnie - to narzedzie robocze, nie esej."""


def build_context(chunks: Sequence[RetrievedChunk]) -> str:
    """Ponumerowane fragmenty z etykieta cytatu w naglowku kazdego z nich."""
    blocks = []
    for index, chunk in enumerate(chunks, start=1):
        text = " ".join(chunk.content.split())
        blocks.append(f"[{index}] ({chunk.citation}) {text}")
    return "\n\n".join(blocks)


def build_user_prompt(question: str, chunks: Sequence[RetrievedChunk]) -> str:
    return (
        "KONTEKST (fragmenty regulacji):\n"
        f"{build_context(chunks)}\n\n"
        "PYTANIE:\n"
        f"{question}\n\n"
        "Odpowiedz zgodnie z zasadami. Pamietaj o cytacie przy kazdym twierdzeniu "
        f'oraz o dokladnej frazie "{NO_ANSWER_PHRASE}", jesli kontekst nie wystarcza.'
    )
