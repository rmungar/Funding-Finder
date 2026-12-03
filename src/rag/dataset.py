"""Download and normalize the Hugging Face parquet corpus.

The dataset ``Funding-finder/Funding_Finder_Dataset`` is the parquet export of
this repository's ``marts.dim_opportunity`` model, so the column names are the
canonical ones.  This module only depends on ``huggingface_hub`` and
``pyarrow``: no ``pandas``/``datasets`` needed.
"""

from __future__ import annotations

import json
import logging
from datetime import date, datetime
from pathlib import Path
from typing import Any, Iterable, Iterator

from . import config
from .locations import extract_locations
from .metadata import (
    MAX_BENEFICIARY_SLOTS,
    MAX_GEOGRAPHY_SLOTS,
    MAX_LOCATION_SLOTS,
    MAX_SECTOR_SLOTS,
)
from .schema import FundingOpportunity
from .text import normalize_key, parse_amount

log = logging.getLogger("rag.dataset")

_COLUMNS = [
    "opportunity_id",
    "source",
    "source_id",
    "title",
    "organization",
    "description",
    "summary",
    "url",
    "country",
    "geography",
    "opportunity_type",
    "status",
    "is_open",
    "is_upcoming",
    "is_permanent",
    "published_at",
    "opens_at",
    "deadline",
    "amount_text",
    "currency",
    "sectors",
    "beneficiaries",
    "documents",
    "language",
    "last_seen_at",
    "ingested_at",
    "is_stale",
    "raw_json",
]

_CLOSED_STATUSES = {"cerrada", "cerrado", "closed", "closed_for_application"}

# The published parquet can have ``country``/``geography`` empty even though
# the source is unambiguous.  These defaults make the exact country and
# geography filters usable; explicit values always win.
_SOURCE_COUNTRIES = {"bdns": "ES", "eu": "EU", "fr": "FR"}
_SOURCE_GEOGRAPHY = {
    "bdns": ["España"],
    "eu": ["Unión Europea"],
    "fr": ["France"],
}


# Parsing helpers -----------------------------------------------------------


def _text(value: Any) -> str:
    """Return a trimmed, single-line string (``""`` for missing values)."""
    if value is None:
        return ""
    return " ".join(str(value).split())


def _optional_text(value: Any) -> str | None:
    text = _text(value)
    return text or None


def _string_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        value = [value]
    return [item for item in (_text(entry) for entry in value) if item]


def _as_bool(value: Any) -> bool | None:
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in {"true", "1", "yes", "si", "sí"}:
        return True
    if text in {"false", "0", "no"}:
        return False
    return None


def _as_date(value: Any) -> date | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()[:10]
    for fmt in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def _as_datetime(value: Any) -> datetime | None:
    if isinstance(value, datetime):
        return value
    if isinstance(value, date):
        return datetime(value.year, value.month, value.day)
    return None


def _ordinal(value: date | None) -> int | None:
    """Numeric date for Chroma range filters (``$gte``/``$lte``).

    Chroma cannot compare ISO strings.  ``date.toordinal()`` gives a stable
    integer, and obviously invalid dates (the source has a ``3112-10-20``
    outlier) are ignored instead of poisoning every range query.
    """
    if value is None or not (1900 <= value.year <= 2100):
        return None
    return value.toordinal()


def _amount_value(value: Any) -> float | None:
    """Parse ``amount_text`` only when it is a plain number.

    Many French rows contain prose ("Subvention représentant 80 % ..."), so
    taking the first number would turn a percentage into an amount.  Only a
    field that is entirely numeric is exposed as a filterable float.
    """
    return parse_amount(_text(value))


