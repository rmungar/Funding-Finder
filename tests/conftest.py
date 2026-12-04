"""Shared fixtures for the RAG/agent tests (no network, no model)."""

from __future__ import annotations

from typing import Any

import pytest

from src.rag.schema import SearchHit


class FakeRagService:
    """Small stand-in for :class:`src.rag.service.RagService`."""

    def __init__(
        self,
        hits: list[SearchHit] | None = None,
        *,
        available: bool = True,
        chunks: int | None = None,
        stale: bool = False,
        answer: str = "Respuesta RAG de prueba.",
    ) -> None:
        self.hits = hits or []
        self._available = available
        self._chunks = len(self.hits) if chunks is None else chunks
        self._stale = stale
        self._answer = answer

    def available(self) -> bool:
        return self._available

    def stats(self) -> dict[str, Any]:
        return {
            "chunks": self._chunks,
            "index_stale": self._stale,
            "warnings": ["index stale"] if self._stale else [],
            "error": None,
            "index_dir": "fake",
        }

    def search(
        self,
        query: str,
        *,
        k: int | None = None,
        where: dict[str, Any] | None = None,
        active_only: bool = True,
        contains: dict[str, str] | None = None,
        contains_any: dict[str, list[str]] | None = None,
        auto_filter: bool | None = None,
        filter_fallback: bool | None = None,
    ) -> list[SearchHit]:
        del (
            query,
            where,
            active_only,
            contains,
            contains_any,
            auto_filter,
            filter_fallback,
        )
        return self.hits[: (k or len(self.hits))]

    def ask(self, question: str, **_: Any) -> Any:
        del question
        return type("Answer", (), {"answer": self._answer})()


@pytest.fixture(autouse=True)
def _isolate_rag_cache(monkeypatch, tmp_path):
    """Keep the disk caches and answer cache out of the repository tests."""
    monkeypatch.setenv("RAG_CACHE_ENABLED", "0")
    monkeypatch.setenv("RAG_ANSWER_CACHE_ENABLED", "0")
    monkeypatch.setenv("RAG_CONTENT_CACHE_DIR", str(tmp_path / "rag_cache"))


@pytest.fixture
def sample_hits() -> list[SearchHit]:
    return [
        SearchHit(
            id="op-1::000",
            text=(
                "Podrán solicitar estas ayudas las pymes ubicadas en la "
                "Comunitat Valenciana. El plazo de solicitud termina el "
                "31/12/2026. El importe máximo es de 150.000 euros. Deberán "
                "presentar la memoria del proyecto, los estatutos y el "
                "certificado de estar al corriente de pagos."
            ),
            metadata={
                "opportunity_id": "op-1",
                "title": "Ayudas para digitalización de pymes en Valencia",
                "organization": "Generalitat Valenciana",
                "url": "https://example.org/op-1",
                "deadline": "2026-12-31",
                "amount_text": "150.000",
                "currency": "EUR",
                "documents": "Memoria | Estatutos",
                "indexed_at": "2026-11-01",
            },
        ),
        SearchHit(
            id="op-2::000",
            text=(
                "La entidad solicitante debe estar ubicada en Francia. El "
                "proyecto debe tener TRL 6. El plazo termina el 2027-03-31."
            ),
            metadata={
                "opportunity_id": "op-2",
                "title": "Programme innovation France",
                "organization": "Bpifrance",
                "url": "https://example.org/op-2",
                "deadline": "2027-03-31",
                "indexed_at": "2026-11-01",
            },
        ),
    ]


@pytest.fixture
def profile() -> dict[str, str]:
    return {
        "description": "Plataforma de IA para municipios.",
        "sector": "Civic tech / inteligencia artificial",
        "stage": "pre-seed",
        "location": "Valencia, Spain",
        "budget": "EUR 150,000",
    }
