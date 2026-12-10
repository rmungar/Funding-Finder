"""Rule-based extraction of exact metadata filters from a user query.

The vector index is precise about *meaning* but imprecise about *entities*:
"IA" can retrieve "familia" documents, and "Valencia" can retrieve anything
about the Valencian region or even unrelated semantic neighbours.  This module
turns the categorical parts of a question into exact Chroma ``where`` clauses
and exact membership post-filters before the retrieved context reaches the
generator.

Design choices
--------------
* No LLM is required.  The rules are deterministic, testable and cheap; an LLM
  can still be plugged in later behind the same :class:`QueryFilters` object.
* Scalar fields use ``where`` (source, country, type, status, language,
  amount, deadline, location tags).  List-valued fields use numbered metadata
  slots (``sector_1..N``, ``beneficiary_1..N``) and exact post-filtering when
  the query uses a synonym rather than the canonical taxonomy value.
* A query that produces no strict match can optionally relax the inferred
  filters.  Relaxation is explicit in ``QueryFilters.relaxed`` so callers can
  warn the user instead of silently returning irrelevant documents.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Iterable, Sequence

from .locations import extract_locations
from .metadata import MAX_GEOGRAPHY_SLOTS, MAX_LOCATION_SLOTS
from .text import contains_phrase, normalize_key, parse_amount


def and_where(*clauses: dict[str, Any] | None) -> dict[str, Any] | None:
    """Combine Chroma ``where`` clauses with ``$and``, dropping empties."""
    parts = [clause for clause in clauses if clause]
    if not parts:
        return None
    if len(parts) == 1:
        return parts[0]
    return {"$and": parts}


def normalize_where(where: dict[str, Any] | None) -> dict[str, Any] | None:
    """Make a filter acceptable to Chroma.

    Chroma requires every ``where`` object to contain exactly one operator
    (``$and``/``$or``) or one field.  The CLI naturally builds
    ``{"source": "bdns", "status": "open"}``, so this helper rewrites it as
    ``{"$and": [{"source": "bdns"}, {"status": "open"}]}`` recursively.
    """
    if not where:
        return None
    if len(where) == 1:
        key, value = next(iter(where.items()))
        if key in {"$and", "$or"}:
            parts = [
                normalized
                for normalized in (normalize_where(part) for part in value)
                if normalized
            ]
            if not parts:
                return None
            if len(parts) == 1:
                return parts[0]
            return {key: parts}
        return {key: value}

    parts = [
        normalized
        for normalized in (normalize_where({key: value}) for key, value in where.items())
        if normalized
    ]
    if not parts:
        return None
    if len(parts) == 1:
        return parts[0]
    return {"$and": parts}


def _merge_contains_any(
    left: dict[str, list[str]],
    right: dict[str, list[str]],
) -> dict[str, list[str]]:
    merged: dict[str, list[str]] = {key: list(values) for key, values in left.items()}
    for key, values in right.items():
        bucket = merged.setdefault(key, [])
        for value in values:
            if value not in bucket:
                bucket.append(value)
    return {key: values for key, values in merged.items() if values}


def _without_numeric_limits(clause: dict[str, Any] | None) -> dict[str, Any] | None:
    """Remove only ``amount_value``/``deadline_ordinal`` clauses.

    Country, source, status and any other hard filters are preserved.  The
    recursion handles the ``$and`` wrapper produced by :func:`normalize_where`.
    """
    if not clause:
        return None
    if "$and" in clause and len(clause) == 1:
        parts = [
            cleaned
            for cleaned in (
                _without_numeric_limits(part) for part in clause.get("$and") or []
            )
            if cleaned
        ]
        if not parts:
            return None
        if len(parts) == 1:
            return parts[0]
        return {"$and": parts}
    if "$or" in clause and len(clause) == 1:
        parts = [
            cleaned
            for cleaned in (
                _without_numeric_limits(part) for part in clause.get("$or") or []
            )
            if cleaned
        ]
        if not parts:
            return None
        if len(parts) == 1:
            return parts[0]
        return {"$or": parts}
    if any(key in {"amount_value", "deadline_ordinal"} for key in clause):
        return None
    return clause


@dataclass
class QueryFilters:
    """Exact filters inferred from a query (plus their human-readable labels)."""

    where: dict[str, Any] | None = None
    location_where: dict[str, Any] | None = None
    contains: dict[str, str] = field(default_factory=dict)
    contains_any: dict[str, list[str]] = field(default_factory=dict)
    active_only: bool | None = None
    labels: list[str] = field(default_factory=list)
    relaxed: list[str] = field(default_factory=list)

    def is_empty(self) -> bool:
        return not (self.where or self.location_where or self.contains or self.contains_any)

    def combined_where(self) -> dict[str, Any] | None:
        return normalize_where(and_where(self.where, self.location_where))

    def merge(self, other: "QueryFilters") -> "QueryFilters":
        """Return a new plan with ``other`` applied on top of this one."""
        return QueryFilters(
            where=and_where(self.where, other.where),
            location_where=and_where(self.location_where, other.location_where),
            contains={**self.contains, **other.contains},
            contains_any=_merge_contains_any(self.contains_any, other.contains_any),
            active_only=(
                other.active_only if other.active_only is not None else self.active_only
            ),
            labels=[*self.labels, *[label for label in other.labels if label not in self.labels]],
            relaxed=[*self.relaxed, *[item for item in other.relaxed if item not in self.relaxed]],
        )

    def relaxations(
        self,
        *,
        keep_sector: bool = True,
        allow_unrelated_sectors: bool = False,
    ) -> list["QueryFilters"]:
        """Progressively broader plans, from strict to only the hard filters.

        Order matters: amount/deadline are relaxed first, then location, and the
        sector/beneficiary restriction is the *last* one.  It is only dropped
        when the caller explicitly allows unrelated sectors (``keep_sector`` is
        kept for backwards compatibility: ``False`` also authorises it).
        """
        relaxed: list[QueryFilters] = []

        # 1. Drop amount/deadline while keeping country/status/location/sector.
        without_limits = self._clone(
            where=_without_numeric_limits(self.where),
            relaxed=[*self.relaxed, "importe/plazo"],
        )
        relaxed.append(without_limits)

        # 2. Drop location while still keeping the sector/beneficiary.
        without_location = without_limits._clone(
            location_where=None,
            relaxed=[*without_limits.relaxed, "ubicación"],
        )
        relaxed.append(without_location)

        # 3. Sector/beneficiary is the last restriction and needs explicit
        # authorisation.  When dropped it is always labelled.
        if allow_unrelated_sectors or not keep_sector:
            relaxed.append(
                without_location._clone(
                    contains_any={},
                    relaxed=[
                        *without_location.relaxed,
                        "sectores/beneficiarios",
                    ],
                )
            )
        return relaxed

    def _clone(self, **overrides: Any) -> "QueryFilters":
        return QueryFilters(
            where=overrides.get("where", self.where),
            location_where=overrides.get("location_where", self.location_where),
            contains=dict(overrides.get("contains", self.contains)),
            contains_any={
                key: list(values)
                for key, values in overrides.get(
                    "contains_any", self.contains_any
                ).items()
            },
            active_only=overrides.get("active_only", self.active_only),
            labels=list(overrides.get("labels", self.labels)),
            relaxed=list(overrides.get("relaxed", self.relaxed)),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "where": self.combined_where(),
            "contains": self.contains or None,
            "contains_any": self.contains_any or None,
            "active_only": self.active_only,
            "labels": list(self.labels),
            "relaxed": list(self.relaxed),
        }


# ---------------------------------------------------------------------------
# Query rules
# ---------------------------------------------------------------------------

_COUNTRY_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("ES", ("espana", "spain", "spanish", "espanya")),
    ("FR", ("francia", "france", "french", "frances")),
    ("EU", ("union europea", "ue", "eu", "europa", "europe")),
)

_SOURCE_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("bdns", ("bdns", "infosubvenciones", "base de datos nacional de subvenciones")),
    ("fr", ("bpifrance",)),
    ("eu", ("comision europea", "european commission", "eu funding")),
)

_STATUS_RULES: tuple[tuple[str, str, tuple[str, ...], bool], ...] = (
    # value, label, aliases, include_closed
    ("closed", "cerrada", ("cerrada", "cerradas", "cerrado", "cerrados", "closed"), True),
    (
        "upcoming",
        "próxima",
        ("proxima", "proximas", "proximo", "proximos", "proximamente", "upcoming"),
        True,
    ),
    ("open", "abierta", ("abierta", "abiertas", "abierto", "abiertos", "open", "vigente", "vigentes", "en plazo"), False),
)

_PERMANENT_ALIASES = ("permanente", "permanentes", "permanent")

_LANGUAGE_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("es", ("en espanol", "castellano", "en spanish")),
    ("fr", ("en frances", "en francais", "en french")),
    ("en", ("en ingles", "in english", "english language")),
)

_TYPE_RULES: tuple[tuple[tuple[str, ...], tuple[str, ...], str], ...] = (
    (
        ("prestamo", "prestamos", "loan", "loans"),
        ("pret", "pret d honneur", "avance remboursable", "credit bail"),
        "préstamo",
    ),
    (("garantia", "garantias", "avalo", "avales", "guarantee"), ("garantie",), "garantía"),
    (
        ("capital", "participacion", "participaciones", "equity"),
        ("participation en capital",),
        "capital",
    ),
    (
        ("fiscal", "exencion", "exoneracion", "tax"),
        ("allegement fiscal", "exoneration de charges sociales"),
        "incentivo fiscal",
    ),
    (
        ("concurrencia competitiva", "competitiva"),
        ("concurrencia competitiva canonica",),
        "concurrencia competitiva",
    ),
    (
        ("concesion directa",),
        ("concesion directa instrumental", "concesion directa canonica"),
        "concesión directa",
    ),
    (("subvention",), ("subvention",), "subvention (FR)"),
    (("appel a projet",), ("appel a projet",), "appel à projet (FR)"),
    (("avance remboursable",), ("avance remboursable",), "avance remboursable (FR)"),
    (("credit bail", "leasing"), ("credit bail",), "crédit-bail (FR)"),
)

_BENEFICIARY_RULES: tuple[tuple[tuple[str, ...], tuple[str, ...], str], ...] = (
    (
        ("pyme", "pymes", "pequena empresa", "pequenas empresas", "sme"),
        ("pyme", "pme"),
        "pyme",
    ),
    (
        ("autonomo", "autonomos", "persona fisica", "personas fisicas", "freelance"),
        ("personas fisicas", "professions liberales"),
        "persona física/autónomo",
    ),
    (
        ("gran empresa", "grandes empresas", "large company"),
        ("gran empresa", "eti et grande entreprise"),
        "gran empresa",
    ),
    (
        ("asociacion", "asociaciones", "fundacion", "fundaciones", "ong", "entidad sin animo de lucro"),
        ("personas juridicas que no desarrollan actividad economica",),
        "asociación/fundación",
    ),
    (
        ("ayuntamiento", "ayuntamientos", "municipio", "municipios", "administracion local", "entidad local"),
        ("collectivites territoriales",),
        "administración local",
    ),
    (
        ("artesano", "artesanos", "artesania"),
        ("artisanat", "metiers d art"),
        "artesanía",
    ),
    (
        ("cooperativa", "cooperativas", "economia social"),
        ("economie sociale et solidaire",),
        "economía social",
    ),
)

_SECTOR_RULES: tuple[tuple[tuple[str, ...], tuple[str, ...], str], ...] = (
    (
        ("ia", "inteligencia artificial", "machine learning", "deep learning", "ai"),
        (
            "inteligencia artificial",
            "programacion informatica",
            "servicios de informacion",
            "investigacion",
            "innovacion",
        ),
        "IA/tecnología",
    ),
    (
        ("digital", "digitalizacion", "tecnologia", "tecnologias", "tic", "software", "datos", "ciberseguridad"),
        ("programacion informatica", "telecomunicaciones", "servicios de informacion"),
        "digitalización/tecnología",
    ),
    (
        ("agricultura", "agro", "rural", "ganaderia", "pesca", "agroalimentario"),
        ("agricultura", "ganaderia", "silvicultura", "pesca", "agro-alimentaire"),
        "agricultura/agro",
    ),
    (
        ("cultura", "arte", "artes", "musica", "teatro", "patrimonio", "museo", "museos"),
        ("actividades artisticas", "creacion artistica", "bibliotecas", "museos", "cultura"),
        "cultura/arte",
    ),
    (
        ("salud", "sanidad", "medicina", "social", "discapacidad", "dependencia"),
        ("actividades sanitarias", "servicios sociales"),
        "salud/servicios sociales",
    ),
    (
        ("educacion", "formacion", "universidad", "escuela"),
        ("educacion", "formacion"),
        "educación/formación",
    ),
    (
        ("construccion", "vivienda", "rehabilitacion", "obra", "obras"),
        ("construccion", "inmobiliarias", "renovation", "amenagement"),
        "construcción/vivienda",
    ),
    (
        ("hosteleria", "turismo", "restauracion", "hotel", "hoteles"),
        ("hosteleria", "hotellerie", "tourisme", "restauration"),
        "hostelería/turismo",
    ),
    (("comercio", "retail", "tienda", "tiendas"), ("comercio",), "comercio"),
    (
        ("transporte", "movilidad", "logistica"),
        ("transporte", "almacenamiento"),
        "transporte/logística",
    ),
    (
        ("energia", "renovable", "renovables", "eficiencia energetica", "sostenibilidad"),
        ("energia", "renovable", "eficiencia"),
        "energía/sostenibilidad",
    ),
    (
        ("industria", "manufactura", "fabrica", "fabricas"),
        ("industria manufacturera", "industrie"),
        "industria",
    ),
    (("empleo", "trabajo", "laboral"), ("empleo", "trabajo"), "empleo"),
    (
        ("investigacion", "innovacion", "i d", "idi", "i+d"),
        ("investigacion", "innovacion", "cientificas"),
        "investigación/innovación",
    ),
    (
        ("medio ambiente", "residuos", "agua", "saneamiento"),
        ("saneamiento", "residuos", "agua"),
        "medio ambiente",
    ),
    (("deporte", "deportes"), ("deportivas", "deporte"), "deporte"),
    (
        ("audiovisual", "cine", "contenidos"),
        ("edicion", "radiodifusion", "produccion", "contenidos"),
        "audiovisual",
    ),
)

_AMOUNT_MAX = re.compile(
    r"(?:menos de|hasta|maximo|maxima|inferior a|no mas de|no superar|por debajo de)\s+"
    r"(\d[\d\s.,]*)\s*(k|mil|millon|millones)?"
)
_AMOUNT_MIN = re.compile(
    r"(?:mas de|desde|minimo|minima|superior a|a partir de|por encima de)\s+"
    r"(\d[\d\s.,]*)\s*(k|mil|millon|millones)?"
)
_AMOUNT_RANGE = re.compile(
    r"entre\s+(\d[\d\s.,]*)\s*(k|mil|millon|millones)?\s+y\s+"
    r"(\d[\d\s.,]*)\s*(k|mil|millon|millones)?"
)


def _matches_any(normalized_query: str, phrases: Iterable[str]) -> bool:
    return any(contains_phrase(normalized_query, phrase) for phrase in phrases)


def _amount_number(raw: str, suffix: str | None) -> float | None:
    value = parse_amount(raw)
    if value is None:
        return None
    suffix = (suffix or "").lower()
    if suffix in {"k", "mil"}:
        value *= 1_000
    elif suffix in {"millon", "millones"}:
        value *= 1_000_000
    return value


def _amount_filter(normalized_query: str) -> tuple[dict[str, Any] | None, str | None]:
    match = _AMOUNT_RANGE.search(normalized_query)
    if match:
        minimum = _amount_number(match.group(1), match.group(2))
        maximum = _amount_number(match.group(3), match.group(4))
        if minimum is not None and maximum is not None:
            return (
                {
                    "$and": [
                        {"amount_value": {"$gte": minimum}},
                        {"amount_value": {"$lte": maximum}},
                    ]
                },
                f"importe entre {minimum:g} y {maximum:g} EUR",
            )

    match = _AMOUNT_MAX.search(normalized_query)
    if match:
        maximum = _amount_number(match.group(1), match.group(2))
        if maximum is not None:
            return {"amount_value": {"$lte": maximum}}, f"importe <= {maximum:g} EUR"

    match = _AMOUNT_MIN.search(normalized_query)
    if match:
        minimum = _amount_number(match.group(1), match.group(2))
        if minimum is not None:
            return {"amount_value": {"$gte": minimum}}, f"importe >= {minimum:g} EUR"

    return None, None


def location_where(tags: Sequence[str]) -> dict[str, Any] | None:
    """Exact membership clause for geography/location tags.

    Chroma has no array metadata, so a tag matches if it appears in any of the
    numbered slots.  Both the structured ``geography_*`` keys and the derived
    ``location_*`` keys are checked: a BDNS call has ``geography_1 = espana``
    but can have ``location_1 = valencia``.
    """
    clauses: list[dict[str, Any]] = []
    for tag in tags:
        normalized = normalize_key(tag)
        if not normalized:
            continue
        for index in range(1, MAX_GEOGRAPHY_SLOTS + 1):
            clauses.append({f"geography_{index}": normalized})
        for index in range(1, MAX_LOCATION_SLOTS + 1):
            clauses.append({f"location_{index}": normalized})
    return {"$or": clauses} if clauses else None


def extract_filters(query: str) -> QueryFilters:
    """Infer exact filters from a natural-language query.

    The function never raises: an unrecognized query simply returns an empty
    plan and the caller keeps the normal hybrid search.
    """
    normalized = normalize_key(query)
    clauses: list[dict[str, Any]] = []
    labels: list[str] = []
    contains_any: dict[str, list[str]] = {}
    active_only: bool | None = None

    # Country and source ---------------------------------------------------
    for country, aliases in _COUNTRY_RULES:
        if _matches_any(normalized, aliases):
            clauses.append({"country": country})
            labels.append(f"país={country}")
            break

    for source, aliases in _SOURCE_RULES:
        if _matches_any(normalized, aliases):
            clauses.append({"source": source})
            labels.append(f"fuente={source}")

    # Status ---------------------------------------------------------------
    for status, label, aliases, include_closed in _STATUS_RULES:
        if _matches_any(normalized, aliases):
            clauses.append({"status": status})
            labels.append(f"estado={label}")
            if include_closed:
                active_only = False
            break
    if _matches_any(normalized, _PERMANENT_ALIASES):
        clauses.append({"is_permanent": True})
        labels.append("permanente")

    # Language -------------------------------------------------------------
    for language, aliases in _LANGUAGE_RULES:
        if _matches_any(normalized, aliases):
            clauses.append({"language": language})
            labels.append(f"idioma={language}")
            break

    # Opportunity type -----------------------------------------------------
    for aliases, values, label in _TYPE_RULES:
        if _matches_any(normalized, aliases):
            clauses.append({"opportunity_type_norm": {"$in": list(values)}})
            labels.append(f"tipo={label}")
            break

    # Beneficiaries (exact membership via numbered slots or exact contains) -
    for aliases, needles, label in _BENEFICIARY_RULES:
        if _matches_any(normalized, aliases):
            contains_any.setdefault("beneficiaries", []).extend(needles)
            labels.append(f"beneficiario={label}")

    # Sectors (contains-any over the canonical sector list) ----------------
    for aliases, needles, label in _SECTOR_RULES:
        if _matches_any(normalized, aliases):
            contains_any.setdefault("sectors", []).extend(needles)
            labels.append(f"sector={label}")

    # Location (city/region), separate from country ------------------------
    tags = extract_locations(query, include_parents=False, include_countries=False)
    location_clause = location_where(tags)
    if tags:
        labels.append("ubicación=" + ", ".join(tags))

    # Amount range ---------------------------------------------------------
    amount_clause, amount_label = _amount_filter(normalized)
    if amount_clause:
        clauses.append(amount_clause)
        if amount_label:
            labels.append(amount_label)

    return QueryFilters(
        where=and_where(*clauses),
        location_where=location_clause,
        contains_any={
            key: list(dict.fromkeys(values))
            for key, values in contains_any.items()
            if values
        },
        active_only=active_only,
        labels=labels,
    )


def explicit_filters(
    *,
    where: dict[str, Any] | None = None,
    contains: dict[str, str] | None = None,
    contains_any: dict[str, Sequence[str]] | None = None,
    active_only: bool | None = None,
) -> QueryFilters:
    """Wrap explicit CLI/API filters in the same object as inferred filters."""
    return QueryFilters(
        where=normalize_where(where),
        contains=dict(contains or {}),
        contains_any={
            key: list(values) for key, values in (contains_any or {}).items() if values
        },
        active_only=active_only,
    )


def date_ordinal(value: str) -> int:
    """Convert an ISO date (``YYYY-MM-DD``) to the stored Chroma integer."""
    return date.fromisoformat(value).toordinal()


def date_filter(
    *,
    deadline_after: str | None = None,
    deadline_before: str | None = None,
    amount_min: float | None = None,
    amount_max: float | None = None,
) -> dict[str, Any] | None:
    """Build the numeric range clause used by the CLI flags."""
    clauses: list[dict[str, Any]] = []
    if deadline_after:
        clauses.append({"deadline_ordinal": {"$gte": date_ordinal(deadline_after)}})
    if deadline_before:
        clauses.append({"deadline_ordinal": {"$lte": date_ordinal(deadline_before)}})
    if amount_min is not None:
        clauses.append({"amount_value": {"$gte": float(amount_min)}})
    if amount_max is not None:
        clauses.append({"amount_value": {"$lte": float(amount_max)}})
    return and_where(*clauses)
