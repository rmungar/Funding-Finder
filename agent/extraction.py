"""Structured extraction of eligibility requirements from retrieved chunks.

The RAG index stores the *text* of each call, not a structured eligibility
table.  This module turns that text into :class:`ExtractedRequirements` using
either:

* the configured LLM (JSON validated with Pydantic, one repair retry), or
* a conservative deterministic fallback based on regexes and eligibility
  phrases.

The fallback never invents a requirement: when the text does not contain a
clear eligibility sentence it returns an empty list and the matching step marks
everything ``unclear``.
"""

from __future__ import annotations

import logging
import re
import unicodedata
from datetime import date
from typing import Any, Iterable, Sequence

from pydantic import BaseModel, Field

from src.rag import config as rag_config
from src.rag.cache import JsonFileCache, stable_key
from src.rag.schema import SearchHit

from .llm import LLMError, call_model_json
from .prompts import EXTRACTION_INSTRUCTIONS, EXTRACTION_SYSTEM_PROMPT
from .state import Opportunity, Usage

log = logging.getLogger("agent.extraction")

MAX_CRITERIA = 10
MAX_EVIDENCE_CHARS = 500
MAX_CONTEXT_CHARS = 14_000

# Bump when the extraction prompt or the deterministic rules change, so cached
# results from an older algorithm are not reused.
EXTRACTION_CACHE_VERSION = 2


# Models ---------------------------------------------------------------------


class ExtractedCriterion(BaseModel):
    """One eligibility criterion with the text that supports it."""

    id: str
    text: str
    category: str = "other"
    required: bool = True
    evidence: str | None = None
    source_url: str | None = None
    confidence: float = 0.0


class ExtractedRequirements(BaseModel):
    """Structured reading of one call."""

    criteria: list[ExtractedCriterion] = Field(default_factory=list)
    required_documents: list[str] = Field(default_factory=list)
    deadline: str | None = None
    amount: str | None = None
    notes: list[str] = Field(default_factory=list)
    source_url: str | None = None
    # ``method``/``error``/``cached`` are bookkeeping fields, not part of the
    # LLM schema.
    method: str = Field(default="deterministic", exclude=True)
    error: str | None = Field(default=None, exclude=True)
    cached: bool = Field(default=False, exclude=True)


# Text helpers ---------------------------------------------------------------


def _fold(text: str) -> str:
    normalized = unicodedata.normalize("NFKD", text.lower())
    return "".join(char for char in normalized if not unicodedata.combining(char))


def _clean(text: str, limit: int | None = None) -> str:
    value = " ".join(str(text or "").split())
    if limit is not None and len(value) > limit:
        value = value[: limit - 3].rstrip() + "..."
    return value


_SENTENCE_SPLIT = re.compile(r"(?<=[.!?;])\s+|\n+")


def _sentences(text: str) -> list[str]:
    parts = [part.strip(" -•\t") for part in _SENTENCE_SPLIT.split(text or "")]
    return [part for part in parts if len(part) >= 15]


# Field labels used by the ingested chunks.  They are concatenated in the same
# paragraph ("... Tipo: ... Estado: ..."), so the extractor must split on the
# labels before treating anything as an eligibility sentence.
_FIELD_LABEL_RE = re.compile(
    r"(?<!\w)("
    r"Periodo de solicitud|Plazo de solicitud|Bases reguladoras|"
    r"Ámbito geográfico|Ambito geografico|Documentación|Documentacion|"
    r"Convocatoria|Beneficiarios|Descripción|Descripcion|Requisitos|"
    r"Solicitantes|Destinatarios|Condiciones|Organismo|Sectores|Resumen|"
    r"Importe|Estado|Tipo|Plazo|Fecha"
    r")\s*:",
    re.IGNORECASE,
)

