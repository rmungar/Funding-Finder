"""Tests for the pure UI helpers (no Gradio, no model, no network)."""

from __future__ import annotations

import pytest

from agent import ui_helpers
from agent.pipeline import CHECKPOINT_1
from agent.state import Criterion, Opportunity, RunState


def _state(*, included: bool = True) -> RunState:
    return RunState(
        run_id="test-run",
        status="waiting_for_human",
        step=CHECKPOINT_1,
        items=[
            Opportunity(
                id="op-1",
                name="Ayuda de prueba",
                organization="Organismo",
                url="https://example.org/op-1",
                included=included,
                criteria=[
                    Criterion(
                        id="op-1-c1",
                        text="La empresa debe tener sede en España.",
                        verdict="unclear",
                        evidence="Podrán solicitar las pymes ubicadas en España.",
                        category="territorio",
                        source_url="https://example.org/op-1",
                    ),
                    Criterion(
                        id="op-1-c2",
                        text="El proyecto debe ser de IA.",
                        verdict="met",
                    ),
                ],
            )
        ],
    )


# Profile --------------------------------------------------------------------


def test_profile_validation():
    profile = ui_helpers.profile_from_form("corta", "IA", "seed", "", "")
    errors = ui_helpers.validate_profile(profile)
    assert len(errors) == 2
    assert profile["budget"] == "no indicado"


def test_valid_profile_has_no_errors():
    profile = ui_helpers.profile_from_form(
        "Plataforma de datos para municipios pequeños.",
        "Civic tech",
        "pre-seed",
        "Valencia",
        "150.000 €",
    )
    assert ui_helpers.validate_profile(profile) == []


# Table rendering ------------------------------------------------------------


def test_checkpoint_rows_are_read_only_context():
    rows = ui_helpers.checkpoint_rows(_state())
    assert len(rows) == 2
    assert len(rows[0]) == len(ui_helpers.COLUMNS)
    assert rows[0][0] == "op-1-c1"
    # The call name and the criterion text are context, not editable fields.
    assert "Ayuda de prueba" in rows[0][1]
    assert "La empresa debe tener sede en España." in rows[0][1]
    assert "Convocatoria y criterio" not in ui_helpers.EDITABLE_COLUMNS


# Checkpoint parsing ---------------------------------------------------------


def test_parse_confirm_without_changes_keeps_state():
    state = _state()
    result = ui_helpers.parse_checkpoint(state, ui_helpers.checkpoint_rows(state))
    assert result.ok
    assert result.changed_items == []
    assert [d.action for d in result.decisions] == ["confirm"]
    assert state.items[0].criteria[0].verdict == "unclear"


def test_parse_verdict_change_requires_rationale():
    state = _state()
    rows = ui_helpers.checkpoint_rows(state)
    rows[0][2] = "Cumple"
    result = ui_helpers.parse_checkpoint(state, rows)
    assert not result.ok
    assert "racionalidad" in result.errors[0].lower()
    # Nothing is applied before validation.
    assert state.items[0].criteria[0].verdict == "unclear"


def test_parse_verdict_change_with_rationale():
    state = _state()
    rows = ui_helpers.checkpoint_rows(state)
    rows[0][2] = "✅ Aparece cumplido"
    rows[0][5] = "La sede está en Valencia."
    result = ui_helpers.parse_checkpoint(state, rows)
    assert result.ok, result.errors
    assert result.verdicts == {"op-1-c1": "met"}
    action = result.decisions[0]
    assert action.action == "edit"
    assert action.criterion_id == "op-1-c1"
    assert action.rationale == "La sede está en Valencia."


def test_parse_rejects_unknown_verdict():
    state = _state()
    rows = ui_helpers.checkpoint_rows(state)
    rows[0][2] = "quizá"
    result = ui_helpers.parse_checkpoint(state, rows)
    assert not result.ok
    assert "no válido" in result.errors[0]


def test_parse_rejects_duplicate_rows():
    state = _state()
    rows = ui_helpers.checkpoint_rows(state)
    rows.append(list(rows[0]))
    result = ui_helpers.parse_checkpoint(state, rows)
    assert not result.ok
    assert "dos veces" in result.errors[0]


def test_parse_exclusion_changes_included_flag():
    state = _state()
    rows = ui_helpers.checkpoint_rows(state)
    rows[0][4] = False
    rows[1][4] = False
    rows[0][5] = "No encaja en el sector."
    result = ui_helpers.parse_checkpoint(state, rows)
    assert result.ok, result.errors
    assert result.included == {"op-1": False}
    assert any(d.action == "reject" for d in result.decisions)


def test_human_note_does_not_overwrite_the_agent_reading():
    state = _state()
    state.items[0].criteria[0].note = "Lectura del agente."
    rows = ui_helpers.checkpoint_rows(state)
    assert rows[0][3] == ""  # the reviewer note starts empty
    rows[0][3] = "Revisado con las bases oficiales."
    rows[0][5] = "Comprobado en el BOE."
    result = ui_helpers.parse_checkpoint(state, rows)
    assert result.ok, result.errors
    applied = ui_helpers.apply_checkpoint(state, result)
    criterion = applied.items[0].criteria[0]
    assert criterion.note == "Lectura del agente."
    assert criterion.human_note == "Revisado con las bases oficiales."
    assert any(
        d.criterion_id == "op-1-c1" and d.new_value.startswith("Revisado")
        for d in applied.human_decisions
    )


def test_apply_checkpoint_advances_the_pipeline(monkeypatch):
    state = _state()
    rows = ui_helpers.checkpoint_rows(state)
    rows[0][2] = "Cumple"
    rows[0][5] = "Sede en Valencia."
    result = ui_helpers.parse_checkpoint(state, rows)
    applied = ui_helpers.apply_checkpoint(state, result)
    assert applied.status == "done"
    assert applied.items[0].criteria[0].verdict == "met"
    assert len(applied.human_decisions) == len(result.decisions)
    assert any(
        d.criterion_id == "op-1-c1" and d.new_value == "met"
        for d in applied.human_decisions
    )


def test_apply_refuses_invalid_result():
    state = _state()
    rows = ui_helpers.checkpoint_rows(state)
    rows[0][2] = "Cumple"  # no rationale
    result = ui_helpers.parse_checkpoint(state, rows)
    with pytest.raises(ValueError):
        ui_helpers.apply_checkpoint(state, result)
    assert state.status == "waiting_for_human"


# Rendering ------------------------------------------------------------------


def test_render_checkpoint_shows_sources_and_disclaimer():
    markdown = ui_helpers.render_checkpoint_markdown(_state())
    assert "https://example.org/op-1" in markdown
    assert "no es una decisión de elegibilidad" in markdown.lower() or (
        "ningún veredicto" in markdown.lower()
    )
    assert "La empresa debe tener sede en España." in markdown


def test_summary_and_counts_ignore_excluded_items():
    state = _state()
    assert ui_helpers.verdict_counts(state)["met"] == 1
    state.items[0].included = False
    counts = ui_helpers.verdict_counts(state)
    assert counts == {"met": 0, "unclear": 0, "not_met": 0}
    assert "0 de 1" in ui_helpers.summary_line(state)


def test_data_quality_marks_synthetic_data():
    state = _state()
    state.data_mode = "mock"
    state.rag_status = "error"
    text = ui_helpers.data_quality_markdown(state)
    assert "mock" in text
    assert "RAG" in text
