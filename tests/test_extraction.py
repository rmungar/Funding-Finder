"""Tests for structured extraction and the JSON helper."""

from __future__ import annotations

import json
from typing import Any

import pytest

from agent.extraction import (
    ExtractedRequirements,
    _category,
    deterministic_extract,
    extract_requirements,
    is_atomic_criterion,
    is_metadata_blob,
)
from agent.llm import LLMError, LLMResponseError, call_model_json, reset_circuit_breaker
from agent.state import Opportunity
from src.rag.schema import SearchHit


def _opportunity() -> Opportunity:
    return Opportunity(
        id="op-1",
        name="Ayudas para digitalización",
        url="https://example.org/op-1",
        is_mock=False,
    )


def test_deterministic_extraction_extracts_fields(sample_hits):
    requirements = deterministic_extract(_opportunity(), sample_hits[:1])

    assert requirements.method == "deterministic"
    assert requirements.criteria
    assert requirements.deadline == "2026-12-31"
    assert "150" in (requirements.amount or "")
    assert any("memoria" in doc.lower() for doc in requirements.required_documents)
    for criterion in requirements.criteria:
        assert criterion.evidence
        assert criterion.source_url == "https://example.org/op-1"


def test_deterministic_extraction_is_conservative_without_eligibility_text():
    hit = type(
        "Hit",
        (),
        {
            "text": "Título de la convocatoria sin frases de elegibilidad.",
            "metadata": {},
            "url": None,
            "deadline": None,
        },
    )()
    requirements = deterministic_extract(_opportunity(), [hit])  # type: ignore[list-item]
    assert requirements.criteria == []


def test_llm_extraction_valid_json(sample_hits):
    payload = {
        "criteria": [
            {
                "id": "c1",
                "text": "Las pymes deben estar en la Comunitat Valenciana.",
                "category": "location",
                "required": True,
                "evidence": "pymes ubicadas en la Comunitat Valenciana",
                "source_url": "https://example.org/op-1",
                "confidence": 0.9,
            }
        ],
        "required_documents": ["memoria"],
        "deadline": "2026-12-31",
        "amount": "150.000 euros",
        "notes": [],
        "source_url": "https://example.org/op-1",
    }
    from unittest.mock import patch

    with patch("agent.extraction.call_model_json", return_value=payload):
        requirements = extract_requirements(
            _opportunity(), sample_hits[:1], llm_model="test/model"
        )
    assert requirements.method == "llm"
    assert len(requirements.criteria) == 1
    assert requirements.criteria[0].evidence


def test_llm_extraction_falls_back_on_error(sample_hits):
    from unittest.mock import patch

    with patch(
        "agent.extraction.call_model_json",
        side_effect=LLMResponseError("bad json"),
    ):
        requirements = extract_requirements(
            _opportunity(), sample_hits[:1], llm_model="test/model"
        )
    assert requirements.method == "deterministic"
    assert requirements.error
    assert requirements.criteria


class _Message:
    def __init__(self, content: str) -> None:
        self.content = content


class _Choice:
    def __init__(self, content: str) -> None:
        self.message = _Message(content)


class _Response:
    def __init__(self, content: str) -> None:
        self.choices = [_Choice(content)]
        self.usage = {"total_tokens": 10}


def test_call_model_json_repairs_once(monkeypatch):
    calls = {"n": 0}
    payload = {
        "criteria": [],
        "required_documents": [],
        "deadline": None,
        "amount": None,
        "notes": [],
        "source_url": None,
    }

    def fake_completion(**_: Any) -> _Response:
        calls["n"] += 1
        return _Response("not json" if calls["n"] == 1 else json.dumps(payload))

    monkeypatch.setattr("agent.llm._completion", fake_completion)
    result = call_model_json(
        "extract", model="test/model", response_model=ExtractedRequirements
    )
    assert calls["n"] == 2
    assert result["criteria"] == []


def test_call_model_json_fails_closed_after_repair(monkeypatch):
    calls = {"n": 0}

    def fake_completion(**_: Any) -> _Response:
        calls["n"] += 1
        return _Response("still not json")

    monkeypatch.setattr("agent.llm._completion", fake_completion)
    with pytest.raises(LLMResponseError):
        call_model_json(
            "extract", model="test/model", response_model=ExtractedRequirements
        )
    assert calls["n"] == 2


# Field splitting, blobs and categories --------------------------------------


def _hit(text: str, *, opportunity_id: str = "op-1") -> SearchHit:
    return SearchHit(
        id=f"{opportunity_id}::000",
        text=text,
        metadata={
            "opportunity_id": opportunity_id,
            "title": "Convocatoria de prueba",
            "url": "https://example.org/op-1",
        },
    )


def test_metadata_blob_and_atomic_helpers():
    blob = (
        "Tipo: Concesión directa. Estado: abierta. Beneficiarios: "
        "PYME Y PERSONAS FÍSICAS."
    )
    atomic = "Beneficiarios: PYME Y PERSONAS FÍSICAS QUE DESARROLLAN ACTIVIDAD."

    assert is_metadata_blob(blob) is True
    assert is_metadata_blob(atomic) is False
    assert is_atomic_criterion(atomic) is True
    assert is_atomic_criterion(blob) is False


def test_category_uses_the_field_not_just_keywords():
    assert _category("Beneficiarios: PYME") == "beneficiary"
    assert _category("Documentación: estatutos") == "documents"
    assert _category("Plazo: 31/12/2026") == "deadline"
    assert _category("Sectores: turismo") == "sector"
    assert _category("Importe: 45.000 euros") == "financial"


