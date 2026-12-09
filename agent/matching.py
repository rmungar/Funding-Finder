"""Compare extracted requirements with the founder profile.

The matcher is deliberately conservative:

* ``met`` needs an explicit profile value that satisfies the criterion;
* ``not_met`` needs an explicit contradiction;
* everything else is ``unclear``.

It works with or without an LLM.  Without ``RAG_LLM_MODEL`` it uses the
deterministic rules below; with a model it validates the JSON and then applies
the same safety guards (a ``met`` without evidence or profile support is
downgraded to ``unclear``).
"""

from __future__ import annotations

import json
import logging
import re
import unicodedata
from typing import Any

from pydantic import BaseModel, Field

from src.rag import config as rag_config
from src.rag.cache import JsonFileCache, stable_key

from .extraction import (
    ExtractedCriterion,
    ExtractedRequirements,
    is_atomic_criterion,
    is_metadata_blob,
)
from .llm import LLMError, call_model_json
from .prompts import MATCHING_INSTRUCTIONS, MATCHING_SYSTEM_PROMPT
from .state import Usage, Verdict

log = logging.getLogger("agent.matching")

# Bump when the matching prompt or the deterministic rules change.
MATCHING_CACHE_VERSION = 2


class CriterionMatch(BaseModel):
    """One verdict plus the reason and the evidence it relies on."""

    criterion_id: str
    verdict: Verdict = "unclear"
    reason: str = ""
    evidence: str | None = None
    confidence: float = 0.0
    cached: bool = Field(default=False, exclude=True)


class _MatchingPayload(BaseModel):
    matches: list[CriterionMatch] = Field(default_factory=list)


# Helpers --------------------------------------------------------------------


def _fold(text: str) -> str:
    normalized = unicodedata.normalize("NFKD", str(text or "").lower())
    return "".join(char for char in normalized if not unicodedata.combining(char))


def _profile_text(profile: dict[str, Any]) -> str:
    parts: list[str] = []
    for key, value in profile.items():
        if value is None or value == "":
            continue
        if isinstance(value, (list, tuple, set)):
            value = ", ".join(str(item) for item in value)
        elif isinstance(value, dict):
            value = json.dumps(value, ensure_ascii=False)
        parts.append(f"{key}: {value}")
    return _fold(". ".join(parts))


_MIXED_CRITERION_REASON = (
    "El criterio mezcla varios campos; revísalo en las bases."
)


def _mix_reason(text: str) -> str | None:
    """Return why ``text`` is not a single criterion, or ``None``.

    Shared by the deterministic and the LLM paths: a metadata dump (or a
    criterion with several clauses) can never produce ``met``/``not_met``.
    """
    if is_metadata_blob(text) or not is_atomic_criterion(text):
        return _MIXED_CRITERION_REASON
    return None


def _get(profile: dict[str, Any], *names: str) -> Any:
    for name in names:
        if name in profile and profile[name] not in (None, ""):
            return profile[name]
    return None


