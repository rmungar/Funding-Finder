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
import re
import unicodedata
from typing import Any, Iterable

from src.rag import config as rag_config
from src.rag.filters import QueryFilters
from src.rag.service import RagService
from src.rag.schema import SearchHit

from .extraction import ExtractedRequirements, extract_requirements
from .state import Criterion, Opportunity, Usage

log = logging.getLogger("agent.rag")

CRITERION_TEXT = (
    "Requisitos de elegibilidad descritos en la convocatoria "
    "(revisar las bases antes de aplicar)."
)

DIRECT_AWARD_REASON = (
    "Subvención nominativa o concesión directa a un beneficiario concreto; "
    "no es una convocatoria abierta."
)
INSUFFICIENT_REQUIREMENTS_REASON = (
    "No se han podido extraer requisitos verificables."
)


class RagBridgeError(RuntimeError):
    """Raised when the RAG index cannot serve the agent."""


def _fold(text: str) -> str:
    normalized = unicodedata.normalize("NFKD", str(text or "").lower())
    return "".join(char for char in normalized if not unicodedata.combining(char))


# Direct awards --------------------------------------------------------------

_AWARD_PHRASES = re.compile(
    r"\b(concedida\s+al?|a\s+favor\s+de)\b\s+(.{0,120})",
    re.IGNORECASE,
)
_ORG_WORDS = re.compile(
    r"\b(s\.?\s?l\.?|s\.?\s?a\.?|sociedad|fundaci[oó]n|universidad|"
    r"universitat|ayuntamiento|asociaci[oó]n|cooperativa|instituto|"
    r"centro\s+tecnol[oó]gico|consorcio|patronato|c[aá]mara)\b",
    re.IGNORECASE,
)
_STOPWORDS = {
    "el", "la", "los", "las", "un", "una", "unos", "unas", "de", "del",
    "para", "por", "con", "sin", "y", "o", "en", "al", "a", "proyectos",
    "programas", "ayudas", "subvenciones", "convocatoria", "convocatorias",
}


def _has_named_entity(text: str) -> bool:
    """Whether ``text`` names a concrete organisation (not a generic call)."""
    value = str(text or "").strip()
    if not value:
        return False
    if re.match(r"[\"'«‘“]", value):
        return True
    if _ORG_WORDS.search(value):
        return True
    return False


def _looks_like_beneficiary(text: str) -> bool:
    """Named entity after "concedida a" / "a favor de" (proper noun accepted)."""
    value = str(text or "").strip()
    if not value:
        return False
    if _has_named_entity(value):
        return True
    # A capitalised word that is not an all-caps title token ("PRÉSTAMOS").
    for token in re.findall(r"\b[A-ZÁÉÍÓÚÑ][a-záéíóúñ]{2,}\b", value):
        if _fold(token) not in _STOPWORDS:
            return True
    return False


def is_direct_award(metadata: dict[str, Any]) -> bool:
    """Return ``True`` for nominal grants / direct awards to one beneficiary.

    Three independent signals are checked:

    * the title contains ``nominativa`` (with or without accents);
    * the title contains ``concedida a/al`` or ``a favor de`` followed by a
      named entity;
    * the normalized type is a direct award *and* the title names a concrete
      beneficiary.
    """
    title = str(metadata.get("title") or "")
    folded_title = _fold(title)
    if "nominativa" in folded_title:
        return True

    match = _AWARD_PHRASES.search(title)
    if match and _looks_like_beneficiary(match.group(2)):
        return True

    award_type = _fold(
        str(metadata.get("opportunity_type_norm") or metadata.get("opportunity_type") or "")
    )
    if "concesion directa" in award_type and _has_named_entity(title):
        return True
    return False


