"""Testy skladania payloadu do LLM.

Roznice miedzy rodzinami modeli (max_tokens vs max_completion_tokens,
temperature akceptowana lub odrzucana) sa wartosciami w .env. Ten test pilnuje,
ze zmiana wartosci faktycznie zmienia payload - i ze nic sie nie wysyla
"na wszelki wypadek".
"""

from __future__ import annotations

import pytest

from app.config import Settings


class FakeClient:
    """Buduje payload metoda z OpenAICompatibleClient, bez tworzenia httpx."""

    def __init__(self, settings: Settings) -> None:
        from app.llm.openai_compatible import OpenAICompatibleClient

        self.model = settings.llm_model
        self._temperature = settings.llm_temperature
        self._max_tokens = settings.llm_max_tokens
        self._token_param = settings.llm_token_param
        self._extra_params = settings.llm_extra_params
        self._build = OpenAICompatibleClient._build_payload.__get__(self)

    def payload(self) -> dict:
        return self._build(system="S", user="U")


def build(**overrides) -> dict:
    base = {"llm_api_key": "test-key", "llm_model": "gpt-5-nano", "_env_file": None}
    return FakeClient(Settings(**{**base, **overrides})).payload()


def test_reasoning_model_shape_omits_temperature() -> None:
    # Wartosc limitu podana wprost - test sprawdza KSZTALT payloadu,
    # a nie to, jaka akurat jest domyslna wartosc w configu.
    payload = build(
        llm_temperature=None, llm_token_param="max_completion_tokens", llm_max_tokens=1200
    )
    assert "temperature" not in payload
    assert "max_tokens" not in payload
    assert payload["max_completion_tokens"] == 1200


def test_classic_model_shape_sends_temperature_and_max_tokens() -> None:
    payload = build(llm_temperature=0.0, llm_token_param="max_tokens", llm_max_tokens=800)
    assert payload["temperature"] == 0.0
    assert payload["max_tokens"] == 800
    assert "max_completion_tokens" not in payload


def test_empty_temperature_in_env_means_unset() -> None:
    # Pusta wartosc w .env nie moze byc bledem parsowania ani temperature=0.
    assert Settings(llm_temperature="", _env_file=None).llm_temperature is None


def test_extra_params_are_merged() -> None:
    payload = build(llm_extra_params={"reasoning_effort": "minimal", "verbosity": "low"})
    assert payload["reasoning_effort"] == "minimal"
    assert payload["verbosity"] == "low"


def test_extra_params_can_override_defaults() -> None:
    payload = build(llm_extra_params={"model": "override-me"})
    assert payload["model"] == "override-me"


def test_messages_carry_system_and_user_roles() -> None:
    payload = build()
    assert [m["role"] for m in payload["messages"]] == ["system", "user"]
    assert payload["messages"][0]["content"] == "S"
    assert payload["messages"][1]["content"] == "U"


def test_invalid_token_param_is_rejected() -> None:
    with pytest.raises(ValueError, match="LLM_TOKEN_PARAM"):
        Settings(llm_token_param="maxTokens", _env_file=None)