_FIELD_ALIASES = {
    "tipo": "tipo",
    "estado": "estado",
    "importe": "importe",
    "sectores": "sectores",
    "ambito geografico": "ambito geografico",
    "beneficiarios": "beneficiarios",
    "periodo de solicitud": "periodo de solicitud",
    "plazo": "plazo",
    "plazo de solicitud": "plazo",
    "organismo": "organismo",
    "convocatoria": "convocatoria",
    "resumen": "resumen",
    "descripcion": "descripcion",
    "bases reguladoras": "bases reguladoras",
    "fecha": "fecha",
    "documentacion": "documentacion",
    "requisitos": "requisitos",
    "solicitantes": "solicitantes",
    "destinatarios": "destinatarios",
    "condiciones": "condiciones",
}

# Fields that are pure metadata and must never become an eligibility criterion.
_INFORMATIONAL_FIELDS = {
    "tipo",
    "estado",
    "importe",
    "sectores",
    "ambito geografico",
    "periodo de solicitud",
    "plazo",
    "organismo",
    "convocatoria",
    "resumen",
    "descripcion",
    "bases reguladoras",
    "fecha",
}

# Fields whose value describes who may apply (or an explicit requirement).
_REQUIREMENT_FIELDS = {
    "beneficiarios",
    "requisitos",
    "solicitantes",
    "destinatarios",
    "condiciones",
    "documentacion",
}


def _canonical_field(label: str | None) -> str | None:
    if not label:
        return None
    return _FIELD_ALIASES.get(_fold(label))


def _field_segments(text: str) -> list[tuple[str | None, str | None, str]]:
    """Split a chunk into ``(field, label, value)`` segments by field label."""
    value = str(text or "")
    matches = list(_FIELD_LABEL_RE.finditer(value))
    if not matches:
        return [(None, None, value)] if value.strip() else []

    segments: list[tuple[str | None, str | None, str]] = []
    if matches[0].start() > 0:
        leading = value[: matches[0].start()].strip(" .;-\n\t")
        if leading:
            segments.append((None, None, leading))
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(value)
        segment = value[match.end() : end].strip(" .;-\n\t")
        label = match.group(1)
        segments.append((_canonical_field(label), label, segment))
    return segments


def is_metadata_blob(text: str) -> bool:
    """Whether ``text`` is a dump of several metadata fields, not a criterion.

    The ingested chunks concatenate fields (``Tipo:``, ``Estado:``,
    ``Ámbito geográfico:``...) so a fragment that contains at least two
    ``Label:`` pairs is a metadata block.  A single ``Beneficiarios:`` field is
    still a valid, atomic criterion.
    """
    value = str(text or "").strip()
    if not value:
        return False
    if len(_FIELD_LABEL_RE.findall(value)) >= 2:
        return True
    # Unknown labels still follow the same ``Label:`` shape.  Require at least
    # two to avoid rejecting a normal sentence that happens to contain a colon.
    generic = re.findall(
        r"(?<!\w)[A-ZÁÉÍÓÚÑ][\wÁÉÍÓÚÑáéíóúñ]{1,30}"
        r"(?:\s+[A-Za-zÁÉÍÓÚÑáéíóúñ]{1,30}){0,4}\s*:",
        value,
    )
    return len(generic) >= 2


def is_atomic_criterion(text: str) -> bool:
    """Whether ``text`` is a single, verifiable requirement.

    Used both by extraction (to avoid emitting aggregated blobs) and by the
    deterministic matcher (``met`` is only allowed for atomic criteria).
    """
    value = _clean(text)
    if not value:
        return False
    if is_metadata_blob(value):
        return False
    if len(_FIELD_LABEL_RE.findall(value)) > 1:
        return False
    chunks = [
        part
        for part in re.split(r";|\n+|(?<=[.!?])\s+", value)
        if part.strip()
    ]
    return len(chunks) <= 1


def _criterion_key(text: str) -> str:
    """Dedupe key: the normalized field value when the text is labelled."""
    segments = _field_segments(text)
    if segments:
        field, _label, value = segments[0]
        if field and value:
            return f"{field}:{_fold(value)}"
    return _fold(text)


def _is_metadata_line(sentence: str) -> bool:
    """Drop private informational fields such as ``Tipo:`` or ``Importe:``."""
    value = sentence.strip()
    if is_metadata_blob(value):
        return True
    match = _FIELD_LABEL_RE.match(value)
    if match and _canonical_field(match.group(1)) in _INFORMATIONAL_FIELDS:
        return True
    return False


