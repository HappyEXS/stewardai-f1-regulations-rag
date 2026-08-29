"""Scalanie rankingow - czysta funkcja, celowo bez zadnych zaleznosci.

Wydzielone z `retrieval.py`, zeby dalo sie testowac bez importowania psycopg,
torcha i reszty stosu.
"""

from __future__ import annotations

from collections.abc import Sequence


def rrf_fuse(ranked_lists: Sequence[Sequence[int]], k: int = 60) -> dict[int, float]:
    """Reciprocal Rank Fusion: score(d) = suma 1 / (k + rank(d)) po listach.

    Nie wymaga porownywalnosci wynikow miedzy sciezkami - laczy same pozycje
    w rankingu, wiec odleglosc kosinusowa i ts_rank_cd nie musza byc w jednej
    skali. Parametr k tlumi przewage czolowych pozycji: im wiekszy, tym plaszczy
    sie roznica miedzy 1. a 2. miejscem.
    """
    scores: dict[int, float] = {}
    for ranking in ranked_lists:
        for position, doc_id in enumerate(ranking, start=1):
            scores[doc_id] = scores.get(doc_id, 0.0) + 1.0 / (k + position)
    return scores
