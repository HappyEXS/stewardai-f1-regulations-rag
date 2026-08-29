"""Testy scalania wynikow (RRF) - czysta funkcja, bez bazy."""

from __future__ import annotations

from app.rag.fusion import rrf_fuse


def ranked(scores: dict[int, float]) -> list[int]:
    return sorted(scores, key=lambda k: scores[k], reverse=True)


def test_document_found_by_both_paths_wins() -> None:
    # 7 jest drugie wektorowo i drugie w FTS; 1 jest pierwsze tylko wektorowo.
    scores = rrf_fuse([[1, 7, 3], [9, 7, 5]], k=60)
    assert ranked(scores)[0] == 7


def test_score_is_sum_of_reciprocal_ranks() -> None:
    scores = rrf_fuse([[42], [42]], k=60)
    assert scores[42] == 2 * (1 / 61)


def test_documents_from_single_path_are_kept() -> None:
    scores = rrf_fuse([[1, 2], [3]], k=60)
    assert set(scores) == {1, 2, 3}


def test_higher_position_scores_higher_within_one_list() -> None:
    scores = rrf_fuse([[10, 20, 30]], k=60)
    assert scores[10] > scores[20] > scores[30]


def test_k_dampens_the_gap_between_top_positions() -> None:
    small_k = rrf_fuse([[1, 2]], k=1)
    large_k = rrf_fuse([[1, 2]], k=1000)
    assert small_k[1] - small_k[2] > large_k[1] - large_k[2]


def test_empty_input_yields_no_scores() -> None:
    assert rrf_fuse([[], []], k=60) == {}
