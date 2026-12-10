"""Tests for the conservative matcher."""

from __future__ import annotations

from unittest.mock import patch

from agent.extraction import ExtractedCriterion, ExtractedRequirements
from agent.matching import deterministic_match, match_criteria


def _requirements() -> ExtractedRequirements:
    criteria = [
        ExtractedCriterion(
            id="c1",
            text="La empresa debe estar ubicada en España.",
            category="location",
            evidence="La empresa debe estar ubicada en España.",
            source_url="https://example.org/op-1",
        ),
        ExtractedCriterion(
            id="c2",
            text="La empresa debe estar ubicada en Francia.",
            category="location",
            evidence="La empresa debe estar ubicada en Francia.",
            source_url="https://example.org/op-1",
        ),
        ExtractedCriterion(
            id="c3",
            text="La startup debe estar en fase pre-seed o seed.",
            category="stage",
            evidence="La startup debe estar en fase pre-seed o seed.",
            source_url="https://example.org/op-1",
        ),
        ExtractedCriterion(
            id="c4",
            text="El presupuesto del proyecto debe ser inferior a 200.000 euros.",
            category="financial",
            evidence="El presupuesto del proyecto debe ser inferior a 200.000 euros.",
            source_url="https://example.org/op-1",
        ),
        ExtractedCriterion(
            id="c5",
            text="La empresa debe tener TRL 6.",
            category="other",
            evidence="La empresa debe tener TRL 6.",
            source_url="https://example.org/op-1",
        ),
    ]
    return ExtractedRequirements(
        criteria=criteria, source_url="https://example.org/op-1"
    )


def test_deterministic_matching_verdicts(profile):
    matches = {
        match.criterion_id: match
        for match in match_criteria(profile, _requirements())
    }
    assert matches["c1"].verdict == "met"
    assert matches["c2"].verdict == "not_met"
    assert matches["c3"].verdict == "met"
    assert matches["c4"].verdict == "met"
    assert matches["c5"].verdict == "unclear"
    assert all(match.evidence for match in matches.values())


def test_missing_profile_information_is_unclear():
    requirements = _requirements()
    matches = match_criteria({}, requirements)
    assert all(match.verdict == "unclear" for match in matches)


def test_llm_matching_valid_json_and_missing_criteria(profile):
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
    with patch("agent.matching.call_model_json", return_value=payload):
        matches = match_criteria(
            profile, _requirements(), llm_model="test/model"
        )
    assert len(matches) == len(_requirements().criteria)
    assert matches[0].verdict == "met"


def test_llm_met_without_evidence_is_downgraded(profile):
    payload = {
        "matches": [
            {
                "criterion_id": "c1",
                "verdict": "met",
                "reason": "",
                "evidence": "",
                "confidence": 1.0,
            }
        ]
    }
    with patch("agent.matching.call_model_json", return_value=payload):
        matches = match_criteria(
            profile, _requirements(), llm_model="test/model"
        )
    c1 = next(match for match in matches if match.criterion_id == "c1")
    assert c1.verdict == "unclear"


def test_metadata_blob_never_returns_met(profile):
    criterion = ExtractedCriterion(
        id="blob",
        text=(
            "Tipo: Concesión directa. Estado: abierta. "
            "Beneficiarios: PYME Y PERSONAS FÍSICAS."
        ),
        category="other",
        evidence="Tipo: Concesión directa. Estado: abierta.",
    )
    match = deterministic_match(profile, criterion)

    assert match.verdict == "unclear"
    assert "mezcla varios campos" in match.reason


def test_llm_guard_downgrades_metadata_blob(profile):
    requirements = ExtractedRequirements(
        criteria=[
            ExtractedCriterion(
                id="blob",
                text=(
                    "Tipo: Concesión directa. Estado: abierta. "
                    "Beneficiarios: PYME Y PERSONAS FÍSICAS."
                ),
                category="other",
                evidence="Tipo: Concesión directa. Estado: abierta.",
            )
        ]
    )
    payload = {
        "matches": [
            {
                "criterion_id": "blob",
                "verdict": "met",
                "reason": "El perfil es una PYME.",
                "evidence": "Beneficiarios: PYME Y PERSONAS FÍSICAS.",
                "confidence": 0.9,
            }
        ]
    }
    with patch("agent.matching.call_model_json", return_value=payload):
        matches = match_criteria(profile, requirements, llm_model="test/model")

    assert matches[0].verdict == "unclear"
    assert "mezcla varios campos" in matches[0].reason
