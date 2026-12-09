"""Direct-award filtering, minimum criteria and relaxation reporting."""

from __future__ import annotations

from typing import Any

from agent.rag_bridge import (
    DIRECT_AWARD_REASON,
    INSUFFICIENT_REQUIREMENTS_REASON,
    build_opportunities,
    is_direct_award,
)
from src.rag.filters import QueryFilters
from src.rag.schema import SearchHit


def _hit(
    opportunity_id: str,
    title: str,
    text: str,
    *,
    type_norm: str = "",
) -> SearchHit:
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


class _Service:
    def __init__(
        self,
        first: list[SearchHit],
        second: list[SearchHit] | None = None,
        plan: QueryFilters | None = None,
    ) -> None:
        self.first = first
        self.second = second
        self.plan = plan or QueryFilters()
        self.calls = 0

    def available(self) -> bool:
        return True

    def search_with_filters(self, query: str, **_: Any):
        del query
        self.calls += 1
        if self.calls == 1 or self.second is None:
            return self.first, self.plan
        return self.second, QueryFilters()


_OPEN_TEXT = (
    "Beneficiarios: PYME Y PERSONAS FÍSICAS QUE DESARROLLAN ACTIVIDAD "
    "ECONÓMICA"
)
_EMPTY_TEXT = "Título de la convocatoria sin frases de elegibilidad."


def test_is_direct_award_detects_nominal_and_named_grants():
    assert is_direct_award(
        {
            "title": (
                "Subvención nominativa a la Universitat Politècnica de "
                "València"
            ),
            "opportunity_type_norm": "concesion directa canonica",
        }
    )
    assert is_direct_award(
        {
            "title": "Ayuda concedida a la Fundación X para el proyecto",
            "opportunity_type_norm": "concesion directa",
        }
    )
    assert not is_direct_award(
        {
            "title": "Ayudas para la digitalización de pymes",
            "opportunity_type_norm": "concurrencia competitiva",
        }
    )


def test_build_opportunities_excludes_direct_awards_before_limit():
    award = _hit(
        "bdns:1",
        "Subvención nominativa a la Universitat Politècnica de València",
        _OPEN_TEXT,
        type_norm="concesion directa canonica",
    )
    open_call = _hit(
        "bdns:2",
        "Ayudas para pymes en Valencia",
        _OPEN_TEXT,
        type_norm="concurrencia competitiva",
    )
    service = _Service([award, open_call])
    excluded: list[dict[str, Any]] = []

    opportunities = build_opportunities(
        {"description": "Startup de IA", "sector": "software"},
        limit=1,
        service=service,  # type: ignore[arg-type]
        min_criteria=1,
        excluded_direct_awards=excluded,
    )

    assert [item.id for item in opportunities] == ["bdns:2"]
    assert excluded == [
        {
            "id": "bdns:1",
            "title": "Subvención nominativa a la Universitat Politècnica de València",
            "reason": DIRECT_AWARD_REASON,
        }
    ]


def test_opportunity_without_criteria_is_excluded_and_reason_kept():
    empty = _hit("bdns:1", "Ayudas sin requisitos", _EMPTY_TEXT)
    usable = _hit("bdns:2", "Ayudas con requisitos", _OPEN_TEXT)
    service = _Service([empty, usable])

    opportunities = build_opportunities(
        {"description": "Startup de IA", "sector": "software"},
        limit=1,
        service=service,  # type: ignore[arg-type]
        min_criteria=1,
    )

    # Sorting happens before the limit: the usable call wins even though the
    # empty one came first in retrieval order.
    assert [item.id for item in opportunities] == ["bdns:2"]


def test_opportunity_without_criteria_gets_exclusion_reason():
    empty = _hit("bdns:1", "Ayudas sin requisitos", _EMPTY_TEXT)
    service = _Service([empty])

    opportunities = build_opportunities(
        {"description": "Startup de IA", "sector": "software"},
        limit=1,
        service=service,  # type: ignore[arg-type]
        min_criteria=1,
    )

    assert len(opportunities) == 1
    assert opportunities[0].included is False
    assert opportunities[0].exclusion_reason == INSUFFICIENT_REQUIREMENTS_REASON


def test_empty_result_falls_back_to_nearest_and_marks_low_confidence():
    nearest = _hit("bdns:9", "Convocatoria cercana", _OPEN_TEXT)
    service = _Service([], [nearest])

    opportunities = build_opportunities(
        {"description": "Startup de IA", "sector": "inventado"},
        limit=1,
        service=service,  # type: ignore[arg-type]
        min_criteria=1,
    )

    assert len(opportunities) == 1
    assert "sectores/beneficiarios" in opportunities[0].relaxed_filters
    assert opportunities[0].low_confidence is True
