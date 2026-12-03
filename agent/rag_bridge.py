"""Bridge between the RAG index and the agent pipeline.

The walking skeleton used three synthetic opportunities.  When
``RAG_AGENT_ENABLED=1`` the pipeline calls :func:`build_opportunities`, which
groups the retrieval hits per opportunity, turns them into the existing
:class:`Opportunity` model and runs the structured extraction step.  Matching
is a separate pipeline step (``agent/matching.py``).

Nothing here claims eligibility: criteria start as ``unclear`` and only the
matching step may change a verdict, using evidence and profile data.
"""

from __future__ import annotations

import logging
from typing import Any, Iterable

from src.rag.service import RagService
from src.rag.schema import SearchHit

from .extraction import ExtractedRequirements, extract_requirements
from .state import Criterion, Opportunity, Usage

log = logging.getLogger("agent.rag")

CRITERION_TEXT = (
    "Requisitos de elegibilidad descritos en la convocatoria "
    "(revisar las bases antes de aplicar)."
)


class RagBridgeError(RuntimeError):
    """Raised when the RAG index cannot serve the agent."""


def profile_query(profile: dict[str, Any], extra: str | None = None) -> str:
    """Build a natural-language query from the founder profile."""
    parts: list[str] = []
    description = str(profile.get("description") or "").strip()
    if description:
        parts.append(description)
    for key, label in (
        ("sector", "Sector"),
        ("stage", "Etapa"),
        ("location", "Ubicación"),
        ("budget", "Presupuesto"),
    ):
        value = str(profile.get(key) or "").strip()
        if value:
            parts.append(f"{label}: {value}")
    if extra:
        parts.append(extra.strip())
    if not parts:
        raise RagBridgeError("The founder profile is empty; nothing to search for.")
    return ". ".join(parts)


def _group_by_opportunity(
    hits: Iterable[SearchHit],
) -> list[tuple[str, list[SearchHit]]]:
    """Group chunks by opportunity, preserving retrieval order."""
    groups: dict[str, list[SearchHit]] = {}
    order: list[str] = []
    for hit in hits:
        opportunity_id = str(hit.metadata.get("opportunity_id") or hit.id)
        if opportunity_id not in groups:
            groups[opportunity_id] = []
            order.append(opportunity_id)
        groups[opportunity_id].append(hit)
    return [(opportunity_id, groups[opportunity_id]) for opportunity_id in order]


def _documents(hit: SearchHit) -> list[str]:
    raw = str(hit.metadata.get("documents") or "")
    return [part.strip() for part in raw.split(" | ") if part.strip()]


def _amount(hit: SearchHit) -> str | None:
    parts = [
        str(part)
        for part in (hit.metadata.get("amount_text"), hit.metadata.get("currency"))
        if part
    ]
    return " ".join(parts) or None


def _criteria(requirements: ExtractedRequirements) -> list[Criterion]:
    criteria: list[Criterion] = []
    for extracted in requirements.criteria:
        criteria.append(
            Criterion(
                id=extracted.id,
                text=extracted.text,
                verdict="unclear",
                evidence=extracted.evidence,
                source_url=extracted.source_url,
                category=extracted.category,
                note=(
                    f"Categoría: {extracted.category}. "
                    "Veredicto pendiente de comparar con el perfil."
                ),
            )
        )
    return criteria


def build_opportunities(
    profile: dict[str, Any],
    *,
    limit: int | None = None,
    service: RagService | None = None,
    llm_model: str | None = None,
    usage: Usage | None = None,
) -> list[Opportunity]:
    """Return real opportunities with extracted requirements.

    Parameters
    ----------
    llm_model:
        Optional LiteLLM id for structured extraction.  When empty, the
        deterministic fallback is used.  Matching is done later by the pipeline.
    usage:
        Optional :class:`agent.state.Usage` accumulator.
    """
    service = service or RagService()
    if not service.available():
        raise RagBridgeError(
            "The RAG index is empty. Run `python -m src.rag.cli ingest` first."
        )

    limit = limit or 10
    query = profile_query(profile)
    # Ask for more chunks than opportunities: several chunks of the same call
    # are useful evidence for extraction.  The agent must always produce a
    # shortlist, so it relaxes inferred filters when the strict plan is empty.
    hits = service.search(
        query, k=max(limit * 5, limit), filter_fallback=True
    )
    groups = _group_by_opportunity(hits)[:limit]
    if not groups:
        raise RagBridgeError("No active opportunities matched the profile.")

    opportunities: list[Opportunity] = []
    for opportunity_id, opportunity_hits in groups:
        meta = opportunity_hits[0].metadata
        base = Opportunity(
            id=opportunity_id,
            name=str(meta.get("title") or opportunity_hits[0].title or opportunity_id),
            organization=str(meta.get("organization") or ""),
            deadline=(
                str(meta.get("deadline")) if meta.get("deadline") else None
            ),
            amount=_amount(opportunity_hits[0]),
            url=opportunity_hits[0].url,
            last_verified=str(meta.get("indexed_at") or ""),
            criteria=[],
            required_documents=_documents(opportunity_hits[0]),
            included=True,
            is_mock=False,
        )

        requirements = extract_requirements(
            base,
            opportunity_hits,
            llm_model=llm_model,
            usage=usage,
        )
        base.criteria = _criteria(requirements)
        base.required_documents = (
            requirements.required_documents or base.required_documents
        )
        base.deadline = requirements.deadline or base.deadline
        base.amount = requirements.amount or base.amount
        base.extraction_status = (
            "ok" if requirements.method == "llm" else "fallback"
        )
        base.extraction_error = requirements.error
        base.requirements_notes = list(requirements.notes)
        opportunities.append(base)

    log.info(
        "RAG returned %s opportunities with %s extracted criteria",
        len(opportunities),
        sum(len(item.criteria) for item in opportunities),
    )
    return opportunities


def answer_for_profile(
    profile: dict[str, Any],
    *,
    limit: int | None = None,
    service: RagService | None = None,
) -> str:
    """Return a grounded answer describing the calls that fit the profile."""
    service = service or RagService()
    if not service.available():
        raise RagBridgeError(
            "The RAG index is empty. Run `python -m src.rag.cli ingest` first."
        )
    question = (
        "¿Qué convocatorias de financiación encajan con este perfil y qué "
        f"plazos, importes y requisitos indican? Perfil: {profile_query(profile)}"
    )
    return service.ask(
        question, k=limit or 5, filter_fallback=True
    ).answer
