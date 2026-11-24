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
from datetime import datetime, timezone
from typing import Any, Dict, Iterator, Optional

import dlt

from src.funding_finder import config
from src.funding_finder.extraction.EU_API import (
    DEFAULT_STATUSES,
    EUAPIClient,
)

log = logging.getLogger("eu_funding.dlt")


def _first(metadata: Dict[str, Any], key: str) -> Any:
    value = metadata.get(key)
    return value[0] if isinstance(value, list) and value else value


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
    language: str = "en",
    include_tenders: Optional[bool] = None,
    include_grants: bool = True,
    statuses: Optional[tuple[str, ...]] = None,
):
    """Read grant search results into the local `raw_eu_funding` dataset.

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
        count = 0
        for result in client.grants_and_tenders(
            include_tenders=include_tenders,
            include_grants=include_grants,
            statuses=statuses or DEFAULT_STATUSES,
            page_size=page_size,
            max_items=max_items,
            language=language,
        ):
            yield normalize_result(result)
            count += 1
        log.info("Read %d EU grant records (tenders=%s)", count, include_tenders)

    yield opportunities
