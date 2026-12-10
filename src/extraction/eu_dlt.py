"""dlt source for the read-only EU Funding & Tenders Search API.

The MVP ingests grants/calls only (tenders are excluded by default) and keeps
the raw payload next to the fields the canonical model needs.  EU search
results do not carry a stable "last seen" value, so every loaded row gets an
``ingested_at`` timestamp; the dbt model turns it into ``last_seen_at`` and
marks rows stale when a source stops returning them.
"""
from __future__ import annotations

import json
import logging
from datetime import date, datetime, timezone
from typing import Any, Dict, Iterator, Optional

import dlt

from src import config
from src.extraction.EU_API import (
    DEFAULT_STATUSES,
    EUAPIClient,
)

log = logging.getLogger("eu_funding.dlt")


def _first(metadata: Dict[str, Any], key: str) -> Any:
    value = metadata.get(key)
    return value[0] if isinstance(value, list) and value else value


EU_DATE_FORMATS = (
    "%Y-%m-%dT%H:%M:%S.%f%z",
    "%Y-%m-%dT%H:%M:%S%z",
    "%Y-%m-%d",
)


def parse_eu_date(value: Any) -> Optional[date]:
    """Parse the date formats the EU search API returns (e.g. ``+0100``)."""
    text = str(value).strip() if value is not None else ""
    if not text:
        return None
    for fmt in EU_DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def result_date(result: Dict[str, Any]) -> Optional[date]:
    """Date the opportunity first appeared, used for the window and ordering.

    ``esDA_FirstIngestDate`` is when the EU portal first ingested the entry;
    fall back to the portal sort date and finally the call start date.
    """
    metadata = result.get("metadata")
    metadata = metadata if isinstance(metadata, dict) else {}
    for key in ("esDA_FirstIngestDate", "es_SortDate", "startDate"):
        parsed = parse_eu_date(_first(metadata, key))
        if parsed is not None:
            return parsed
    return None


def normalize_result(result: Dict[str, Any]) -> Dict[str, Any]:
    """Keep useful common fields flat and preserve the full source payload."""
    metadata = result.get("metadata")
    metadata = metadata if isinstance(metadata, dict) else {}
    reference = result.get("reference") or result.get("checksum")
    if not reference:
        raise ValueError("EU search result has neither reference nor checksum")
    ingested_at = datetime.now(timezone.utc).isoformat()
    return {
        "reference": str(reference),
        "url": result.get("url"),
        "language": result.get("language"),
        "summary": result.get("summary"),
        "content": result.get("content"),
        "title": _first(metadata, "title"),
        "description": _first(metadata, "description"),
        "type": _first(metadata, "type"),
        "status": _first(metadata, "status"),
        "call_identifier": _first(metadata, "callIdentifier"),
        "programme_period": _first(metadata, "programmePeriod"),
        "framework_programme": _first(metadata, "frameworkProgramme"),
        "start_date": _first(metadata, "startDate"),
        "end_date": _first(metadata, "endDate"),
        "deadline_date": _first(metadata, "deadlineDate"),
        "checksum": result.get("checksum"),
        "metadata_json": json.dumps(metadata, ensure_ascii=False),
        "source_result_json": json.dumps(result, ensure_ascii=False),
        "ingested_at": ingested_at,
        "last_seen_at": ingested_at,
        "country": "EU",
        "opportunity_type": "grant",
        "is_permanent": False,
    }


@dlt.source(name="eu_funding")
def eu_funding_source(
    api_key: Optional[str] = None,
    rate_per_sec: Optional[float] = None,
    page_size: int = 100,
    max_items: Optional[int] = None,
    initial_date: Optional[str] = None,
    language: str = "en",
    include_tenders: Optional[bool] = None,
    include_grants: bool = True,
    statuses: Optional[tuple[str, ...]] = None,
):
    """Read grant search results into the local `raw_eu_funding` dataset.

    Only opportunities first ingested on/after ``initial_date`` are loaded,
    newest first.  The API ignores custom sort fields, so ordering is done
    here after fetching the (small) open/forthcoming snapshot.  When
    ``max_items`` is set, the N newest records within the window are kept.

    dlt's merge applies only to the local destination; the API calls are
    read-only search requests.
    """
    api_key = api_key or config.eu_api_key()
    rate_per_sec = rate_per_sec or config.rate_limit()
    include_tenders = config.eu_include_tenders() if include_tenders is None else include_tenders
    statuses = statuses if statuses is not None else config.eu_statuses()
    client = EUAPIClient(api_key=api_key, rate_per_sec=rate_per_sec)

    @dlt.resource(
        name="opportunities",
        write_disposition="merge",
        primary_key="reference",
    )
    def opportunities() -> Iterator[Dict[str, Any]]:
        window_start = parse_eu_date(initial_date or config.eu_initial_date())
        # Fetch the full snapshot: the API does not honour custom sort fields,
        # so the window and the newest-first order are applied client-side.
        results = list(
            client.grants_and_tenders(
                include_tenders=include_tenders,
                include_grants=include_grants,
                statuses=statuses or DEFAULT_STATUSES,
                page_size=page_size,
                max_items=None,
                language=language,
            )
        )
        ranked = []
        for result in results:
            created = result_date(result)
            if window_start is not None and created is not None and created < window_start:
                continue
            ranked.append((created or date.min, result))
        ranked.sort(key=lambda item: item[0], reverse=True)
        if max_items is not None:
            ranked = ranked[:max_items]
        for _, result in ranked:
            yield normalize_result(result)
        log.info(
            "Read %d EU grant records (tenders=%s, window from %s, newest first)",
            len(ranked),
            include_tenders,
            window_start,
        )

    yield opportunities