def _hit_texts(hits: Iterable[SearchHit]) -> list[tuple[str, str | None]]:
    result: list[tuple[str, str | None]] = []
    for hit in hits:
        # Keep line breaks: chunk headers are line-based and collapsing them
        # turned a whole chunk into one "sentence".
        text = str(hit.text or "").strip()
        if text:
            result.append((text, hit.url))
    return result


def _context(opportunity: Opportunity, hits: Sequence[SearchHit]) -> str:
    blocks: list[str] = [f"Convocatoria: {opportunity.name}"]
    if opportunity.organization:
        blocks.append(f"Organismo: {opportunity.organization}")
    for number, (text, url) in enumerate(_hit_texts(hits), start=1):
        header = f"[{number}] {url or 'sin URL'}"
        blocks.append(f"{header}\n{text}")
    context = "\n\n".join(blocks)
    if len(context) > MAX_CONTEXT_CHARS:
        context = context[: MAX_CONTEXT_CHARS - 3].rstrip() + "..."
    return context


# Deterministic extraction ---------------------------------------------------

_ELIGIBILITY = re.compile(
    r"\b("
    r"requisit\w*|condici\w*|debe\w*|deber[aá]n?|podr[aá]n?|podrá|"
    r"beneficiari\w*|elegible\w*|solicitante\w*|destinatari\w*|dirigid[oa]s?\s+a|"
    r"excluid[oa]s?|no\s+podr[aá]n?|obligatori\w*|acredit\w*|cumplir|"
    r"empresa\w*|pyme\w*|startup\w*|entidad\w*|aut[oó]nom\w*|fundaci[oó]n|"
    r"asociaci[oó]n|cooperativa|sociedad\w*|"
    r"estar\s+ubicad[oa]s?|domicili\w*|residir|residencia|"
    r"antig[uü]edad|constituid[oa]s?|"
    r"facturaci[oó]n|ingresos|volumen\s+de\s+negocio|presupuesto|"
    r"subvenci[oó]n|ayuda|financiaci[oó]n|"
    r"plazo|fecha\s+l[ií]mite|"
    r"documentaci[oó]n|documentos?|anexo\w*|memoria|estatutos?|certificad\w*|"
    r"declaraci[oó]n\s+responsable|escritura|cuentas\s+anuales|"
    r"condiciones?\s+de\s+elegibilidad|"
    r"pourront|b[eé]n[eé]ficiaires?|conditions?\s+d['’]éligibilit[eé]|"
    r"eligible|applicants?|must|shall"
    r")\b",
    re.IGNORECASE,
)

_DOC_HINTS = re.compile(
    r"\b(documentaci[oó]n|documentos?|anexo\w*|memoria|estatutos?|certificad\w*|"
    r"declaraci[oó]n\s+responsable|escritura|presupuesto|cuentas\s+anuales|"
    r"plan\s+de\s+(?:empresa|negocio)|curr[ií]culum|curr[ií]cul[oa]|cv|"
    r"cif|dni|nie|justificante|acreditaci[oó]n)\b",
    re.IGNORECASE,
)

_DATE_PATTERNS = (
    re.compile(r"\b(20\d{2})-(\d{2})-(\d{2})\b"),
    re.compile(r"\b(\d{1,2})[/.](\d{1,2})[/.](20\d{2})\b"),
    re.compile(
        r"\b(\d{1,2})\s+de\s+"
        r"(enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|"
        r"octubre|noviembre|diciembre)\s+de\s+(20\d{2})\b",
        re.IGNORECASE,
    ),
)

_MONTHS = {
    "enero": 1,
    "febrero": 2,
    "marzo": 3,
    "abril": 4,
    "mayo": 5,
    "junio": 6,
    "julio": 7,
    "agosto": 8,
    "septiembre": 9,
    "octubre": 10,
    "noviembre": 11,
    "diciembre": 12,
}

