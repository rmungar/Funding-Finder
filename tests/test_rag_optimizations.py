"""Cost-optimisation tests: query cache, content cache, batch matching."""

from __future__ import annotations

from typing import Any

from agent.extraction import (
    ExtractedCriterion,
    ExtractedRequirements,
    extract_requirements,
)
from agent.matching import match_criteria, match_many
from agent.state import Opportunity
from src.rag import config
from src.rag.retriever import HybridRetriever
from src.rag.service import RagService


class _Store:
    def __init__(self) -> None:
        self.queries = 0

    def query(self, embedding, *, n_results, where=None):  # noqa: ANN001
        del embedding, n_results, where
        self.queries += 1
        return []


class _Embedder:
    def __init__(self) -> None:
        self.calls = 0

    def encode_query(self, text: str):
        del text
        self.calls += 1
        return [0.1, 0.2]


class _CountingRetriever:
    def __init__(self, hits) -> None:
        self.hits = hits
        self.calls = 0

    def search(self, query: str, **kwargs: Any):
        del query
        self.calls += 1
        k = kwargs.get("k")
        return self.hits[:k] if k else self.hits


def test_query_embedding_is_reused_across_filter_attempts():
    embedder = _Embedder()
    store = _Store()
    retriever = HybridRetriever(store, embedder)

    retriever._vector_search("ayudas en Valencia", 10, None)
    retriever._vector_search("ayudas en Valencia", 10, None)

    assert embedder.calls == 1
    assert store.queries == 2
    assert retriever.query_cache_hits == 1


def test_extraction_cache_avoids_a_second_llm_call(
    monkeypatch, tmp_path, sample_hits
):
    monkeypatch.setenv("RAG_CACHE_ENABLED", "1")
    monkeypatch.setenv("RAG_CONTENT_CACHE_DIR", str(tmp_path / "cache"))
    calls = {"n": 0}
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

    def fake_call(*args, **kwargs):  # noqa: ANN002, ANN003
        del args, kwargs
        calls["n"] += 1
        return payload

    monkeypatch.setattr("agent.extraction.call_model_json", fake_call)
    opportunity = Opportunity(
        id="op-1", name="Ayudas para digitalización", is_mock=False
    )

    first = extract_requirements(
        opportunity, sample_hits[:1], llm_model="test/model"
    )
    second = extract_requirements(
        opportunity, sample_hits[:1], llm_model="test/model"
    )

    assert calls["n"] == 1
    assert first.method == "llm"
    assert second.method == "llm"
    assert second.cached is True
    assert len(second.criteria) == 1


def test_matching_cache_avoids_a_second_llm_call(
    monkeypatch, tmp_path, profile
):
    monkeypatch.setenv("RAG_CACHE_ENABLED", "1")
    monkeypatch.setenv("RAG_CONTENT_CACHE_DIR", str(tmp_path / "cache"))
    calls = {"n": 0}
    payload = {
        "matches": [
            {
                "criterion_id": "c1",
                "verdict": "met",
                "reason": "El perfil está en Valencia, España.",
                "evidence": "La empresa debe estar ubicada en España.",
                "confidence": 0.9,
            }
        ]
    }

    def fake_call(*args, **kwargs):  # noqa: ANN002, ANN003
        del args, kwargs
        calls["n"] += 1
        return payload

    monkeypatch.setattr("agent.matching.call_model_json", fake_call)
    requirements = ExtractedRequirements(
        criteria=[
            ExtractedCriterion(
                id="c1",
                text="La empresa debe estar ubicada en España.",
                category="location",
                evidence="La empresa debe estar ubicada en España.",
            )
        ]
    )

    first = match_criteria(profile, requirements, llm_model="test/model")
    second = match_criteria(profile, requirements, llm_model="test/model")

    assert calls["n"] == 1
    assert first[0].verdict == "met"
    assert second[0].cached is True


def test_batch_matching_uses_one_request(monkeypatch, profile):
    calls = {"n": 0}
    payload = {
        "matches": [
            {
                "criterion_id": "op-es::c1",
                "verdict": "met",
                "reason": "El perfil está en España.",
                "evidence": "La empresa debe estar ubicada en España.",
                "confidence": 0.9,
            },
            {
                "criterion_id": "op-fr::c1",
                "verdict": "not_met",
                "reason": "El perfil no está en Francia.",
                "evidence": "La empresa debe estar ubicada en Francia.",
                "confidence": 0.9,
            },
        ]
    }

    def fake_call(*args, **kwargs):  # noqa: ANN002, ANN003
        del args, kwargs
        calls["n"] += 1
        return payload

    monkeypatch.setattr("agent.matching.call_model_json", fake_call)
    requirements = {
        "op-es": ExtractedRequirements(
            criteria=[
                ExtractedCriterion(
                    id="c1",
                    text="La empresa debe estar ubicada en España.",
                    category="location",
                    evidence="La empresa debe estar ubicada en España.",
                )
            ]
        ),
        "op-fr": ExtractedRequirements(
            criteria=[
                ExtractedCriterion(
                    id="c1",
                    text="La empresa debe estar ubicada en Francia.",
                    category="location",
                    evidence="La empresa debe estar ubicada en Francia.",
                )
            ]
        ),
    }

    matches = match_many(
        profile,
        requirements,
        llm_model="test/model",
        use_cache=False,
        batch=True,
    )

    assert calls["n"] == 1
    assert matches["op-es"][0].verdict == "met"
    assert matches["op-fr"][0].verdict == "not_met"


def test_answer_cache_returns_without_retrieving(
    monkeypatch, tmp_path, sample_hits
):
    monkeypatch.setenv("RAG_ANSWER_CACHE_ENABLED", "1")
    monkeypatch.setenv("RAG_ANSWER_CACHE_TTL_DAYS", "7")
    monkeypatch.setenv("RAG_CONTENT_CACHE_DIR", str(tmp_path / "cache"))
    retriever = _CountingRetriever(sample_hits)
    service = RagService(index_dir=tmp_path)
    service._retriever = retriever
    service.llm_model = ""

    first = service.ask("¿Hay ayudas para pymes?", k=2)
    second = service.ask("  ¿HAY AYUDAS PARA PYMES?  ", k=2)

    assert retriever.calls == 1
    assert first.answer
    assert second.usage.get("cache_hit") is True


def test_stage_models_inherit_and_override(monkeypatch):
    monkeypatch.setenv("RAG_LLM_MODEL", "shared/model")
    monkeypatch.delenv("RAG_EXTRACTION_MODEL", raising=False)
    monkeypatch.setenv("RAG_MATCHING_MODEL", "match/model")
    monkeypatch.setenv("RAG_ANSWER_MODEL", "")

    assert config.extraction_model() == "shared/model"
    assert config.matching_model() == "match/model"
    assert config.answer_model() == ""
