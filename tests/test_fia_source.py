"""Testy parsowania listy dokumentow FIA.

Metadane (rok, typ regulacji, numer wydania) sa wyciagane z nazwy pliku i trafiaja
wprost do cytatu w odpowiedzi. Blad tutaj = odpowiedz przypisana do zlego sezonu
albo do nieaktualnego wydania regulaminu - dlatego przypadki brzegowe sa testem,
a nie zalozeniem.

Fixture ponizej to prawdziwe URL-e ze strony FIA (stan na sierpien 2026).
"""

from __future__ import annotations

from ingest.fia_source import SECTION_TO_TYPE, parse_listing, select_latest

BASE = "https://www.fia.com/system/files/documents"

REAL_HTML = f"""
<a href="{BASE}/fia_2026_f1_regulations_-_section_a_general_provisions_-_iss_03_-_2026-06-25.pdf">A</a>
<a href="{BASE}/fia_2026_f1_regulations_-_section_b_sporting_-_iss_08_-_2026-08-05_7.pdf">B8</a>
<a href="{BASE}/fia_2026_f1_regulations_-_section_b_sporting_-_iss_04_-_2026-02-26.pdf">B4</a>
<a href="{BASE}/fia_2026_f1_regulations_-_section_c_technical_-_iss_20_-_2026-08-05.pdf">C</a>
<a href="{BASE}/fia_2026_f1_regulations_-_section_d_financial_-_f1_teams_-_iss_07_-_2026-06-25.pdf">D</a>
<a href="{BASE}/fia_2026_f1_regulations_-_section_e_financial_-_pu_manufacturers_-_iss_06_-_2026-06-25.pdf">E</a>
<a href="{BASE}/fia_2026_f1_regulations_-_section_f_operational_-_iss_10_-_2026-08-05.pdf">F</a>
<a href="{BASE}/fia_2027_f1_regulations_-_section_c_technical_-_iss_02_-_2026-08-05_0.pdf">2027 C</a>
<a href="{BASE}/fia_2025_formula_1_sporting_regulations_-_issue_5_-_2025-04-30.pdf">2025 sporting</a>
<a href="{BASE}/fia_2025_formula_1_sporting_regulations_-_issue_4_-_2025-02-26.pdf">2025 sporting older</a>
<a href="{BASE}/2025_fia_formula_1_pu_financial_regulations_-_issue_8_-_2025-07-31.pdf">2025 PU fin</a>
<a href="{BASE}/2025_fia_formula_1_financial_regulations_-_issue_25_-_2025-07-31.pdf">2025 fin</a>
<a href="{BASE}/fia_formula_1_financial_regulations_-_issue_23_-_2025-02-26.pdf">bez roku</a>
<a href="https://www.fia.com/some/other/document.pdf">nie regulamin</a>
"""


class TestParseListing:
    def test_extracts_both_naming_schemes(self) -> None:
        documents = parse_listing(REAL_HTML)
        # 8 w schemacie section_X + 4 starsze z rokiem w nazwie.
        # Pomijane: plik bez roku w nazwie oraz link niebedacy regulaminem.
        assert len(documents) == 12

    def test_maps_sections_to_regulation_types(self) -> None:
        by_section = {d.section: d.regulation_type for d in parse_listing(REAL_HTML)}
        assert by_section["b"] == "sporting"
        assert by_section["c"] == "technical"
        # D i E to obie regulacje finansowe, mimo roznych dokumentow.
        assert by_section["d"] == by_section["e"] == "financial"
        assert by_section["a"] == "general"
        assert by_section["f"] == "operational"

    def test_reads_year_issue_and_date(self) -> None:
        sporting = [d for d in parse_listing(REAL_HTML) if d.section == "b"]
        latest = max(sporting, key=lambda d: d.issue)
        assert latest.year == 2026
        assert latest.issue == 8  # "iss_08" -> 8, nie "08"
        assert latest.published == "2026-08-05"

    def test_tolerates_drupal_suffix_after_date(self) -> None:
        # FIA doklada _7 / _0 na koncu przy ponownym uploadzie tego samego pliku.
        documents = parse_listing(REAL_HTML)
        urls = [d.url for d in documents if d.section == "b" and d.issue == 8]
        assert urls and urls[0].endswith("_7.pdf")

    def test_ignores_non_regulation_pdfs(self) -> None:
        assert parse_listing('<a href="https://www.fia.com/x/inny_dokument.pdf">x</a>') == []

    def test_deduplicates_repeated_urls(self) -> None:
        url = f"{BASE}/fia_2026_f1_regulations_-_section_b_sporting_-_iss_08_-_2026-08-05.pdf"
        html = f'<a href="{url}">1</a><a href="{url}">2</a>'
        assert len(parse_listing(html)) == 1

    def test_covers_all_sections_declared_in_mapping(self) -> None:
        # Jesli ktos doda litere do SECTION_TO_TYPE, fixture ma za nia nadazyc.
        sections = {d.section for d in parse_listing(REAL_HTML) if d.section}
        assert sections == set(SECTION_TO_TYPE)


