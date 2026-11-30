"""Tests for structured extraction and the JSON helper."""

from __future__ import annotations

import json
from typing import Any

import pytest

from agent.extraction import (
    ExtractedRequirements,
    deterministic_extract,
    extract_requirements,
)
from agent.llm import LLMResponseError, call_model_json
from agent.state import Opportunity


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
