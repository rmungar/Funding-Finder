"""Tests for the agent UI helpers (no Gradio, no network)."""

from __future__ import annotations

from agent.state import Criterion, Opportunity, RunState
from ui import agent_view as view


def _state() -> RunState:
    return RunState(
        data_mode="rag",
        rag_status="ok",
        extraction_status="ok",
        matching_status="ok",
        index_status="ok",
        items=[
            Opportunity(
                id="caf433b5-1",
                name="Rural Digitisation Grant",
                organization="Example Agency",
                deadline="2027-03-31",
                amount="EUR 75,000",
                url="https://example.org/call",
                is_mock=False,
                criteria=[
                    Criterion(
                        id="c1",
                        text="The company must be a Spanish SME.",
                        verdict="met",
                        evidence="Spain, SME",
                    ),
                    Criterion(id="c2", text="Turnover below EUR 10M.", verdict="unclear"),
                ],
                required_documents=["Business plan"],
            )
        ],
    )


def test_label_round_trip() -> None:
    state = _state()
    assert view.item_id(view.label(state.items[0]), state) == "caf433b5-1"
    assert view.item_id("not a real label", state) is None
    assert view.item_id(None, state) is None


def test_cards_render_verdicts_and_escape_html() -> None:
    state = _state()
    state.items[0].name = "<script>alert(1)</script>"
    html = view.cards(state)

    assert "&lt;script&gt;" in html
    assert "<script>alert(1)</script>" not in html
    assert "Appears to be met" in html and "Unclear" in html
    assert "https://example.org/call" in html


def test_summary_hides_pipeline_and_usage_details() -> None:
    state = _state()
    state.usage.calls = 30
    state.usage.tokens = 1200
    state.usage.cache_hits = 4
    state.index_warnings = ["stale index"]

    summary = view.summary(state)

    assert "**1 of 1** opportunities included" in summary
    for detail in (
        "RAG:",
        "Extraction:",
        "Matching:",
        "Index:",
        "Model calls:",
        "Tokens:",
        "Cache hits:",
        "Index warning:",
    ):
        assert detail not in summary


def test_review_flow_builds_human_decisions() -> None:
    state = _state()
    selected = view.choices(state)[0]

    decisions = view.record({}, state, selected, "accept", "  clear fit  ")
    assert decisions == {"caf433b5-1": {"action": "accept", "rationale": "clear fit"}}
    assert view.missing(state, decisions) == []
    assert "1/1" in view.progress(state, decisions)

    human = view.decisions(state, decisions)
    assert human[0].checkpoint == "checkpoint_1"
    assert human[0].item_id == "caf433b5-1"
    assert human[0].action == "accept"


def test_record_ignores_unknown_action() -> None:
    state = _state()
    selected = view.choices(state)[0]
    assert view.record({}, state, selected, "destroy", None) == {}


def test_profile_dropdowns_become_exact_filters() -> None:
    from agent.rag_bridge import profile_query
    from src.rag.filters import extract_filters

    profile = view.parse_profile(
        "A rural hotel that wants to digitalise bookings",
        "ES", "hosteleria", "pyme", "loan", "seed", "",
    )
    assert profile["location"] == "España" and profile["type"] == "préstamo"
    assert profile["stage"] == "seed"

    labels = extract_filters(profile_query(profile)).labels
    assert "país=ES" in labels
    assert "sector=hostelería/turismo" in labels
    assert "beneficiario=pyme" in labels
    assert "tipo=préstamo" in labels

    empty = view.parse_profile("x", "any", "any", "any", "any", "", "")
    assert empty == {"description": "x"}