_AMOUNT = re.compile(
    r"(?:"
    r"(?:EUR|€)\s*\d[\d.,]*(?:\s*(?:mill(?:ones?)?|mil))?"
    r"|"
    r"\d[\d.,]*\s*(?:€|EUR|euros?)"
    r"|"
    r"hasta\s+(?:un\s+m[aá]ximo\s+de\s+)?\d[\d.,]*\s*(?:€|EUR|euros?)"
    r")",
    re.IGNORECASE,
)

_DEADLINE_HINTS = re.compile(
    r"\b(plazo|fecha\s+l[ií]mite|presentaci[oó]n|solicitudes?|"
    r"deadline|date\s+limite)\b",
    re.IGNORECASE,
)


def _parse_date(match: re.Match[str]) -> str | None:
    groups = match.groups()
    try:
        if len(groups) == 3 and groups[0] and groups[0].isdigit():
            if len(groups[0]) == 4:
                year, month, day = int(groups[0]), int(groups[1]), int(groups[2])
            elif not groups[1].isdigit():
                day = int(groups[0])
                month = _MONTHS[groups[1].lower()]
                year = int(groups[2])
            else:
                day, month, year = int(groups[0]), int(groups[1]), int(groups[2])
            return date(year, month, day).isoformat()
    except (ValueError, KeyError):
        return None
    return None


def _find_deadline(opportunity: Opportunity, hits: Sequence[SearchHit]) -> str | None:
    if opportunity.deadline:
        return str(opportunity.deadline)
    for hit in hits:
        if hit.deadline:
            return str(hit.deadline)
    for text, _ in _hit_texts(hits):
        for pattern in _DATE_PATTERNS:
            match = pattern.search(text)
            if match:
                return _parse_date(match) or match.group(0)
    return None


def _find_amount(opportunity: Opportunity, hits: Sequence[SearchHit]) -> str | None:
    if opportunity.amount:
        return str(opportunity.amount)
    for hit in hits:
        amount_text = hit.metadata.get("amount_text")
        if amount_text:
            currency = hit.metadata.get("currency")
            return " ".join(
                str(part) for part in (amount_text, currency) if part
            )
    for text, _ in _hit_texts(hits):
        match = _AMOUNT.search(text)
        if match:
            return _clean(match.group(0))
    return None


def _documents(opportunity: Opportunity, hits: Sequence[SearchHit]) -> list[str]:
    documents: list[str] = []

    def add(value: str) -> None:
        value = _clean(value, 220)
        key = _fold(value)
        if value and key not in {_fold(item) for item in documents}:
            documents.append(value)

    for item in opportunity.required_documents:
        add(item)
    for text, _ in _hit_texts(hits):
        for sentence in _sentences(text):
            if not _DOC_HINTS.search(sentence):
                continue
            if len(sentence) <= 220:
                add(sentence)
                continue
            # Long list: keep the comma-separated items that look like docs.
            for part in re.split(r"[,;•]|\s+y\s+", sentence):
                if _DOC_HINTS.search(part) and 4 <= len(part.strip()) <= 120:
                    add(part)
    return documents[:12]


_FIELD_CATEGORIES = {
    "beneficiarios": "beneficiary",
    "requisitos": "eligibility",
    "solicitantes": "beneficiary",
    "destinatarios": "beneficiary",
    "condiciones": "eligibility",
    "documentacion": "documents",
    "plazo": "deadline",
    "periodo de solicitud": "deadline",
    "sectores": "sector",
    "importe": "financial",
}

_FIELD_CATEGORY_ALIASES = {
    "beneficiari": "beneficiary",
    "documentaci": "documents",
    "plazo": "deadline",
    "periodo": "deadline",
    "sector": "sector",
    "importe": "financial",
    "requisit": "eligibility",
    "condici": "eligibility",
    "solicitante": "beneficiary",
    "destinatari": "beneficiary",
}


