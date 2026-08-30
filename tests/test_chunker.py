"""Testy chunkera - najbardziej ryzykownej czesci ingestu.

Numer artykulu jest metadana, ktora trafia wprost do cytatu w odpowiedzi.
Zgubiony numer = odpowiedz bez weryfikowalnego zrodla, wiec te przypadki
pilnujemy testem, a nie ogledzinami.
"""

from __future__ import annotations

import pytest

from ingest.chunker import (
    chunk_pages,
    chunk_text,
    find_article_marker,
    split_into_sections,
    strip_repeated_lines,
)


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


class TestRealDocumentPitfalls:
    """Przypadki wziete z prawdziwego regulaminu FIA 2026 (sekcja B, wyd. 08).

    Kazdy z nich realnie zepsul pierwszy ingest: 364 z 444 chunkow dostalo
    numer artykulu "05" z naglowka strony, a prawdziwa numeracja "B1.2"
    nie byla rozpoznawana w ogole.
    """

    def test_recognises_section_prefixed_numbering(self) -> None:
        # Dokumenty sekcyjne (2026+) numeruja artykuly litera sekcji.
        # Kropka jest wymagana - patrz TestFalseArticleNumbers.
        assert find_article_marker("B1.2 The organisation of a Competition") == "B1.2"
        assert find_article_marker("B26.4 Driver adjustable bodywork") == "B26.4"
        assert find_article_marker("C3.1 Bodywork geometry") == "C3.1"

    def test_still_recognises_plain_numbering(self) -> None:
        # Wydania do 2025 wlacznie nie maja prefiksu - musi dzialac dalej.
        assert find_article_marker("54.1 A drive-through penalty") == "54.1"

    def test_date_in_page_header_is_not_an_article(self) -> None:
        # "05 August 2026" bylo brane za artykul "05" na kazdej stronie.
        assert find_article_marker("05 August 2026") is None
        assert find_article_marker("  12 December 2025") is None

    def test_strips_headers_repeated_across_pages(self) -> None:
        pages = [
            (
                n,
                f"05 August 2026\nIssue 08\nSECTION B: SPORTING REGULATIONS\n"
                f"B{n}.1 Real regulation text on page {n}.\nPage {n} of 6",
            )
            for n in range(1, 7)
        ]
        cleaned = strip_repeated_lines(pages)
        joined = "\n".join(text for _, text in cleaned)
        assert "05 August 2026" not in joined
        assert "Issue 08" not in joined
        assert "SECTION B: SPORTING REGULATIONS" not in joined
        # Numeracja stron rozni sie cyframi, ale to wciaz ta sama stopka.
        assert "Page 1 of 6" not in joined
        # Tresc regulaminu zostaje nietknieta.
        assert "Real regulation text on page 3." in joined

    def test_header_stripping_fixes_article_attribution(self) -> None:
        pages = [
            (n, f"05 August 2026\nB{n}.1 ARTICLE HEADING\nTresc artykulu numer {n}.")
            for n in range(1, 7)
        ]
        articles = [c.article for c in chunk_pages(pages, size=500, overlap=50)]
        assert articles == ["B1.1", "B2.1", "B3.1", "B4.1", "B5.1", "B6.1"]

    def test_article_heading_is_never_stripped_as_boilerplate(self) -> None:
        # Naglowki roznia sie tylko numerem, wiec statystycznie wygladaja jak
        # boilerplate. Sa jednak metadana trafiajaca do cytatu - musza przetrwac.
        pages = [(n, f"05 August 2026\nB{n}.1 ARTICLE HEADING") for n in range(1, 9)]
        joined = "\n".join(t for _, t in strip_repeated_lines(pages))
        assert "05 August 2026" not in joined
        assert "B4.1 ARTICLE HEADING" in joined

    def test_long_lines_keep_their_digits(self) -> None:
        # Dluga linia rozniaca sie tylko liczba to tresc (wiersz tabeli, limit,
        # kwota), a nie stopka - normalizacja cyfr jej nie dotyczy.
        long_a = (
            "Kazdy kierowca musi zjechac do alei serwisowej w ciagu 3 okrazen "
            "od momentu powiadomienia zespolu przez dyrektora wyscigu."
        )
        long_b = long_a.replace("3 okrazen", "5 okrazen")
        pages = [(n, long_a if n % 2 else long_b) for n in range(1, 11)]
        joined = "\n".join(t for _, t in strip_repeated_lines(pages))
        assert "3 okrazen" in joined and "5 okrazen" in joined

    def test_short_documents_are_left_alone(self) -> None:
        # Przy 2 stronach kazda linia "powtarza sie na >50% stron" - to by
        # wycielo tresc. Ponizej min_pages nie ruszamy niczego.
        pages = [(1, "Wspolna linia\nTresc A"), (2, "Wspolna linia\nTresc B")]
        assert strip_repeated_lines(pages) == pages

    def test_content_repeated_on_few_pages_survives(self) -> None:
        pages = [(n, "Unikalna tresc %d" % n) for n in range(1, 11)]
        pages[0] = (1, "Powtorka\nUnikalna tresc 1")
        pages[1] = (2, "Powtorka\nUnikalna tresc 2")
        cleaned = strip_repeated_lines(pages)
        # 2 z 10 stron to 20% - ponizej progu, wiec zostaje.
        assert "Powtorka" in "\n".join(t for _, t in cleaned)


class TestFalseArticleNumbers:
    """Zly numer w cytacie to najgorsza mozliwa awaria tego produktu.

    "F1" jest w regulaminie terminem, nie numerem artykulu - a wygladalo
    dokladnie jak numer i trafialo do zrodel jako "Art. F1".
    """

    @pytest.mark.parametrize(
        "line",
        [
            "F1 Cars must be presented in the Pit Lane",
            "B1 Car or driver by hand or tools",
            "A2 Competitors shall provide",
        ],
    )
    def test_letter_prefix_without_dot_is_not_an_article(self, line: str) -> None:
        assert find_article_marker(line) is None

    @pytest.mark.parametrize(
        "line,expected",
        [
            ("B5.10.6 Overtaking behind the Safety Car", "B5.10.6"),
            ("B1.9 Penalties", "B1.9"),
            ("F1.2 Operational requirements", "F1.2"),
        ],
    )
    def test_letter_prefix_with_dot_is_an_article(self, line: str, expected: str) -> None:
        assert find_article_marker(line) == expected

    def test_plain_numbering_still_allows_top_level(self) -> None:
        # Wydania do 2025 maja naglowki bez prefiksu, takze jednoczlonowe.
        assert find_article_marker("26 DRIVER ADJUSTABLE BODYWORK") == "26"
        assert find_article_marker("54.1 A drive-through penalty") == "54.1"