def _to_number(value: Any) -> float | None:
    """Parse ``150000``, ``150.000``, ``150,000``, ``1.5M`` or ``2 millones``."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = _fold(str(value))
    match = re.search(r"(\d[\d.,]*)\s*(millones?|mil|m|k)?", text)
    if not match:
        return None
    raw = match.group(1)
    multiplier = 1.0
    suffix = match.group(2) or ""
    if suffix.startswith("millon") or suffix == "m":
        multiplier = 1_000_000
    elif suffix in {"mil", "k"}:
        multiplier = 1_000

    if "." in raw and "," in raw:
        if raw.rfind(",") > raw.rfind("."):
            raw = raw.replace(".", "").replace(",", ".")
        else:
            raw = raw.replace(",", "")
    elif "," in raw:
        # "150,000" is thousands in the dataset; "1,5" is a decimal.
        tail = raw.split(",")[-1]
        raw = raw.replace(",", "") if len(tail) == 3 else raw.replace(",", ".")
    elif "." in raw:
        tail = raw.split(".")[-1]
        if len(tail) == 3 and raw.count(".") >= 1:
            raw = raw.replace(".", "")
    try:
        return float(raw) * multiplier
    except ValueError:
        return None


_COUNTRY_HINTS = {
    "espana": ("espana", "spain", "valencia", "madrid", "barcelona", "sevilla", "bilbao", "malaga", "zaragoza"),
    "spain": ("espana", "spain", "valencia", "madrid", "barcelona", "sevilla", "bilbao", "malaga", "zaragoza"),
    "francia": ("francia", "france", "paris", "lyon", "marseille"),
    "france": ("francia", "france", "paris", "lyon", "marseille"),
    "alemania": ("alemania", "germany", "berlin", "munich"),
    "germany": ("alemania", "germany", "berlin", "munich"),
    "italia": ("italia", "italy", "roma", "milan"),
    "portugal": ("portugal", "lisboa", "lisbon", "oporto", "porto"),
}

_EU_HINTS = (
    "espana", "spain", "france", "francia", "germany", "alemania", "italy",
    "italia", "portugal", "netherlands", "belgium", "ireland", "poland",
    "sweden", "denmark", "finland", "austria", "greece", "czech", "romania",
    "hungary", "bulgaria", "croatia", "slovakia", "slovenia", "estonia",
    "latvia", "lithuania", "luxembourg", "malta", "cyprus", "eu", "europe",
    "europa", "valencia", "madrid", "barcelona",
)

_STAGE_TERMS = {
    "idea": ("idea", "ideacion"),
    "pre-seed": ("pre-seed", "preseed", "pre seed", "pre semilla"),
    "seed": ("seed", "semilla"),
    "serie a": ("serie a", "series a"),
    "growth": ("crecimiento", "growth", "escalado"),
}

_SECTOR_TERMS = (
    "inteligencia artificial", "ia", "civic tech", "tecnologia", "digital",
    "software", "agro", "agricultura", "turismo", "salud", "educacion",
    "energia", "industria", "fintech", "biotecnologia", "logistica",
)


_LOCATION_INTENT = re.compile(
    r"ubicad|domicili|resid|ambito\s+geografico|territorio|municipio|"
    r"provincia|comunidad\s+(?:autonoma|de)|region|geografic|"
    r"established\s+in|located\s+in|based\s+in|situad|radicad|establecid|"
    r"debe\s+estar\s+en|deben\s+estar\s+en|"
    r"dirigid[oa]s?\s+a",
    re.IGNORECASE,
)


def _location_verdict(criterion: str, profile: dict[str, Any]) -> tuple[Verdict, str] | None:
    folded = _fold(criterion)
    if not _LOCATION_INTENT.search(folded):
        return None
    location = _fold(str(_get(profile, "location", "ubicacion", "city", "country") or ""))
    if not location:
        return None

    if "valencia" in folded:
        if "valencia" in location:
            return "met", "El perfil indica Valencia, que coincide con el ámbito del criterio."
        return "not_met", "El perfil no está en Valencia, que es el ámbito explícito del criterio."

    for country, hints in _COUNTRY_HINTS.items():
        if country in folded:
            if any(hint in location for hint in hints):
                return "met", f"El perfil está en {country}, como pide el criterio."
            return "not_met", f"El perfil no parece estar en {country}, que es el ámbito del criterio."

    if re.search(r"\b(ue|eu|europa|europe|union europea|member state)\b", folded):
        if any(hint in location for hint in _EU_HINTS):
            return "met", "El perfil está en un país del entorno UE, como pide el criterio."
        return "not_met", "El perfil no parece estar en la UE, que es el ámbito del criterio."

    return None


def _stage_verdict(criterion: str, profile: dict[str, Any]) -> tuple[Verdict, str] | None:
    folded = _fold(criterion)
    stage = _fold(str(_get(profile, "stage", "etapa", "phase") or ""))
    requested: set[str] = set()
    for name, terms in _STAGE_TERMS.items():
        if any(term in folded for term in terms):
            requested.add(name)
    if not requested:
        return None
    if not stage:
        return "unclear", "El perfil no indica la etapa de la startup."
    for name, terms in _STAGE_TERMS.items():
        if name in requested and any(term in stage for term in terms):
            return "met", f"La etapa del perfil ('{stage}') coincide con la etapa pedida."
    # "startup"/"pyme" are not stage constraints, so only flag a contradiction
    # when both sides name a concrete stage.
    if stage in {"idea", "pre-seed", "seed", "serie a", "growth"}:
        return "not_met", f"La etapa del perfil ('{stage}') no coincide con la etapa pedida."
    return "unclear", "No se puede confirmar la etapa con los datos del perfil."


def _term_in(term: str, text: str) -> bool:
    """Match a sector term, using word boundaries for very short terms."""
    if term in {"ia", "ai"}:
        return bool(re.search(rf"\b{re.escape(term)}\b", text))
    return term in text


def _sector_verdict(criterion: str, profile: dict[str, Any]) -> tuple[Verdict, str] | None:
    folded = _fold(criterion)
    haystack = _profile_text(profile)
    mentioned = [term for term in _SECTOR_TERMS if _term_in(term, folded)]
    if not mentioned:
        return None
    if not haystack.strip():
        return "unclear", "El perfil no describe el sector o la actividad."
    for term in mentioned:
        if _term_in(term, haystack):
            return "met", f"El perfil menciona '{term}', que aparece en el criterio."
    return "unclear", "El perfil no menciona el sector del criterio; conviene revisarlo."


def _financial_limit(folded: str) -> float | None:
    """Return the first real money amount, ignoring years and article numbers."""
    pattern = re.compile(
        r"(\d[\d.,]*)\s*(millones?|million|mil|m|k)?\s*"
        r"(€|eur|euros?|million|millones?)?",
        re.IGNORECASE,
    )
    for match in pattern.finditer(folded):
        raw, multiplier, currency = match.groups()
        if not (multiplier or currency or "." in raw or "," in raw):
            continue
        value = _to_number(match.group(0))
        if value is not None and value >= 100:
            return value
    return None


def _financial_verdict(criterion: str, profile: dict[str, Any]) -> tuple[Verdict, str] | None:
    folded = _fold(criterion)
    if not re.search(r"facturacion|ingresos|volumen de negocio|turnover|revenue|presupuesto|importe|coste|gasto", folded):
        return None
    limit = _financial_limit(folded)
    if limit is None:
        return None

    if re.search(r"facturacion|ingresos|volumen de negocio|turnover|revenue", folded):
        profile_value = _to_number(
            _get(profile, "revenue", "turnover", "facturacion", "ingresos", "annual_revenue")
        )
        label = "facturación/ingresos"
    else:
        profile_value = _to_number(
            _get(profile, "budget", "presupuesto", "funding_request", "amount")
        )
        label = "presupuesto"

    if profile_value is None:
        return "unclear", f"El perfil no incluye {label}; no se puede comparar el importe."

    maximum = bool(re.search(r"inferior|menor|maxim|hasta|no super|por debajo|below|less than|under", folded))
    minimum = bool(re.search(r"superior|mayor|minim|al menos|a partir de|above|more than", folded))
    if maximum:
        if profile_value <= limit:
            return "met", f"El {label} del perfil ({profile_value:,.0f}) no supera el límite ({limit:,.0f})."
        return "not_met", f"El {label} del perfil ({profile_value:,.0f}) supera el límite ({limit:,.0f})."
    if minimum:
        if profile_value >= limit:
            return "met", f"El {label} del perfil ({profile_value:,.0f}) alcanza el mínimo ({limit:,.0f})."
        return "not_met", f"El {label} del perfil ({profile_value:,.0f}) no alcanza el mínimo ({limit:,.0f})."
    return "unclear", "El criterio menciona un importe sin una condición clara de máximo o mínimo."


def _founders_verdict(criterion: str, profile: dict[str, Any]) -> tuple[Verdict, str] | None:
    folded = _fold(criterion)
    match = re.search(
        r"(?:al menos\s+)?(dos|tres|cuatro|cinco|\d+)\s+"
        r"(?:fundador|socio|miembro|persona)",
        folded,
    )
    if not match:
        return None
    words = {"dos": 2, "tres": 3, "cuatro": 4, "cinco": 5}
    required = words.get(match.group(1), None)
    if required is None:
        try:
            required = int(match.group(1))
        except ValueError:
            return None
    value = _to_number(
        _get(profile, "founders", "team_size", "num_founders", "socios", "equipo")
    )
    if value is None:
        return "unclear", "El perfil no indica el número de fundadores o personas del equipo."
    if value >= required:
        return "met", f"El perfil indica {value:.0f} fundador(es)/persona(s), suficiente para el mínimo de {required}."
    return "not_met", f"El perfil indica {value:.0f} fundador(es)/persona(s), por debajo del mínimo de {required}."


def _legal_verdict(criterion: str, profile: dict[str, Any]) -> tuple[Verdict, str] | None:
    folded = _fold(criterion)
    legal = _fold(str(_get(profile, "legal_form", "company_type", "forma_juridica") or ""))
    if not legal:
        return None
    if re.search(r"sin animo de lucro|asociacion|fundacion", folded):
        if re.search(r"sin animo de lucro|asociacion|fundacion", legal):
            return "met", "La forma jurídica del perfil coincide con la exigida."
        return "not_met", "La forma jurídica del perfil no es una entidad sin ánimo de lucro."
    if re.search(r"\bsociedad\b|mercantil", folded):
        if re.search(r"autonom|persona fisica", legal):
            return "not_met", "El perfil es autónomo/persona física y el criterio exige una sociedad."
        if re.search(r"sociedad|s\.?l\.?|s\.?a\.?", legal):
            return "met", "El perfil es una sociedad, como exige el criterio."
    if "pyme" in folded:
        if "pyme" in legal:
            return "met", "El perfil se identifica como pyme."
        if legal:
            return "unclear", "El perfil no confirma de forma explícita que sea una pyme."
    return None


def _public_funding_verdict(criterion: str, profile: dict[str, Any]) -> tuple[Verdict, str] | None:
    folded = _fold(criterion)
    if not re.search(r"no (?:haya |haber )?(?:recibido|obtenido).*(?:public|subvencion|ayuda)|"
                     r"no.*financiacion publica|primera vez.*ayuda", folded):
        return None
    value = _get(profile, "previous_public_funding", "public_funding", "financiacion_publica")
    if value is None:
        return "unclear", "El perfil no indica si se ha recibido financiación pública antes."
    if isinstance(value, str):
        folded_value = _fold(value)
        received = folded_value in {"si", "sí", "true", "yes", "1"}
        not_received = folded_value in {"no", "false", "0"}
    else:
        received = bool(value)
        not_received = not received
    if not_received:
        return "met", "El perfil indica que no se ha recibido financiación pública previa."
    if received:
        return "not_met", "El perfil indica financiación pública previa y el criterio la excluye."
    return "unclear", "No se puede confirmar el historial de financiación pública."


def _trl_verdict(criterion: str, profile: dict[str, Any]) -> tuple[Verdict, str] | None:
    folded = _fold(criterion)
    match = re.search(r"trl\s*(\d+)", folded)
    if not match:
        return None
    required = int(match.group(1))
    value = _to_number(_get(profile, "trl", "technology_readiness_level"))
    if value is None:
        return "unclear", "El perfil no indica el nivel de madurez tecnológica (TRL)."
    if value >= required:
        return "met", f"El perfil indica TRL {value:.0f}, que alcanza el TRL {required}."
    return "not_met", f"El perfil indica TRL {value:.0f}, por debajo del TRL {required}."


_RULES = (
    _location_verdict,
    _stage_verdict,
    _financial_verdict,
    _founders_verdict,
    _legal_verdict,
    _public_funding_verdict,
    _trl_verdict,
    _sector_verdict,
)


def deterministic_match(
    profile: dict[str, Any],
    criterion: ExtractedCriterion,
) -> CriterionMatch:
    """Apply the conservative rules to one criterion."""
    mixed = _mix_reason(criterion.text)
    if mixed:
        return CriterionMatch(
            criterion_id=criterion.id,
            verdict="unclear",
            reason=mixed,
            evidence=criterion.evidence,
            confidence=0.2,
        )
    for rule in _RULES:
        result = rule(criterion.text, profile)
        if result is not None:
            verdict, reason = result
            return CriterionMatch(
                criterion_id=criterion.id,
                verdict=verdict,
                reason=reason,
                evidence=criterion.evidence,
                confidence=0.6 if verdict in {"met", "not_met"} else 0.4,
            )

    if not criterion.required:
        return CriterionMatch(
            criterion_id=criterion.id,
            verdict="unclear",
            reason="Criterio opcional o recomendado; el perfil no permite confirmarlo.",
            evidence=criterion.evidence,
            confidence=0.3,
        )
    return CriterionMatch(
        criterion_id=criterion.id,
        verdict="unclear",
        reason=(
            "El perfil no contiene un dato explícito para este criterio; "
            "a confirmar con las bases."
        ),
        evidence=criterion.evidence,
        confidence=0.2,
    )


# LLM matching ---------------------------------------------------------------


def _llm_match(
    profile: dict[str, Any],
    requirements: ExtractedRequirements,
    *,
    llm_model: str,
    usage: Usage | None,
) -> list[CriterionMatch]:
    criteria = [criterion.model_dump(mode="json") for criterion in requirements.criteria]
    prompt = (
        f"{MATCHING_INSTRUCTIONS}\n\n"
        f"PERFIL:\n{json.dumps(profile, ensure_ascii=False, indent=2, default=str)}\n\n"
        f"CRITERIOS:\n{json.dumps(criteria, ensure_ascii=False, indent=2)}"
    )
    payload = call_model_json(
        prompt,
        system=MATCHING_SYSTEM_PROMPT,
        response_model=_MatchingPayload,
        model=llm_model,
        usage=usage,
    )
    parsed = _MatchingPayload.model_validate(payload)
    return _guard_llm_matches(profile, requirements, parsed.matches)


def _guard_llm_matches(
    profile: dict[str, Any],
    requirements: ExtractedRequirements,
    matches: list[CriterionMatch],
) -> list[CriterionMatch]:
    """Keep the model honest: no unsupported ``met`` or empty criteria."""
    by_id = {criterion.id: criterion for criterion in requirements.criteria}
    result: list[CriterionMatch] = []
    seen: set[str] = set()
    has_profile = any(
        value not in (None, "", [], {}) for value in profile.values()
    )
    for match in matches:
        criterion = by_id.get(match.criterion_id)
        if criterion is None or match.criterion_id in seen:
            continue
        seen.add(match.criterion_id)
        verdict: Verdict = match.verdict
        reason = match.reason.strip()
        evidence = match.evidence or criterion.evidence
        mixed = _mix_reason(criterion.text)
        if mixed:
            result.append(
                CriterionMatch(
                    criterion_id=match.criterion_id,
                    verdict="unclear",
                    reason=mixed,
                    evidence=evidence,
                    confidence=0.2,
                )
            )
            continue
        if verdict == "met" and (not has_profile or not evidence or not reason):
            verdict = "unclear"
            reason = (
                "El modelo no aportó evidencia suficiente; se marca como no "
                "concluyente."
            )
        if verdict == "not_met" and not reason:
            verdict = "unclear"
            reason = "No hay una contradicción explícita verificable."
        result.append(
            CriterionMatch(
                criterion_id=match.criterion_id,
                verdict=verdict,
                reason=reason or "Sin explicación del modelo; a confirmar con las bases.",
                evidence=evidence,
                confidence=max(0.0, min(1.0, float(match.confidence))),
            )
        )
    # The model may omit criteria; never drop one silently.
    for criterion in requirements.criteria:
        if criterion.id in seen:
            continue
        result.append(deterministic_match(profile, criterion))
    return result


# Cache ----------------------------------------------------------------------


def _cache_key(
    profile: dict[str, Any],
    requirements: ExtractedRequirements,
    llm_model: str | None,
) -> str:
    return stable_key(
        "matching",
        MATCHING_CACHE_VERSION,
        llm_model or "deterministic",
        profile,
        requirements.model_dump(mode="json"),
    )


def _load_cached(
    cache: JsonFileCache | None,
    key: str,
    usage: Usage | None,
) -> list[CriterionMatch] | None:
    if cache is None:
        return None
    payload = cache.get(key)
    if not isinstance(payload, list):
        return None
    try:
        matches = [CriterionMatch.model_validate(item) for item in payload]
    except (TypeError, ValueError) as exc:
        log.warning("Ignoring invalid matching cache entry: %s", exc)
        return None
    for match in matches:
        match.cached = True
    if usage is not None:
        usage.cache_hits += 1
    return matches


def _store_cached(
    cache: JsonFileCache | None,
    key: str,
    matches: list[CriterionMatch],
) -> None:
    if cache is None:
        return
    cache.set(key, [match.model_dump(mode="json") for match in matches])


# Batch matching -------------------------------------------------------------


def _batch_id(opportunity_id: str, criterion_id: str) -> str:
    return f"{opportunity_id}::{criterion_id}"


def _split_batch_id(value: str) -> tuple[str, str]:
    opportunity_id, _, criterion_id = value.partition("::")
    if not criterion_id:
        return "", value
    return opportunity_id, criterion_id


def _llm_match_batch(
    profile: dict[str, Any],
    requirements_by_opportunity: dict[str, ExtractedRequirements],
    *,
    llm_model: str,
    usage: Usage | None,
) -> dict[str, list[CriterionMatch]]:
    """Match many opportunities in one request, using prefixed criterion ids.

    Criterion ids restart at ``c1`` for every opportunity, so the prompt uses
    ``<opportunity_id>::<criterion_id>`` and the answer is split back.
    """
    criteria: list[dict[str, Any]] = []
    for opportunity_id, requirements in requirements_by_opportunity.items():
        for criterion in requirements.criteria:
            item = criterion.model_dump(mode="json")
            item["criterion_id"] = _batch_id(opportunity_id, criterion.id)
            item.pop("id", None)
            criteria.append(item)

    prompt = (
        f"{MATCHING_INSTRUCTIONS}\n\n"
        "Cada criterio trae un ``criterion_id`` compuesto "
        "``<opportunity_id>::<criterion_id>``. Devuelve ese mismo valor en "
        "``criterion_id``.\n\n"
        f"PERFIL:\n{json.dumps(profile, ensure_ascii=False, indent=2, default=str)}\n\n"
        f"CRITERIOS:\n{json.dumps(criteria, ensure_ascii=False, indent=2)}"
    )
    payload = call_model_json(
        prompt,
        system=MATCHING_SYSTEM_PROMPT,
        response_model=_MatchingPayload,
        model=llm_model,
        usage=usage,
    )
    parsed = _MatchingPayload.model_validate(payload)

    grouped: dict[str, list[CriterionMatch]] = {
        opportunity_id: [] for opportunity_id in requirements_by_opportunity
    }
    for match in parsed.matches:
        opportunity_id, criterion_id = _split_batch_id(match.criterion_id)
        if opportunity_id not in grouped:
            continue
        grouped[opportunity_id].append(
            match.model_copy(update={"criterion_id": criterion_id})
        )

    # Apply the same guardrails as the single-opportunity path: a missing
    # criterion is filled deterministically and an unsupported ``met`` is
    # downgraded to ``unclear``.
    return {
        opportunity_id: _guard_llm_matches(
            profile, requirements, grouped[opportunity_id]
        )
        for opportunity_id, requirements in requirements_by_opportunity.items()
    }


def _chunk_batch(
    requirements: dict[str, ExtractedRequirements],
    max_criteria: int,
) -> list[dict[str, ExtractedRequirements]]:
    """Split a batch so one prompt never exceeds ``max_criteria`` criteria."""
    chunks: list[dict[str, ExtractedRequirements]] = []
    current: dict[str, ExtractedRequirements] = {}
    current_size = 0
    for opportunity_id, requirement in requirements.items():
        size = len(requirement.criteria)
        if current and current_size + size > max_criteria:
            chunks.append(current)
            current = {}
            current_size = 0
        current[opportunity_id] = requirement
        current_size += size
    if current:
        chunks.append(current)
    return chunks


# Public API -----------------------------------------------------------------


def match_criteria(
    profile: dict[str, Any],
    requirements: ExtractedRequirements,
    *,
    llm_model: str | None = None,
    usage: Usage | None = None,
    use_cache: bool | None = None,
) -> list[CriterionMatch]:
    """Return one :class:`CriterionMatch` per extracted criterion.

    Successful results are cached by profile + requirements + model.  A failed
    LLM call falls back to deterministic rules and is deliberately not cached,
    so the next run can retry the provider.
    """
    if not requirements.criteria:
        return []

    enabled = rag_config.cache_enabled() if use_cache is None else use_cache
    cache = JsonFileCache("agent_matching", enabled=enabled) if enabled else None
    key = _cache_key(profile, requirements, llm_model)

    cached = _load_cached(cache, key, usage)
    if cached is not None:
        log.info("Matching cache hit (%s criteria)", len(cached))
        return cached

    if llm_model:
        try:
            matches = _llm_match(
                profile, requirements, llm_model=llm_model, usage=usage
            )
            log.info("LLM matched %s criteria", len(matches))
            _store_cached(cache, key, matches)
            return matches
        except (LLMError, ValueError, TypeError) as exc:
            log.warning(
                "LLM matching failed (%s); using deterministic matching", exc
            )
            return [
                deterministic_match(profile, criterion)
                for criterion in requirements.criteria
            ]

    matches = [
        deterministic_match(profile, criterion)
        for criterion in requirements.criteria
    ]
    _store_cached(cache, key, matches)
    return matches


def match_many(
    profile: dict[str, Any],
    requirements_by_opportunity: dict[str, ExtractedRequirements],
    *,
    llm_model: str | None = None,
    usage: Usage | None = None,
    use_cache: bool | None = None,
    batch: bool | None = None,
) -> dict[str, list[CriterionMatch]]:
    """Match several opportunities, optionally in a single LLM request.

    Cache hits are resolved per opportunity first, so a warm cache costs zero
    requests even when the shortlist changes.  Only the remaining opportunities
    are sent to the model, split by
    ``RAG_AGENT_MATCHING_BATCH_MAX_CRITERIA`` to respect the context window.
    """
    enabled = rag_config.cache_enabled() if use_cache is None else use_cache
    use_batch = rag_config.agent_batch_matching() if batch is None else batch
    cache = JsonFileCache("agent_matching", enabled=enabled) if enabled else None

    results: dict[str, list[CriterionMatch]] = {}
    pending: dict[str, ExtractedRequirements] = {}
    for opportunity_id, requirements in requirements_by_opportunity.items():
        if not requirements.criteria:
            results[opportunity_id] = []
            continue
        key = _cache_key(profile, requirements, llm_model)
        cached = _load_cached(cache, key, usage)
        if cached is not None:
            results[opportunity_id] = cached
        else:
            pending[opportunity_id] = requirements

    if not pending:
        return results

    if not llm_model or not use_batch:
        for opportunity_id, requirements in pending.items():
            results[opportunity_id] = match_criteria(
                profile,
                requirements,
                llm_model=llm_model,
                usage=usage,
                use_cache=enabled,
            )
        return results

    for chunk in _chunk_batch(
        pending, rag_config.agent_matching_batch_max_criteria()
    ):
        try:
            matched = _llm_match_batch(
                profile, chunk, llm_model=llm_model, usage=usage
            )
        except (LLMError, ValueError, TypeError) as exc:
            log.warning(
                "Batch LLM matching failed (%s); using deterministic matching",
                exc,
            )
            matched = {
                opportunity_id: [
                    deterministic_match(profile, criterion)
                    for criterion in requirements.criteria
                ]
                for opportunity_id, requirements in chunk.items()
            }
            # Deliberately not cached: the retry may succeed next run.
            results.update(matched)
            continue

        for opportunity_id, matches in matched.items():
            results[opportunity_id] = matches
            _store_cached(
                cache,
                _cache_key(profile, chunk[opportunity_id], llm_model),
                matches,
            )

    return results
