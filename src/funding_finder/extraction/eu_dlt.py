"""dlt source for the read-only EU Funding & Tenders Search API."""
from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timezone
from typing import Any, Dict, Iterator, Optional

import dlt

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
        "ingested_at": datetime.now(timezone.utc).isoformat(),
    }


@dlt.source(name="eu_funding")
def eu_funding_source(
    api_key: str = os.environ.get("EU_FUNDING_API_KEY", "SEDIA"),
    rate_per_sec: float = 5.0,
    page_size: int = 100,
    max_items: Optional[int] = None,
    language: str = "en",
    include_tenders: bool = True,
    include_grants: bool = True,
    statuses: Optional[tuple[str, ...]] = DEFAULT_STATUSES,
):
    """Read grant/tender search results into the local `raw_eu_funding` dataset.

    dlt's merge applies only to the local destination; the API calls are
    read-only search requests.
    """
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
            statuses=statuses,
            page_size=page_size,
            max_items=max_items,
            language=language,
        ):
            yield normalize_result(result)
            count += 1
        log.info("Read %d EU funding and tender records", count)

    yield opportunities
