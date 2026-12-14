"""A failed or empty free-model answer falls back to the extractive list."""

from __future__ import annotations

import litellm
import pytest

from src.rag import generator


def _completion_raises(**_kwargs):
    raise RuntimeError("429 rate limited")


def test_generation_error_falls_back_to_extractive(monkeypatch, sample_hits):
    monkeypatch.setattr(litellm, "completion", _completion_raises)

    answer, model, usage = generator.generate(
        "¿Hay ayudas?", sample_hits, model="openrouter/test/model"
    )

    assert answer.startswith(
        "El modelo configurado (openrouter/test/model) no respondió por límite "
        "de peticiones (429)."
    )
    assert "Ayudas para digitalización de pymes en Valencia" in answer
    assert model is None
    assert usage == {}


def test_empty_model_answer_falls_back_to_extractive(monkeypatch, sample_hits):
    class _Message:
        content = ""

    class _Choice:
        message = _Message()

    class _Response:
        choices = [_Choice()]
        usage = None

    monkeypatch.setattr(litellm, "completion", lambda **_kwargs: _Response())

    answer, model, _ = generator.generate(
        "¿Hay ayudas?", sample_hits, model="openrouter/test/model"
    )

    assert answer.startswith(
        "El modelo configurado (openrouter/test/model) no devolvió una respuesta"
    )
    assert model is None


def test_model_answer_is_returned_when_present(monkeypatch, sample_hits):
    class _Message:
        content = "  Respuesta citada [1].  "

    class _Choice:
        message = _Message()

    class _Response:
        choices = [_Choice()]
        usage = None

    monkeypatch.setattr(litellm, "completion", lambda **_kwargs: _Response())

    answer, model, _ = generator.generate(
        "¿Hay ayudas?", sample_hits, model="openrouter/test/model"
    )

    assert answer == "Respuesta citada [1]."
    assert model == "openrouter/test/model"


def test_no_model_returns_extractive_without_calling_the_provider(
    monkeypatch, sample_hits
):
    def _fail(**_kwargs):
        pytest.fail("litellm must not be called without a model")

    monkeypatch.setattr(litellm, "completion", _fail)

    answer, model, _ = generator.generate("¿Hay ayudas?", sample_hits, model="")

    assert answer.startswith("No hay un modelo de generación configurado")
    assert model is None


def test_no_model_extractive_answer_matches_question_language(monkeypatch, sample_hits):
    monkeypatch.setattr(
        litellm,
        "completion",
        lambda **_kwargs: pytest.fail("litellm must not be called"),
    )

    answer, model, _ = generator.generate(
        "What grants are available for tourism companies?",
        sample_hits,
        model="",
    )

    assert answer.startswith("No generation model is configured")
    assert "- Deadline:" in answer
    assert "- Plazo:" not in answer
    assert model is None