def _raw_dict(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return value
    if not value:
        return {}
    try:
        parsed = json.loads(value)
    except (TypeError, ValueError):
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _row_to_opportunity(row: dict[str, Any]) -> FundingOpportunity | None:
    """Map one parquet row to a typed record; ``None`` if it has no id."""
    opportunity_id = _text(row.get("opportunity_id"))
    if not opportunity_id:
        return None

    raw = _raw_dict(row.get("raw_json"))
    title = _text(row.get("title")) or opportunity_id
    source = _text(row.get("source"))
    country = _optional_text(row.get("country")) or _SOURCE_COUNTRIES.get(
        source.lower()
    )
    geography = _string_list(row.get("geography")) or list(
        _SOURCE_GEOGRAPHY.get(source.lower(), [])
    )
    return FundingOpportunity(
        opportunity_id=opportunity_id,
        source=source,
        source_id=_text(row.get("source_id")),
        title=title,
        organization=_text(row.get("organization")),
        description=_text(row.get("description")),
        summary=_text(row.get("summary")),
        url=_optional_text(row.get("url")),
        country=country,
        geography=geography,
        opportunity_type=_optional_text(row.get("opportunity_type")),
        status=_optional_text(row.get("status")),
        is_open=_as_bool(row.get("is_open")),
        is_upcoming=_as_bool(row.get("is_upcoming")),
        is_permanent=_as_bool(row.get("is_permanent")),
        published_at=_as_date(row.get("published_at")),
        opens_at=_as_date(row.get("opens_at")),
        deadline=_as_date(row.get("deadline")),
        amount_text=_optional_text(row.get("amount_text")),
        currency=_optional_text(row.get("currency")),
        sectors=_string_list(row.get("sectors")),
        beneficiaries=_string_list(row.get("beneficiaries")),
        documents=_string_list(row.get("documents")),
        language=_optional_text(row.get("language")),
        last_seen_at=_as_datetime(row.get("last_seen_at")),
        ingested_at=_as_datetime(row.get("ingested_at")),
        is_stale=_as_bool(row.get("is_stale")),
        raw=raw,
    )


# Download ------------------------------------------------------------------


def _hub_parquet(repo_id: str) -> Path:
    """Download the dataset parquet with ``huggingface_hub`` (cached)."""
    from huggingface_hub import HfApi, hf_hub_download

    cache = config.cache_dir()
    cache.mkdir(parents=True, exist_ok=True)
    preferred = config.parquet_filename()

    filename = preferred
    try:
        files = HfApi().list_repo_files(repo_id, repo_type="dataset")
        parquet_files = sorted(name for name in files if name.endswith(".parquet"))
        if preferred not in parquet_files and parquet_files:
            filename = parquet_files[0]
            log.warning(
                "%s not found in %s; using %s", preferred, repo_id, filename
            )
    except Exception as exc:  # noqa: BLE001 - network hiccups: try the default
        log.warning("Could not list %s (%s); trying %s", repo_id, exc, preferred)

    path = hf_hub_download(
        repo_id=repo_id,
        filename=filename,
        repo_type="dataset",
        cache_dir=str(cache / "hub"),
    )
    return Path(path)


def _datasets_server_parquet(repo_id: str, split: str) -> Path:
    """Fallback: the parquet auto-converted by the HF datasets-server."""
    import urllib.request

    url = (
        "https://huggingface.co/api/datasets/"
        f"{repo_id}/parquet/default/{split}/0.parquet"
    )
    cache = config.cache_dir()
    cache.mkdir(parents=True, exist_ok=True)
    target = cache / f"{repo_id.replace('/', '__')}__{split}.parquet"
    if not target.is_file() or target.stat().st_size == 0:
        log.info("Downloading %s", url)
        urllib.request.urlretrieve(url, target)  # noqa: S310 - fixed https URL
    return target


def resolve_parquet(
    dataset_id: str | None = None,
    *,
    force_download: bool = False,
) -> Path:
    """Return a local path to the dataset parquet.

    Tries the repository file first (``all_funding_oportunities.parquet``) and
    falls back to the datasets-server conversion if the repo layout changes.
    """
    repo_id = dataset_id or config.dataset_id()
    if force_download:
        from huggingface_hub import hf_hub_download

        return Path(
            hf_hub_download(
                repo_id=repo_id,
                filename=config.parquet_filename(),
                repo_type="dataset",
                cache_dir=str(config.cache_dir() / "hub"),
                force_download=True,
            )
        )
    try:
        return _hub_parquet(repo_id)
    except Exception as exc:  # noqa: BLE001 - fall back to the public API
        log.warning("hub download failed (%s); using datasets-server", exc)
        return _datasets_server_parquet(repo_id, config.dataset_split())


# Iteration -----------------------------------------------------------------


def iter_opportunities(
    path: Path,
    *,
    limit: int | None = None,
    batch_size: int = 1000,
) -> Iterator[FundingOpportunity]:
    """Yield normalized records from the parquet, streaming row groups."""
    import pyarrow.parquet as pq

    parquet = pq.ParquetFile(path)
    available = set(parquet.schema_arrow.names)
    columns = [name for name in _COLUMNS if name in available]

    seen = 0
    for batch in parquet.iter_batches(batch_size=batch_size, columns=columns):
        for row in batch.to_pylist():
            record = _row_to_opportunity(row)
            if record is None:
                continue
            yield record
            seen += 1
            if limit is not None and seen >= limit:
                return


def count_rows(path: Path) -> int:
    """Number of rows in the parquet (metadata only, no download of data)."""
    import pyarrow.parquet as pq

    return pq.ParquetFile(path).metadata.num_rows


# Text composition ----------------------------------------------------------


def _dedupe_key(text: str) -> str:
    return " ".join(text.lower().split())


def header(record: FundingOpportunity) -> str:
    """Structured header kept in every chunk for self-contained retrieval."""
    lines = [f"Convocatoria: {record.title}"]
    if record.organization:
        lines.append(f"Organismo: {record.organization}")
    if record.opportunity_type:
        lines.append(f"Tipo: {record.opportunity_type}")
    if record.status:
        lines.append(f"Estado: {record.status}")
    if record.deadline:
        lines.append(f"Plazo de solicitud: {record.deadline.isoformat()}")
    if record.amount:
        lines.append(f"Importe: {record.amount}")
    if record.sectors:
        lines.append(f"Sectores: {'; '.join(record.sectors)}")
    if record.beneficiaries:
        lines.append(f"Beneficiarios: {'; '.join(record.beneficiaries)}")
    scope = " / ".join(
        part
        for part in (record.country, "; ".join(record.geography))
        if part
    )
    if scope:
        lines.append(f"Ámbito geográfico: {scope}")
    return "\n".join(lines)


def sections(record: FundingOpportunity) -> list[tuple[str, str]]:
    """Return the narrative sections of a record, de-duplicated.

    ``description`` usually repeats ``title`` for BDNS and the French source
    stores its eligibility text inside ``raw_json``; the notebook's contextual
    chunks are emulated by keeping a named section per field.
    """
    raw = record.raw
    candidates: list[tuple[str, str]] = [
        ("Resumen", record.summary),
        ("Descripción", record.description),
        ("Bases reguladoras", _text(raw.get("bases_reguladoras"))),
        ("Condiciones de la ayuda", _text(raw.get("aid_conditions"))),
        ("Beneficiarios", _text(raw.get("aid_benef"))),
        ("Operaciones elegibles", _text(raw.get("aid_operations_el"))),
        (
            "Periodo de solicitud",
            " ".join(
                part
                for part in (
                    _text(raw.get("texto_inicio")),
                    _text(raw.get("texto_fin")),
                )
                if part
            ),
        ),
    ]

    seen = {_dedupe_key(record.title)}
    result: list[tuple[str, str]] = []
    for name, text in candidates:
        text = " ".join(text.split())
        if len(text) < 15:
            continue
        key = _dedupe_key(text)
        if key in seen:
            continue
        seen.add(key)
        result.append((name, text))
    return result


def document_text(record: FundingOpportunity) -> str:
    """Full searchable text for one opportunity (header + sections)."""
    parts = [header(record)]
    for name, text in sections(record):
        parts.append(f"{name}: {text}")
    return "\n".join(parts)


# Freshness -----------------------------------------------------------------


def is_active(record: FundingOpportunity, today: date | None = None) -> bool:
    """Whether a call is worth retrieving today.

    Mirrors the ``disponible`` logic of the dbt staging models: the API's
    ``is_open`` flag wins when present, an expired deadline closes the call and
    a call without a deadline stays active unless it is explicitly closed.
    """
    today = today or date.today()
    if record.is_stale:
        return False
    if record.is_open is False:
        return False
    if record.deadline is not None and record.deadline < today:
        return False
    if (record.status or "").strip().lower() in _CLOSED_STATUSES:
        return False
    return True


def metadata(record: FundingOpportunity, *, today: date | None = None) -> dict[str, Any]:
    """Chroma-compatible metadata (no ``None`` values are allowed).

    Besides the display fields, the index keeps normalized keys for exact
    filtering: ``sector_1..N``, ``beneficiary_1..N``, ``geography_1..N`` and
    ``location_1..N``.  Chroma cannot store arrays, so the numbered keys are
    the portable way to implement membership filters (``$or`` over the slots).
    """
    today = today or date.today()

    sector_keys = [normalize_key(value) for value in record.sectors]
    sector_keys = [value for value in sector_keys if value]
    beneficiary_keys = [normalize_key(value) for value in record.beneficiaries]
    beneficiary_keys = [value for value in beneficiary_keys if value]
    geography_keys = [normalize_key(value) for value in record.geography]
    geography_keys = [value for value in geography_keys if value]

    # The BDNS geography is always "España"; city/region names often appear
    # only in the title or description, so derive location tags from the text.
    location_text = " ".join(
        part
        for part in (
            record.title,
            record.summary,
            record.description,
            record.organization,
            " ".join(record.geography),
        )
        if part
    )
    location_keys = extract_locations(location_text)

    values: dict[str, Any] = {
        "opportunity_id": record.opportunity_id,
        "source": record.source,
        "source_id": record.source_id,
        "title": record.title,
        "organization": record.organization,
        "organization_norm": normalize_key(record.organization) or None,
        # ``description``/``summary`` live in the chunk text, not in metadata:
        # repeating them per chunk would bloat the Chroma database.
        "url": record.url,
        "country": record.country,
        "opportunity_type": record.opportunity_type,
        "opportunity_type_norm": normalize_key(record.opportunity_type) or None,
        "status": record.status,
        "is_open": record.is_open,
        "is_upcoming": record.is_upcoming,
        "is_permanent": record.is_permanent,
        "deadline": record.deadline.isoformat() if record.deadline else None,
        "deadline_ordinal": _ordinal(record.deadline),
        "opens_at": record.opens_at.isoformat() if record.opens_at else None,
        "opens_ordinal": _ordinal(record.opens_at),
        "published_at": (
            record.published_at.isoformat() if record.published_at else None
        ),
        "published_ordinal": _ordinal(record.published_at),
        "amount_text": record.amount_text,
        "amount_value": _amount_value(record.amount_text),
        "currency": record.currency,
        "sectors": " | ".join(record.sectors) or None,
        "sectors_norm": " | ".join(sector_keys) or None,
        "beneficiaries": " | ".join(record.beneficiaries) or None,
        "beneficiaries_norm": " | ".join(beneficiary_keys) or None,
        "geography": " | ".join(record.geography) or None,
        "geography_norm": " | ".join(geography_keys) or None,
        "location_tags": " | ".join(location_keys) or None,
        "documents": " | ".join(record.documents) or None,
        "language": record.language,
        "is_active": is_active(record, today),
        "indexed_at": today.isoformat(),
    }

    for index, key in enumerate(sector_keys[:MAX_SECTOR_SLOTS], start=1):
        values[f"sector_{index}"] = key
    for index, key in enumerate(beneficiary_keys[:MAX_BENEFICIARY_SLOTS], start=1):
        values[f"beneficiary_{index}"] = key
    for index, key in enumerate(geography_keys[:MAX_GEOGRAPHY_SLOTS], start=1):
        values[f"geography_{index}"] = key
    for index, key in enumerate(location_keys[:MAX_LOCATION_SLOTS], start=1):
        values[f"location_{index}"] = key

    return {key: value for key, value in values.items() if value is not None}


def iter_batches(
    path: Path,
    *,
    limit: int | None = None,
    batch_size: int = 1000,
) -> Iterable[list[FundingOpportunity]]:
    """Yield lists of records (convenience wrapper around the iterator)."""
    buffer: list[FundingOpportunity] = []
    for record in iter_opportunities(path, limit=limit, batch_size=batch_size):
        buffer.append(record)
        if len(buffer) >= batch_size:
            yield buffer
            buffer = []
    if buffer:
        yield buffer