def _category(text: str, field: str | None = None) -> str:
    """Label a criterion.

    When the value comes from a ``Label: value`` segment the label decides the
    category (``Beneficiarios`` -> ``beneficiary``); keyword guessing is only a
    fallback for unlabelled text.
    """
    canonical = field
    if canonical is None:
        match = _FIELD_LABEL_RE.match(str(text or "").strip())
        if match:
            canonical = _canonical_field(match.group(1))
    if canonical:
        if canonical in _FIELD_CATEGORIES:
            return _FIELD_CATEGORIES[canonical]
        for prefix, category in _FIELD_CATEGORY_ALIASES.items():
            if canonical.startswith(prefix):
                return category

    folded = _fold(text)
    rules = (
        ("documents", _DOC_HINTS),
        (
            "location",
            re.compile(
                r"ubicad|domicili|resid|territorio|municipio|provincia|"
                r"comunidad|ambito|espana|europa|valencia|region"
            ),
        ),
        (
            "stage",
            re.compile(
                r"etapa|pre-?seed|semilla|seed|startup|constituid|"
                r"antiguedad|facturacion|volumen de negocio|tamano"
            ),
        ),
        (
            "sector",
            re.compile(
                r"sector|actividad|tecnolog|digital|inteligencia artificial|"
                r"\bia\b|agr|turismo|industria|salud|educacion"
            ),
        ),
        (
            "legal",
            re.compile(
                r"sociedad|estatuto|personalidad juridica|forma juridica|"
                r"autonom|cooperativa|fundacion|asociacion|mercantil"
            ),
        ),
        (
            "financial",
            re.compile(
                r"presupuesto|importe|financi|ingresos|patrimonio|solvencia|"
                r"subvencion|ayuda|coste|gasto"
            ),
        ),
        (
            "team",
            re.compile(
                r"fundador|socio|equipo|empleado|plantilla|trabajador|"
                r"participacion|porcentaje"
            ),
        ),
    )
    for name, pattern in rules:
        if pattern.search(folded):
            return name
    return "other"


def _criteria_from_hits(
    opportunity: Opportunity,
    hits: Sequence[SearchHit],
) -> list[ExtractedCriterion]:
    criteria: list[ExtractedCriterion] = []
    seen: set[str] = set()

    def add(
        *,
        text: str,
        evidence: str,
        field: str | None,
        url: str | None,
        confidence: float,
        dedupe_value: str,
    ) -> bool:
        key = f"{field}:{_fold(dedupe_value)}" if field else _fold(dedupe_value)
        if not text or key in seen:
            return False
        seen.add(key)
        folded = _fold(evidence)
        required = not bool(
            re.search(r"recomend|opcional|no obligatori|voluntari", folded)
        )
        criteria.append(
            ExtractedCriterion(
                id=f"c{len(criteria) + 1}",
                text=_clean(text, 400),
                category=_category(text, field),
                required=required,
                evidence=_clean(evidence, MAX_EVIDENCE_CHARS),
                source_url=url or opportunity.url,
                confidence=confidence,
            )
        )
        return len(criteria) >= MAX_CRITERIA

    for text, url in _hit_texts(hits):
        for field, label, value in _field_segments(text):
            value = _clean(value)
            if not value:
                continue
            # Pure metadata fields never become eligibility criteria.  Location
            # is resolved through the exact metadata filters instead.
            if field in _INFORMATIONAL_FIELDS:
                continue

            if field in _REQUIREMENT_FIELDS:
                # ``Beneficiarios`` is one atomic field; the other requirement
                # fields may contain several sentences/clauses.
                if field == "beneficiarios":
                    pieces = [value]
                else:
                    pieces = _sentences(value) or [value]
                for piece in pieces:
                    piece = _clean(piece)
                    if len(piece) < 8 or is_metadata_blob(piece):
                        continue
                    prefix = f"{label or field}: " if label else ""
                    display = f"{prefix}{piece}"
                    if add(
                        text=display,
                        evidence=piece,
                        field=field,
                        url=url,
                        confidence=0.4,
                        dedupe_value=piece,
                    ):
                        return criteria
                continue

            # Unlabelled text: keep only explicit eligibility sentences.  A
            # sentence that still contains several fields is a metadata blob.
            for sentence in _sentences(value):
                if _is_metadata_line(sentence) or is_metadata_blob(sentence):
                    continue
                if not _ELIGIBILITY.search(sentence):
                    continue
                if len(sentence) < 25 or len(sentence) > 600:
                    continue
                if add(
                    text=sentence,
                    evidence=sentence,
                    field=None,
                    url=url,
                    confidence=0.35,
                    dedupe_value=sentence,
                ):
                    return criteria
    return criteria


