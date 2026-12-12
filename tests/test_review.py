"""Tests for the Search-tab human checkpoint."""

from ui.review import (
    choices,
    confirm,
    new_review_state,
    record_decision,
    status,
)


def test_review_requires_a_decision_for_every_opportunity():
    pairs = [
        ("doc one", {"title": "Opportunity A", "opportunity_id": "a"}),
        ("doc two", {"title": "Opportunity B", "opportunity_id": "b"}),
    ]
    state = new_review_state(pairs)

    state = record_decision(state, choices(state)[0], "accept", "Looks relevant")

    report, message = confirm(state, "en")
    assert report is None
    assert "Opportunity B" in message
    assert status(state, "en") == "1/2 opportunities reviewed."


def test_confirm_builds_a_report_after_all_reviews():
    pairs = [
        ("doc one", {
            "title": "Opportunity A",
            "opportunity_id": "a",
            "url": "https://example.org/a",
        }),
    ]
    state = new_review_state(pairs)
    state = record_decision(state, choices(state)[0], "reject", "Not eligible")

    report, message = confirm(state, "en")

    assert report is not None
    assert "Opportunity A" in report
    assert "reject" in report
    assert "https://example.org/a" in report
    assert "Human review confirmed" in message
