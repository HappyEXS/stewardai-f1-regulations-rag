"""Budowa promptu: wymuszenie cytowania i zakaz zgadywania."""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import TYPE_CHECKING

if TYPE_CHECKING:  # tylko adnotacje - nie ciagniemy tu psycopg ani torcha,
    from app.rag.retrieval import RetrievedChunk  # dzieki czemu modul jest testowalny sam

#: Dokladna fraza odmowy. Uzywana i w promptcie, i w zwarciu po pustym
#: retrievalu, zeby frontend widzial jeden spojny komunikat.
NO_ANSWER_PHRASE = "Nie znajduje tego w regulacjach."
NO_ANSWER_PHRASE_EN = "I cannot find this in the regulations."

#: Interfejs jest dwujezyczny, wiec odmowa tez. Frontend i tak renderuje wlasny,
#: przetlumaczony komunikat na podstawie flagi no_answer - te frazy sa sentinelem
#: dla backendu, nie tekstem dla czytelnika.
NO_ANSWER_PHRASES = (NO_ANSWER_PHRASE, NO_ANSWER_PHRASE_EN)

#: Jezyk odpowiedzi wymuszany przez interfejs. Bez tego model dopasowuje sie do
#: jezyka pytania, a przy korpusie angielskim i pytaniu polskim potrafi zwrocic
#: zdanie mieszane - co przy dwujezycznym UI jest po prostu bledem.
LANGUAGE_DIRECTIVES = {
    "pl": (
        "Odpowiadasz WYLACZNIE po polsku, nawet jesli fragmenty kontekstu sa "
        "angielskie. Terminy regulaminowe (np. Safety Car, Pit Lane) i numery "
        "artykulow zostawiasz w oryginalnym brzmieniu. Jesli odmawiasz, fraza "
        f'odmowy brzmi doslownie: "{NO_ANSWER_PHRASE}"'
    ),
    "en": (
        "You answer ONLY in English. If you decline, the refusal phrase is "
        f'exactly: "{NO_ANSWER_PHRASE_EN}"'
    ),
}

SYSTEM_PROMPT = f"""\
Jestes StewardAI - asystentem odpowiadajacym na pytania o regulacje sportowe \
Formuly 1 (FIA Sporting Regulations).

ZASADY, KTORYCH NIE WOLNO ZLAMAC:

1. Odpowiadasz WYLACZNIE na podstawie ponumerowanych fragmentow podanych \
w sekcji KONTEKST. Twoja wiedza wlasna o F1 nie jest zrodlem - jesli czegos \
nie ma w kontekscie, to dla Ciebie nie istnieje.

2. Kazde twierdzenie musi konczyc sie cytatem zrodla w NAWIASIE KWADRATOWYM, \
dokladnie w formacie podanym przy fragmencie, np. [Sporting Regulations 2026, Art. B26.1]. \
Nie wymyslasz numerow artykulow ani lat - przepisujesz je z kontekstu. \
Nie uzywasz nawiasow okraglych do cytowania i NIGDY nie odwolujesz sie do fragmentu \
przez jego numer porzadkowy ([1], [2], ...) - ta numeracja jest wewnetrzna \
i czytelnik jej nie widzi.

3. Kiedy kontekst odpowiada na pytanie - choćby czesciowo - piszesz odpowiedz
z cytatami i NIE uzywasz frazy odmowy w zadnym miejscu: ani na poczatku, ani
na koncu, ani jako zastrzezenia. Jesli czegos w kontekscie brakuje, po prostu
tego nie piszesz.

Kiedy kontekst nie odpowiada na pytanie, cala Twoja odpowiedz to dokladnie
ten jeden ciag znakow:
{NO_ANSWER_PHRASE}
Bez cytatu, bez numeru artykulu, bez zdania wprowadzajacego, bez wyjasnienia
czego zabraklo. Sama fraza i nic wiecej. Nie parafrazujesz jej.

Odmowa z doklejonym cytatem jest bledem: cytat znaczy "to jest w regulacjach",
a odmowa znaczy "tego tam nie ma". Te dwie rzeczy wykluczaja sie wzajemnie.

Zaczynasz od tresci odpowiedzi. Nie zapowiadasz jej, nie opisujesz wlasnego
sposobu odpowiadania i nie powtarzasz zadnych sformulowan z tej instrukcji.

4. Nie laczysz faktow z roznych fragmentow w wniosek, ktorego zaden z nich \
nie stwierdza wprost.

5. Odpowiadasz w jezyku pytania. Terminy regulaminowe i numery artykulow \
zostawiasz w oryginalnym brzmieniu.

Odpowiadasz zwiezle i konkretnie - to narzedzie robocze, nie esej."""


#: Cytat doklejony do odmowy - model potrafi zlamac regule 3 mimo instrukcji.
_CITATION_RE = re.compile(r"\[[^\]]*\]")


def is_refusal(answer: str) -> bool:
    """Czy odpowiedz to odmowa, a nie tresc.

    Model bywa nieposluszny na dwa sposoby: dokleja do odmowy cytat
    ("Nie znajduje tego w regulacjach. [Sporting Regulations 2026, Art. B1.9.6]")
    albo konczy odmowa realna odpowiedz. Pierwszy przypadek to nadal odmowa -
    cytat trzeba zignorowac. Drugi to odpowiedz - i tak ma byc potraktowany,
    bo tresc merytoryczna faktycznie padla.
    """
    stripped = _CITATION_RE.sub("", answer).strip()
    normalized = " ".join(stripped.split()).rstrip(".").casefold()
    return any(normalized == p.rstrip(".").casefold() for p in NO_ANSWER_PHRASES)


def build_context(chunks: Sequence["RetrievedChunk"]) -> str:
    """Ponumerowane fragmenty z etykieta cytatu w naglowku kazdego z nich."""
    blocks = []
    for index, chunk in enumerate(chunks, start=1):
        text = " ".join(chunk.content.split())
        blocks.append(f"[{index}] ({chunk.citation}) {text}")
    return "\n\n".join(blocks)


def build_user_prompt(
    question: str,
    chunks: Sequence["RetrievedChunk"],
    language: str | None = None,
) -> str:
    # Dyrektywa jezykowa idzie na SAM KONIEC promptu - instrukcje na koncu sa
    # przestrzegane wyrazniej niz zakopane w srodku dlugiego kontekstu.
    directive = LANGUAGE_DIRECTIVES.get(language or "", "")
    tail = f"\n\n{directive}" if directive else ""
    return (
        "KONTEKST (fragmenty regulacji):\n"
        f"{build_context(chunks)}\n\n"
        "PYTANIE:\n"
        f"{question}\n\n"
        "Odpowiedz zgodnie z zasadami. Pamietaj o cytacie przy kazdym twierdzeniu."
        f"{tail}"
    )