def deterministic_extract(
    opportunity: Opportunity,
    hits: Sequence[SearchHit],
) -> ExtractedRequirements:
    """Conservative extraction that never invents data."""
    return ExtractedRequirements(
        criteria=_criteria_from_hits(opportunity, hits),
        required_documents=_documents(opportunity, hits),
        deadline=_find_deadline(opportunity, hits),
        amount=_find_amount(opportunity, hits),
        notes=[],
        source_url=opportunity.url or (hits[0].url if hits else None),
        method="deterministic",
    )


# LLM extraction -------------------------------------------------------------


def _normalise_llm(
    requirements: ExtractedRequirements,
    opportunity: Opportunity,
    hits: Sequence[SearchHit],
) -> ExtractedRequirements:
    """Fill missing evidence/URLs without inventing requirements."""
    fallback_evidence = ""
    if hits:
        fallback_evidence = _clean(hits[0].text, MAX_EVIDENCE_CHARS)
    fallback_url = opportunity.url or (hits[0].url if hits else None)

    cleaned: list[ExtractedCriterion] = []
    seen: set[str] = set()
    dropped_blobs = 0
    for index, criterion in enumerate(requirements.criteria, start=1):
        text = _clean(criterion.text, 400)
        if not text:
            continue
        # A multi-field dump is not an eligibility criterion: the model must
        # point at the concrete requirement, not at the whole chunk header.
        if is_metadata_blob(text):
            dropped_blobs += 1
            continue
        key = _criterion_key(text)
        if key in seen:
            continue
        seen.add(key)
        evidence = _clean(criterion.evidence or "", MAX_EVIDENCE_CHARS)
        if not evidence:
            # The model omitted the quote: keep the criterion but make the
            # missing support visible instead of pretending it was quoted.
            evidence = fallback_evidence or None
        cleaned.append(
            criterion.model_copy(
                update={
                    "id": criterion.id or f"c{index}",
                    "text": text,
                    "evidence": evidence,
                    "source_url": criterion.source_url or fallback_url,
                    "confidence": max(0.0, min(1.0, float(criterion.confidence))),
                }
            )
        )
    # Guarantee unique ids (the model sometimes repeats "c1").
    for index, criterion in enumerate(cleaned, start=1):
        criterion.id = f"c{index}"

    documents = list(requirements.required_documents)
    for item in opportunity.required_documents:
        if _fold(item) not in {_fold(existing) for existing in documents}:
            documents.append(item)

    notes = list(requirements.notes)
    if dropped_blobs:
        notes.append(
            "Se descartaron bloques de metadatos que no eran requisitos "
            "atómicos."
        )
    if not cleaned:
        notes.append(
            "El modelo no devolvió requisitos con evidencia; se marca todo "
            "como no concluyente."
        )

    return ExtractedRequirements(
        criteria=cleaned[:MAX_CRITERIA],
        required_documents=documents[:12],
        deadline=requirements.deadline or _find_deadline(opportunity, hits),
        amount=requirements.amount or _find_amount(opportunity, hits),
        notes=notes,
        source_url=requirements.source_url or fallback_url,
        method="llm",
    )


def _llm_extract(
    opportunity: Opportunity,
    hits: Sequence[SearchHit],
    *,
    llm_model: str,
    usage: Usage | None,
) -> ExtractedRequirements:
    prompt = (
        f"{EXTRACTION_INSTRUCTIONS}\n\n"
        f"FRAGMENTOS:\n{_context(opportunity, hits)}"
    )
    payload = call_model_json(
        prompt,
        system=EXTRACTION_SYSTEM_PROMPT,
        response_model=ExtractedRequirements,
        model=llm_model,
        usage=usage,
    )
    parsed = ExtractedRequirements.model_validate(payload)
    return _normalise_llm(parsed, opportunity, hits)