class TestSelectLatest:
    def test_keeps_only_newest_issue_per_year_and_section(self) -> None:
        latest = select_latest(parse_listing(REAL_HTML))
        sporting = [d for d in latest if d.section == "b" and d.year == 2026]
        assert len(sporting) == 1
        assert sporting[0].issue == 8

    def test_keeps_same_section_across_different_years(self) -> None:
        latest = select_latest(parse_listing(REAL_HTML))
        technical_years = sorted(d.year for d in latest if d.section == "c")
        assert technical_years == [2026, 2027]

    def test_is_independent_of_input_order(self) -> None:
        documents = parse_listing(REAL_HTML)
        forward = {(d.year, d.section): d.issue for d in select_latest(documents)}
        backward = {(d.year, d.section): d.issue for d in select_latest(documents[::-1])}
        assert forward == backward

    def test_empty_input(self) -> None:
        assert select_latest([]) == []


class TestFilename:
    def test_modern_scheme_keeps_section_letter(self) -> None:
        sporting = next(
            d for d in select_latest(parse_listing(REAL_HTML)) if d.section == "b"
        )
        # Stala nazwa = ponowne pobranie wykrywa istniejacy plik i go nie sciaga.
        assert sporting.filename == "fia_2026_section_b_sporting_iss08.pdf"

    def test_legacy_scheme_does_not_repeat_the_label(self) -> None:
        latest = select_latest(parse_listing(REAL_HTML))
        sporting_2025 = next(d for d in latest if d.year == 2025 and d.series == "sporting")
        pu = next(d for d in latest if d.series == "pu_financial")
        assert sporting_2025.filename == "fia_2025_sporting_iss05.pdf"
        assert pu.filename == "fia_2025_pu_financial_iss08.pdf"

    def test_filenames_are_unique_across_all_documents(self) -> None:
        # Kolizja nazw = jeden dokument nadpisalby drugi na dysku.
        latest = select_latest(parse_listing(REAL_HTML))
        assert len({d.filename for d in latest}) == len(latest)


class TestLegacyScheme:
    """Sezony do 2025: osobny plik na typ regulacji, inny format numeru wydania."""

    def test_parses_year_from_either_position(self) -> None:
        by_series = {d.series: d for d in parse_listing(REAL_HTML) if d.section is None}
        # "fia_2025_formula_1_..." - rok po "fia_"
        assert by_series["sporting"].year == 2025
        # "2025_fia_formula_1_..." - rok przed "fia_"
        assert by_series["pu_financial"].year == 2025

    def test_issue_without_leading_zero(self) -> None:
        sporting = [
            d for d in parse_listing(REAL_HTML) if d.section is None and d.series == "sporting"
        ]
        assert sorted(d.issue for d in sporting) == [4, 5]

    def test_pu_financial_stays_separate_from_team_financial(self) -> None:
        legacy = {d.series for d in parse_listing(REAL_HTML) if d.section is None}
        # Oba maja regulation_type "financial", ale to rozne dokumenty -
        # gdyby dzielily klucz serii, nowsze wydanie skasowaloby drugi dokument.
        assert {"financial", "pu_financial"} <= legacy
        latest = select_latest(parse_listing(REAL_HTML))
        financial_2025 = [d for d in latest if d.year == 2025 and d.regulation_type == "financial"]
        assert len(financial_2025) == 2

    def test_file_without_year_is_skipped_not_guessed(self) -> None:
        # fia_formula_1_financial_regulations_-_issue_23_-_2025-02-26.pdf
        # Data publikacji NIE jest sezonem - blednie przypisany rok trafilby
        # wprost do cytatu, wiec taki plik ma byc pominiety.
        urls = [d.url for d in parse_listing(REAL_HTML)]
        assert not any("/fia_formula_1_financial" in u for u in urls)

    def test_legacy_and_modern_coexist_in_select_latest(self) -> None:
        latest = select_latest(parse_listing(REAL_HTML))
        sporting = sorted(
            (d.year, d.issue) for d in latest if d.regulation_type == "sporting"
        )
        assert sporting == [(2025, 5), (2026, 8)]
