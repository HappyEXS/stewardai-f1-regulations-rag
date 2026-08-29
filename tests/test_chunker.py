"""Testy chunkera - najbardziej ryzykownej czesci ingestu.

Numer artykulu jest metadana, ktora trafia wprost do cytatu w odpowiedzi.
Zgubiony numer = odpowiedz bez weryfikowalnego zrodla, wiec te przypadki
pilnujemy testem, a nie ogledzinami.
"""

from __future__ import annotations

import pytest

from ingest.chunker import chunk_pages, chunk_text, find_article_marker, split_into_sections


class TestFindArticleMarker:
    @pytest.mark.parametrize(
        "line,expected",
        [
            ("54.1 A drive-through penalty requires the driver", "54.1"),
            ("  26.9 The use of the driver adjustable bodywork", "26.9"),
            ("6 GENERAL CONDITIONS", "6"),
            ("39.4.2 Overtaking is forbidden", "39.4.2"),
            ('22.1 "Parc ferme" conditions apply', "22.1"),
            ("APPENDIX 4 SAFETY CAR PROCEDURE", "APPENDIX 4"),
        ],
    )
    def test_recognises_headings(self, line: str, expected: str) -> None:
        assert find_article_marker(line) == expected

    @pytest.mark.parametrize(
        "line",
        [
            "the car must remain stationary for 5 seconds",
            "2.4 s pit stop was recorded",  # tabelka, nie naglowek
            "",
            "112",  # numer strony
        ],
    )
    def test_ignores_non_headings(self, line: str) -> None:
        assert find_article_marker(line) is None


class TestSplitIntoSections:
    def test_assigns_article_to_each_section(self) -> None:
        text = "54.1 First rule text.\nmore of it\n54.3 Second rule text."
        sections = split_into_sections(text)
        assert [s.article for s in sections] == ["54.1", "54.3"]
        assert "more of it" in sections[0].text

    def test_carries_article_across_page_break(self) -> None:
        # Tekst bez wlasnego naglowka dziedziczy artykul z poprzedniej strony.
        sections = split_into_sections("continued sentence here.", initial_article="39.4")
        assert [s.article for s in sections] == ["39.4"]


class TestChunkText:
    def test_short_text_stays_one_chunk(self) -> None:
        assert chunk_text("Short rule.", size=100, overlap=10) == ["Short rule."]

    def test_respects_size_limit(self) -> None:
        text = ("Sentence number one. " * 200).strip()
        chunks = chunk_text(text, size=200, overlap=40)
        assert len(chunks) > 1
        assert all(len(c) <= 200 for c in chunks)

    def test_overlap_repeats_boundary_text(self) -> None:
        text = ". ".join(f"Fact {i} about the regulation" for i in range(60)) + "."
        chunks = chunk_text(text, size=300, overlap=80)
        assert len(chunks) > 1
        # Ogon pierwszego chunku musi pojawic sie w drugim.
        assert any(word in chunks[1] for word in chunks[0].split()[-4:])

    @pytest.mark.parametrize("size,overlap", [(0, 0), (100, 100), (100, -1)])
    def test_rejects_invalid_parameters(self, size: int, overlap: int) -> None:
        with pytest.raises(ValueError):
            chunk_text("text", size=size, overlap=overlap)


class TestChunkPages:
    def test_keeps_article_and_page_metadata(self) -> None:
        pages = [
            (1, "54.1 A drive-through penalty requires the driver to enter the pit lane."),
            (2, "and rejoin the track without stopping.\n54.3 A time penalty of five seconds."),
        ]
        chunks = chunk_pages(pages, size=500, overlap=50)
        assert {c.page for c in chunks} == {1, 2}
        assert chunks[0].article == "54.1"
        # Kontynuacja na stronie 2 wciaz nalezy do 54.1, nie do 54.3.
        assert chunks[1].article == "54.1"
        assert chunks[-1].article == "54.3"

    def test_skips_blank_pages(self) -> None:
        chunks = chunk_pages([(1, "   "), (2, "")], size=100, overlap=10)
        assert chunks == []