def profile_query(profile: dict[str, Any], extra: str | None = None) -> str:
    """Build a natural-language query from the founder profile."""
    parts: list[str] = []
    description = str(profile.get("description") or "").strip()
    if description:
        parts.append(description)
    for key, label in (
        ("sector", "Sector"),
        ("beneficiary", "Beneficiario"),
        ("type", "Tipo"),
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


def _search_with_plan(
    service: Any,
    query: str,
    *,
    k: int,
    filter_fallback: bool,
    keep_sector: bool,
    allow_unrelated_sectors: bool,
    auto_filter: bool | None = None,
) -> tuple[list[SearchHit], QueryFilters]:
    """Call ``search_with_filters`` when available, keeping fakes compatible."""
    kwargs: dict[str, Any] = {
        "k": k,
        "auto_filter": auto_filter,
        "filter_fallback": filter_fallback,
        "keep_sector": keep_sector,
        "allow_unrelated_sectors": allow_unrelated_sectors,
    }
    search_with_filters = getattr(service, "search_with_filters", None)
    if callable(search_with_filters):
        return search_with_filters(query, **kwargs)
    hits = service.search(
        query,
        k=k,
        auto_filter=auto_filter,
        filter_fallback=filter_fallback,
    )
    return hits, QueryFilters()


def build_opportunities(
    profile: dict[str, Any],
    *,
    limit: int | None = None,
    service: RagService | None = None,
    llm_model: str | None = None,
    usage: Usage | None = None,
    include_direct_awards: bool | None = None,
    min_criteria: int | None = None,
    keep_sector: bool = True,
    allow_unrelated_sectors: bool | None = None,
    excluded_direct_awards: list[dict[str, Any]] | None = None,
) -> list[Opportunity]:
    """Return real opportunities with extracted requirements.

    Parameters
    ----------
    llm_model:
        Optional LiteLLM id for structured extraction.  When empty, the
        deterministic fallback is used.  Matching is done later by the pipeline.
    usage:
        Optional :class:`agent.state.Usage` accumulator.
    include_direct_awards:
        Include nominal grants/direct awards (default ``False``).
    min_criteria:
        Minimum number of extracted criteria to mark an opportunity included.
    excluded_direct_awards:
        Optional mutable list filled with ``{id, title, reason}`` for the
        report.  Keeping it as a parameter preserves the public return type.
    """
    service = service or RagService()
    if not service.available():
        raise RagBridgeError(
            "The RAG index is empty. Run `python -m src.rag.cli ingest` first."
        )

    limit = limit or 10
    include_awards = (
        rag_config.agent_include_direct_awards()
        if include_direct_awards is None
        else include_direct_awards
    )
    min_required = (
        rag_config.agent_min_criteria()
        if min_criteria is None
        else max(0, int(min_criteria))
    )
    allow_sector = (
        rag_config.agent_allow_relaxed_sector()
        if allow_unrelated_sectors is None
        else allow_unrelated_sectors
    )
    excluded_direct_awards = (
        [] if excluded_direct_awards is None else excluded_direct_awards
    )

    query = profile_query(profile)
    # Ask for more chunks than opportunities: several chunks of the same call
    # are useful evidence for extraction.  Sector/beneficiary is the last
    # restriction and is only dropped when explicitly allowed.
    hits, plan = _search_with_plan(
        service,
        query,
        k=max(limit * 5, limit),
        filter_fallback=True,
        keep_sector=keep_sector,
        allow_unrelated_sectors=allow_sector,
    )

    # If even the relaxed plan is empty, return the closest calls by similarity
    # but mark them explicitly as low confidence (never silently).
    if not hits:
        hits, plan = _search_with_plan(
            service,
            query,
            k=max(limit * 5, limit),
            filter_fallback=False,
            keep_sector=True,
            allow_unrelated_sectors=False,
            auto_filter=False,
        )
        if hits and "sectores/beneficiarios" not in plan.relaxed:
            plan.relaxed = [*plan.relaxed, "sectores/beneficiarios"]

    groups = _group_by_opportunity(hits)
    if not groups:
        raise RagBridgeError("No active opportunities matched the profile.")

    # Remove direct awards BEFORE applying the limit, so the shortlist still
    # contains open calls.
    applicable: list[tuple[str, list[SearchHit]]] = []
    for opportunity_id, opportunity_hits in groups:
        meta = opportunity_hits[0].metadata
        if not include_awards and is_direct_award(meta):
            excluded_direct_awards.append(
                {
                    "id": opportunity_id,
                    "title": str(
                        meta.get("title") or opportunity_hits[0].title or opportunity_id
                    ),
                    "reason": DIRECT_AWARD_REASON,
                }
            )
            continue
        applicable.append((opportunity_id, opportunity_hits))

    if not applicable:
        log.info(
            "All %s retrieved opportunities were direct awards; nothing to show.",
            len(groups),
        )
        return []

    groups = applicable
    low_confidence = "sectores/beneficiarios" in plan.relaxed
    relaxed_filters = list(plan.relaxed)

    opportunities: list[Opportunity] = []
    for order, (opportunity_id, opportunity_hits) in enumerate(groups):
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
            included=False,
            is_mock=False,
            relaxed_filters=list(relaxed_filters),
            low_confidence=low_confidence,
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
        base.included = len(base.criteria) >= min_required
        if not base.included:
            base.exclusion_reason = (
                INSUFFICIENT_REQUIREMENTS_REASON
                if not base.criteria
                else (
                    f"Se han extraído {len(base.criteria)} criterio(s), por "
                    f"debajo del mínimo de {min_required}."
                )
            )
        opportunities.append(base)
        # ``order`` keeps retrieval priority as the final tie-breaker.
        base.model_extra["_retrieval_order"] = order  # type: ignore[index]

    # Best fit first: opportunities with criteria, then more criteria, then
    # the original retrieval order.
    opportunities.sort(
        key=lambda item: (
            0 if item.included else 1,
            -len(item.criteria),
            int((item.model_extra or {}).get("_retrieval_order", 0)),
        )
    )
    for item in opportunities:
        if item.model_extra:
            item.model_extra.pop("_retrieval_order", None)

    log.info(
        "RAG returned %s opportunities (%s included) with %s extracted criteria; "
        "%s direct award(s) excluded",
        len(opportunities),
        sum(1 for item in opportunities if item.included),
        sum(len(item.criteria) for item in opportunities),
        len(excluded_direct_awards),
    )
    return opportunities[:limit]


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
        question,
        k=limit or 5,
        filter_fallback=True,
        keep_sector=True,
        allow_unrelated_sectors=rag_config.agent_allow_relaxed_sector(),
    ).answer
