"""Contract tests for RagService.stats/search/ask without a model."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from src.rag.service import RagService
from src.rag.schema import SearchHit


class _Store:
    def __init__(self, count: int) -> None:
        self._count = count

    def count(self) -> int:
        return self._count


class _Retriever:
    def __init__(self, hits: list[SearchHit]) -> None:
        self.hits = hits

    def search(self, query: str, **kwargs: Any) -> list[SearchHit]:
        del query
        k = kwargs.get("k")
        return self.hits[:k] if k else self.hits


def _manifest(index_dir: Path, *, days_old: int, chunks: int = 2) -> None:
    created = datetime.now(timezone.utc) - timedelta(days=days_old)
    payload = {
        "embedding_model": "Qwen/Qwen3-Embedding-0.6B",
        "dimension": 1024,
        "total_chunks": chunks,
        "created_at": created.isoformat(timespec="seconds"),
    }
    (index_dir / "manifest.json").write_text(
        json.dumps(payload), encoding="utf-8"
    )

def test_stats_reports_stale_index(tmp_path):
    _manifest(tmp_path, days_old=90, chunks=2)
    service = RagService(index_dir=tmp_path)
    service._store = _Store(2)

    stats = service.stats()

    assert stats["chunks"] == 2
    assert stats["index_stale"] is True
    assert stats["index_age_days"] >= 89
    assert any("days old" in warning for warning in stats["warnings"])


def test_stats_reports_fresh_index(tmp_path):
    _manifest(tmp_path, days_old=1, chunks=2)
    service = RagService(index_dir=tmp_path)
    service._store = _Store(2)

    stats = service.stats()

    assert stats["index_stale"] is False
    assert stats["index_age_days"] < 2


def test_stats_warns_without_manifest(tmp_path):
    service = RagService(index_dir=tmp_path)
    service._store = _Store(2)

    stats = service.stats()

    assert stats["index_stale"] is True
    assert any("manifest" in warning for warning in stats["warnings"])


def test_doctor_without_probe(tmp_path):
    _manifest(tmp_path, days_old=90, chunks=2)
    service = RagService(index_dir=tmp_path)
    service._store = _Store(2)

    report = service.doctor(probe=False)

    assert report["ok"] is False
    checks = {check["name"]: check for check in report["checks"]}
    assert checks["freshness"]["ok"] is False
    assert checks["index_exists"]["ok"] is True
    assert checks["dimension"]["ok"] is True


def test_search_and_ask_contract(tmp_path, sample_hits):
    service = RagService(index_dir=tmp_path)
    service._retriever = _Retriever(sample_hits)
    service.llm_model = ""

    hits = service.search("ayudas", k=1)
    assert hits == sample_hits[:1]

    answer = service.ask("¿Hay ayudas?", k=2)
    assert answer.answer
    assert answer.citations
    assert answer.model is None
    assert len({c.opportunity_id for c in answer.citations}) == len(
        answer.citations
    )


def test_ask_exposes_inferred_filters_on_metadata_v2(tmp_path, sample_hits):
    _manifest(tmp_path, days_old=1, chunks=2)
    manifest_path = tmp_path / "manifest.json"
    payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    payload["metadata_version"] = 2
    manifest_path.write_text(json.dumps(payload), encoding="utf-8")

    service = RagService(index_dir=tmp_path)
    service._retriever = _Retriever(sample_hits)
    service.llm_model = ""

    answer = service.ask("ayudas de IA en Valencia", k=2)

    assert answer.filters["labels"]
    assert any("ubicación" in label for label in answer.filters["labels"])
    assert answer.filters["where"] is not None


def test_legacy_index_disables_automatic_filters(tmp_path, sample_hits):
    _manifest(tmp_path, days_old=1, chunks=2)  # no metadata_version
    service = RagService(index_dir=tmp_path)
    service._retriever = _Retriever(sample_hits)
    service.llm_model = ""

    assert service.metadata_ready() is False
    hits = service.search("ayudas de IA en Valencia", k=2)

    # The fake retriever ignores filters; the point is that the service does
    # not build a plan that would match zero rows on the legacy index.
    assert hits
    answer = service.ask("ayudas de IA en Valencia", k=2)
    assert answer.filters["where"] is None

def test_get_service_key_tracks_the_answer_model(tmp_path, monkeypatch):
    from src.rag.service import clear_service_cache, get_service

    monkeypatch.setenv("RAG_LLM_MODEL", "")
    monkeypatch.setenv("RAG_ANSWER_MODEL", "test/answer-a")
    clear_service_cache()
    try:
        first = get_service(index_dir=tmp_path)
        assert get_service(index_dir=tmp_path) is first

        monkeypatch.setenv("RAG_ANSWER_MODEL", "test/answer-b")
        second = get_service(index_dir=tmp_path)
        assert second is not first
        assert second.llm_model == "test/answer-b"
    finally:
        clear_service_cache()