# Cache ----------------------------------------------------------------------


def _cache_key(
    opportunity: Opportunity,
    hits: Sequence[SearchHit],
    llm_model: str | None,
) -> str:
    """Content-addressed key: same call + same text + same model -> same key."""
    evidence = [
        {
            "id": hit.id,
            "text": hit.text,
            "url": hit.url,
            "deadline": hit.metadata.get("deadline"),
            "amount_text": hit.metadata.get("amount_text"),
            "currency": hit.metadata.get("currency"),
        }
        for hit in hits
    ]
    return stable_key(
        "extraction",
        EXTRACTION_CACHE_VERSION,
        llm_model or "deterministic",
        opportunity.model_dump(mode="json"),
        evidence,
    )


def _load_cached(
    cache: JsonFileCache | None,
    key: str,
    usage: Usage | None,
) -> ExtractedRequirements | None:
    if cache is None:
        return None
    payload = cache.get(key)
    if not isinstance(payload, dict) or "requirements" not in payload:
        return None
    try:
        result = ExtractedRequirements.model_validate(payload["requirements"])
    except (TypeError, ValueError) as exc:  # corrupt/old entry: ignore it
        log.warning("Ignoring invalid extraction cache entry: %s", exc)
        return None
    result.method = str(payload.get("method") or "deterministic")
    result.error = payload.get("error")
    result.cached = True
    if usage is not None:
        usage.cache_hits += 1
    return result


def _store_cached(
    cache: JsonFileCache | None,
    key: str,
    result: ExtractedRequirements,
) -> None:
    # Never cache a failed LLM call: the next run should retry the provider.
    if cache is None or result.error:
        return
    cache.set(
        key,
        {
            "requirements": result.model_dump(mode="json"),
            "method": result.method,
            "error": result.error,
        },
    )


# Public API -----------------------------------------------------------------


def extract_requirements(
    opportunity: Opportunity,
    hits: list[SearchHit],
    *,
    llm_model: str | None = None,
    usage: Usage | None = None,
    use_cache: bool | None = None,
) -> ExtractedRequirements:
    """Extract requirements from retrieved chunks.

    ``llm_model`` is the LiteLLM id.  When it is empty (or the call fails) the
    deterministic fallback is used, so the pipeline never depends on an API.

    Results are cached on disk by opportunity text, metadata and model.  A
    repeated run against an unchanged weekly corpus therefore makes no LLM
    call for the extraction step.  Failed LLM calls are not cached.
    """
    hits = list(hits)
    enabled = rag_config.cache_enabled() if use_cache is None else use_cache
    cache = JsonFileCache("agent_extraction", enabled=enabled) if enabled else None
    key = _cache_key(opportunity, hits, llm_model)

    cached = _load_cached(cache, key, usage)
    if cached is not None:
        log.info(
            "Extraction cache hit for %s (%s criteria)",
            opportunity.id,
            len(cached.criteria),
        )
        return cached

    if llm_model:
        try:
            result = _llm_extract(
                opportunity, hits, llm_model=llm_model, usage=usage
            )
            log.info(
                "LLM extracted %s criteria for %s",
                len(result.criteria),
                opportunity.id,
            )
            _store_cached(cache, key, result)
            return result
        except (LLMError, ValueError, TypeError) as exc:
            log.warning(
                "LLM extraction failed for %s (%s); using deterministic fallback",
                opportunity.id,
                exc,
            )
            result = deterministic_extract(opportunity, hits)
            result.error = str(exc)
            result.notes = [
                *result.notes,
                "La extracción con LLM falló; se usó el fallback determinista.",
            ]
            return result

    result = deterministic_extract(opportunity, hits)
    _store_cached(cache, key, result)
    return result


def criteria_as_dicts(requirements: ExtractedRequirements) -> list[dict[str, Any]]:
    """Small helper used by the evaluation script and tests."""
    return [criterion.model_dump(mode="json") for criterion in requirements.criteria]