def test_field_split_keeps_only_requirement_fields():
    text = (
        "Convocatoria: Ayudas X\n"
        "Organismo: Generalitat\n"
        "Tipo: Concesión directa - canónica\n"
        "Estado: abierta\n"
        "Plazo de solicitud: 2026-12-31\n"
        "Importe: 45000.0 EUR\n"
        "Sectores: Turismo; Hostelería\n"
        "Beneficiarios: PYME Y PERSONAS FÍSICAS\n"
        "Ámbito geográfico: ES / España\n"
        "Resumen: Ayudas para pymes\n"
    )
    opportunity = Opportunity(id="op-1", name="Ayudas X", is_mock=False)
    requirements = deterministic_extract(opportunity, [_hit(text)])

    assert len(requirements.criteria) == 1
    criterion = requirements.criteria[0]
    assert criterion.category == "beneficiary"
    assert criterion.text.startswith("Beneficiarios:")
    assert "Ámbito" not in criterion.text
    assert criterion.evidence == "PYME Y PERSONAS FÍSICAS"
    assert requirements.deadline == "2026-12-31"
    assert "45000" in (requirements.amount or "")


def test_equivalent_field_values_are_deduplicated():
    text = "Beneficiarios: PYME Y PERSONAS FÍSICAS"
    opportunity = Opportunity(id="op-1", name="Ayudas X", is_mock=False)
    requirements = deterministic_extract(
        opportunity, [_hit(text), _hit(text, opportunity_id="op-1")]
    )

    assert len(requirements.criteria) == 1


def test_llm_metadata_blob_is_discarded(sample_hits):
    from unittest.mock import patch

    payload = {
        "criteria": [
            {
                "id": "c1",
                "text": (
                    "Tipo: Concesión directa. Estado: abierta. "
                    "Beneficiarios: PYME."
                ),
                "category": "other",
                "required": True,
                "evidence": "Tipo: Concesión directa. Estado: abierta.",
                "confidence": 0.9,
            },
            {
                "id": "c2",
                "text": "Las pymes deben estar en la Comunitat Valenciana.",
                "category": "location",
                "required": True,
                "evidence": "pymes ubicadas en la Comunitat Valenciana",
                "confidence": 0.9,
            },
        ],
        "required_documents": [],
        "deadline": None,
        "amount": None,
        "notes": [],
        "source_url": None,
    }
    with patch("agent.extraction.call_model_json", return_value=payload):
        requirements = extract_requirements(
            _opportunity(), sample_hits[:1], llm_model="test/model"
        )

    assert len(requirements.criteria) == 1
    assert requirements.criteria[0].text.startswith("Las pymes")
    assert any("metadatos" in note for note in requirements.notes)


def test_call_model_json_retries_429_with_backoff(monkeypatch):
    monkeypatch.setenv("RAG_LLM_MAX_RETRIES", "3")
    monkeypatch.setenv("RAG_LLM_RETRY_BASE_SECONDS", "0")
    monkeypatch.delenv("RAG_LLM_FALLBACK_MODEL", raising=False)
    monkeypatch.delenv("RAG_LLM_MODELS", raising=False)
    reset_circuit_breaker()

    calls = {"n": 0}

    def fake_completion(**_: Any) -> _Response:
        calls["n"] += 1
        if calls["n"] <= 2:
            raise RuntimeError("429 rate limited")
        return _Response(json.dumps({"ok": True}))

    monkeypatch.setattr("agent.llm._completion", fake_completion)
    result = call_model_json("hi", model="test/model")

    assert result == {"ok": True}
    assert calls["n"] == 3


def test_call_model_json_400_is_not_retried(monkeypatch):
    monkeypatch.setenv("RAG_LLM_MAX_RETRIES", "3")
    monkeypatch.setenv("RAG_LLM_RETRY_BASE_SECONDS", "0")
    monkeypatch.delenv("RAG_LLM_FALLBACK_MODEL", raising=False)
    monkeypatch.delenv("RAG_LLM_MODELS", raising=False)
    reset_circuit_breaker()

    calls = {"n": 0}

    def fake_completion(**_: Any) -> _Response:
        calls["n"] += 1
        raise RuntimeError("400 bad request")

    monkeypatch.setattr("agent.llm._completion", fake_completion)
    with pytest.raises(LLMError):
        call_model_json("hi", model="test/model")

    assert calls["n"] == 1


def test_call_model_json_falls_back_after_rate_limit(monkeypatch):
    monkeypatch.setenv("RAG_LLM_MAX_RETRIES", "2")
    monkeypatch.setenv("RAG_LLM_RETRY_BASE_SECONDS", "0")
    monkeypatch.setenv("RAG_LLM_FALLBACK_MODEL", "fallback/model")
    reset_circuit_breaker()

    seen: list[str] = []

    def fake_completion(**kwargs: Any) -> _Response:
        seen.append(kwargs["model"])
        if kwargs["model"] == "primary/model":
            raise RuntimeError("429 rate limited")
        return _Response(json.dumps({"ok": True}))

    monkeypatch.setattr("agent.llm._completion", fake_completion)
    result = call_model_json("hi", model="primary/model")

    assert result == {"ok": True}
    assert seen == ["primary/model", "primary/model", "fallback/model"]
