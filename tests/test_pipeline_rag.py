"""Pipeline integration tests in RAG mode (fake service, no model)."""

from __future__ import annotations

from pathlib import Path

from agent.pipeline import CHECKPOINT_1, new_run, run, submit_human_decisions
from agent.state import HumanDecision
from src.rag.schema import SearchHit

from .conftest import FakeRagService


def _configure(monkeypatch, tmp_path: Path, service: FakeRagService) -> None:
    monkeypatch.setenv("RAG_AGENT_ENABLED", "1")
    monkeypatch.setenv("RAG_LLM_MODEL", "")
    monkeypatch.setenv("FUNDING_FINDER_RUNS_DIR", str(tmp_path / "runs"))
    monkeypatch.setattr(
        "src.rag.service.RagService", lambda *args, **kwargs: service
    )


def test_pipeline_rag_mode(monkeypatch, tmp_path, profile, sample_hits):
    service = FakeRagService(sample_hits)
    _configure(monkeypatch, tmp_path, service)

    state = run(new_run(profile))

    assert state.status == "waiting_for_human"
    assert state.step == CHECKPOINT_1
    assert state.data_mode == "rag"
    assert state.rag_status == "ok"
    assert state.index_status == "ok"
    assert state.extraction_status in {"ok", "fallback"}
    assert state.matching_status == "ok"
    assert state.items
    assert all(not item.is_mock for item in state.items)

    criteria = [criterion for item in state.items for criterion in item.criteria]
    assert criteria
    assert all(criterion.evidence for criterion in criteria)
    assert all(criterion.source_url for criterion in criteria)
    assert all(
        criterion.verdict in {"met", "unclear", "not_met"} for criterion in criteria
    )
    for criterion in criteria:
        if criterion.verdict == "met":
            assert criterion.evidence


def test_pipeline_report_hides_pipeline_and_usage_details(
    monkeypatch, tmp_path, profile, sample_hits
):
    service = FakeRagService(sample_hits)
    _configure(monkeypatch, tmp_path, service)
    state = run(new_run(profile))
    state.usage.calls = 30
    state.usage.tokens = 1200
    state.usage.cache_hits = 4

    decisions = [
        HumanDecision(
            checkpoint=CHECKPOINT_1,
            item_id=item.id,
            action="confirm",
            rationale="test",
        )
        for item in state.items
    ]
    state = submit_human_decisions(state, decisions)

    assert state.status == "done"
    markdown_path = Path(state.output["markdown_path"])
    assert markdown_path.is_file()
    markdown = markdown_path.read_text(encoding="utf-8")
    for detail in (
        "Data quality",
        "**RAG:**",
        "**Extraction:**",
        "**Matching:**",
        "**Index:**",
        "Index warning:",
        "Model calls:",
        "Tokens:",
        "Cache hits:",
    ):
        assert detail not in markdown
    assert "usage" not in state.output


def test_empty_index_falls_back_to_mock(monkeypatch, tmp_path, profile):
    service = FakeRagService([], available=False, chunks=0)
    _configure(monkeypatch, tmp_path, service)

    state = run(new_run(profile))

    assert state.data_mode == "mock"
    assert state.rag_status == "error"
    assert state.rag_error
    assert len(state.items) == 3
    assert all(item.is_mock for item in state.items)


def test_strict_rag_fails_instead_of_mock(monkeypatch, tmp_path, profile):
    service = FakeRagService([], available=False, chunks=0)
    _configure(monkeypatch, tmp_path, service)

    state = run(new_run(profile, strict_rag=True))

    assert state.status == "error"
    assert state.rag_status == "error"
    assert state.items == []
    assert state.errors
    assert any("strict-rag" in error for error in state.errors)


def test_stale_index_sets_warning(monkeypatch, tmp_path, profile, sample_hits):
    service = FakeRagService(sample_hits, stale=True)
    _configure(monkeypatch, tmp_path, service)

    state = run(new_run(profile))

    assert state.index_status == "stale"
    assert state.index_warnings
    assert state.data_mode == "rag"


def _hit(opportunity_id: str, title: str, text: str, type_norm: str = ""):
    return SearchHit(
        id=f"{opportunity_id}::000",
        text=text,
        metadata={
            "opportunity_id": opportunity_id,
            "title": title,
            "organization": "Organismo",
            "url": f"https://example.org/{opportunity_id}",
            "opportunity_type_norm": type_norm,
        },
    )


_REQUIREMENT_TEXT = (
    "Beneficiarios: PYME Y PERSONAS FÍSICAS QUE DESARROLLAN ACTIVIDAD"
)


def test_direct_award_is_excluded_and_shown_in_quality_section(
    monkeypatch, tmp_path, profile
):
    award = _hit(
        "bdns:1",
        "Subvención nominativa a la Universitat Politècnica de València",
        _REQUIREMENT_TEXT,
        "concesion directa canonica",
    )
    open_call = _hit(
        "bdns:2",
        "Ayudas para pymes en Valencia",
        _REQUIREMENT_TEXT,
        "concurrencia competitiva",
    )
    service = FakeRagService([award, open_call])
    _configure(monkeypatch, tmp_path, service)

    state = run(new_run(profile))

    assert state.excluded_direct_awards
    assert [item.id for item in state.items] == ["bdns:2"]

    decisions = [
        HumanDecision(
            checkpoint=CHECKPOINT_1,
            item_id=item.id,
            action="confirm",
            rationale="test",
        )
        for item in state.items
    ]
    state = submit_human_decisions(state, decisions)

    assert state.output["excluded_direct_awards"]
    markdown = Path(state.output["markdown_path"]).read_text(encoding="utf-8")
    assert "concesión directa" in markdown
    assert "Concesiones directas excluidas" in markdown


def test_zero_criteria_is_reported_as_insufficient(monkeypatch, tmp_path, profile):
    empty = _hit(
        "bdns:3",
        "Ayudas sin requisitos verificables",
        "Título de la convocatoria sin frases de elegibilidad.",
    )
    service = FakeRagService([empty])
    _configure(monkeypatch, tmp_path, service)

    state = run(new_run(profile))
    assert state.items and state.items[0].included is False

    decisions = [
        HumanDecision(
            checkpoint=CHECKPOINT_1,
            item_id=item.id,
            action="confirm",
            rationale="test",
        )
        for item in state.items
    ]
    state = submit_human_decisions(state, decisions)

    assert "0 de 1 incluidas" in state.output["summary"]
    assert "1 excluidas por requisitos insuficientes" in state.output["summary"]
    assert state.output["shortlist"] == []
