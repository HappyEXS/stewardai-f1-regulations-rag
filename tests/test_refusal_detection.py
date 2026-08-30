"""Testy wykrywania odmowy.

Na prawdziwych danych model lamal regule promptu i zwracal odmowe z doklejonym
cytatem albo konczyl nia realna odpowiedz. Od tego rozroznienia zalezy, czy
frontend pokaze panel zrodel - odmowa z lista zrodel to sprzeczny komunikat.
"""

from __future__ import annotations

import pytest

from app.rag.prompt import NO_ANSWER_PHRASE, is_refusal


class TestIsRefusal:
    def test_bare_phrase(self) -> None:
        assert is_refusal(NO_ANSWER_PHRASE)

    @pytest.mark.parametrize(
        "answer",
        [
            "Nie znajduje tego w regulacjach.",
            "  Nie znajduje tego w regulacjach.  ",
            "Nie znajduje tego w regulacjach",
            "nie znajduje tego w regulacjach.",
            "Nie znajduje tego w  regulacjach.",
        ],
    )
    def test_tolerates_whitespace_case_and_final_dot(self, answer: str) -> None:
        assert is_refusal(answer)

    def test_refusal_with_appended_citation_is_still_a_refusal(self) -> None:
        # Realny przypadek z gpt-5-nano na regulaminie 2026.
        assert is_refusal(
            "Nie znajduje tego w regulacjach. [Sporting Regulations 2026, Art. B1.9.6, s. 15]"
        )

    def test_answer_ending_with_refusal_is_an_answer(self) -> None:
        # Tresc merytoryczna padla - to nie jest odmowa, mimo doklejonej frazy.
        answer = (
            "Wyprzedzanie jest dozwolone w przypadkach a-d. "
            "[Sporting Regulations 2026, Art. B5.10.6, s. 40]\n\n"
            "Nie znajduje tego w regulacjach."
        )
        assert not is_refusal(answer)

    def test_normal_answer_is_not_a_refusal(self) -> None:
        assert not is_refusal(
            "Kara pieciu sekund jest odbywana przy nastepnym postoju. "
            "[Sporting Regulations 2026, Art. B1.9.6]"
        )

    def test_paraphrased_refusal_is_not_matched(self) -> None:
        # Swiadomie: parafraza znaczy, ze model nie trzyma sie promptu.
        # Lepiej pokazac ja jako odpowiedz niz po cichu udawac czysta odmowe.
        assert not is_refusal("Niestety nie znajduje tego w dostarczonych regulacjach.")

    def test_empty_answer_is_not_a_refusal(self) -> None:
        assert not is_refusal("")


class TestLanguageDirective:
    """Przelacznik PL/EN ma sterowac cala odpowiedzia, nie tylko interfejsem."""

    def test_directive_lands_at_the_very_end_of_the_prompt(self) -> None:
        from app.rag.prompt import LANGUAGE_DIRECTIVES, build_user_prompt

        prompt = build_user_prompt("Pytanie testowe", [], language="pl")
        # Instrukcje na koncu promptu sa przestrzegane wyrazniej niz zakopane
        # w srodku dlugiego kontekstu - stad ten test pilnuje pozycji.
        assert prompt.rstrip().endswith(LANGUAGE_DIRECTIVES["pl"])

    def test_english_directive_differs_from_polish(self) -> None:
        from app.rag.prompt import build_user_prompt

        assert "ONLY in English" in build_user_prompt("Q", [], language="en")
        assert "WYLACZNIE po polsku" in build_user_prompt("Q", [], language="pl")

    def test_no_language_means_no_directive(self) -> None:
        from app.rag.prompt import build_user_prompt

        prompt = build_user_prompt("Q", [], language=None)
        assert "ONLY in English" not in prompt
        assert "WYLACZNIE po polsku" not in prompt

    def test_unknown_language_is_ignored_not_fatal(self) -> None:
        from app.rag.prompt import build_user_prompt

        assert build_user_prompt("Q", [], language="de").endswith("twierdzeniu.")

    def test_english_refusal_is_detected(self) -> None:
        from app.rag.prompt import NO_ANSWER_PHRASE_EN

        assert is_refusal(NO_ANSWER_PHRASE_EN)
        assert is_refusal("I cannot find this in the regulations")
        assert is_refusal(
            "I cannot find this in the regulations. [Sporting Regulations 2026, Art. B1.9.6]"
        )
