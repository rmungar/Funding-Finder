"""dlt source for the French public aids database.

The official host ``data.aides-entreprises.fr`` (DGE/ISM) requires a login.
The same open dataset is republished under an open licence by data.gouv.fr,
which points at the mirror ``data.cquest.org`` used here.  The files are
semicolon-separated CSVs encoded in Windows-1252.

Tables created in the ``raw_fr_aides`` dataset:

  aides        one row per aid (current snapshot, merged on id_aid)
  financeurs   funding organisations (replace)
  territoires  regions/communes (replace)
  natures      aid types, e.g. subvention / prêt (replace)
  projets      project purposes (replace)
  profils      beneficiary profiles (replace)
  domaines     thematic domains (replace)
  niveaux      territorial levels (replace)

French aids are often permanent schemes without a deadline.  ``date_fin``
``0000-00-00`` means "no deadline" and is kept as NULL by the dbt staging
model, with ``is_permanent = true``.
"""

from __future__ import annotations

import csv
import io
import logging
import re
from datetime import date, datetime, timezone
from typing import Any, Dict, Iterator, Optional

import dlt
import requests

from src import config

log = logging.getLogger("fr_aides.dlt")

LOOKUPS = (
    "financeurs",
    "territoires",
    "natures",
    "projets",
    "profils",
    "domaines",
    "niveaux",
)

LOOKUP_KEYS = {
    "financeurs": "id_org",
    "territoires": "id_ter",
    "natures": "id_typ",
    "projets": "id_proj",
    "profils": "id_tut",
    "domaines": "id_domaine",
    "niveaux": "id_geo",
}

URL_RE = re.compile(r"https?://[^\s\"'<>]+", re.IGNORECASE)


def parse_fr_date(value: Any) -> Optional[date]:
    """Parse the date formats used by the French dataset.

    ``0000-00-00`` and empty values mean "no date" and return ``None``.
    """
    if value in (None, ""):
        return None
    text = str(value).strip()[:10]
    if not text or text.startswith("0000-00-00"):
        return None
    for fmt in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def first_url(*values: Any) -> Optional[str]:
    """Return the first HTTP(S) URL found in the given text fields."""
    for value in values:
        if not value:
            continue
        match = URL_RE.search(str(value))
        if match:
            return match.group(0).rstrip(".,;)")
    return None


def is_fr_open(status: Any, deadline: Optional[date], today: Optional[date] = None) -> bool:
    """A French aid is open when it is active and has no deadline or a future one."""
    today = today or date.today()
    if str(status).strip() not in {"", "1"}:
        return False
    return deadline is None or deadline >= today


def _read_csv(name: str, base_url: str, timeout: float = 120.0) -> list[dict[str, Any]]:
    url = f"{base_url.rstrip('/')}/{name}.csv"
    response = requests.get(url, timeout=timeout)
    response.raise_for_status()
    response.encoding = "cp1252"
    reader = csv.DictReader(io.StringIO(response.text), delimiter=";")
    rows: list[dict[str, Any]] = []
    for raw in reader:
        # The source files have a trailing empty column and, in a few lookup
        # files, malformed extra columns stored under the ``None`` key.
        row = {
            str(key).strip(): (value or "").strip()
            for key, value in raw.items()
            if key is not None and str(key).strip()
        }
        if row:
            rows.append(row)
    log.info("%s.csv: %d rows", name, len(rows))
    return rows


def normalize_aide(row: Dict[str, Any], ingested_at: str | None = None) -> Dict[str, Any]:
    """Keep the source fields and add the few derived fields staging needs."""
    aid_id = str(row.get("id_aid") or "").strip()
    if not aid_id:
        raise ValueError("French aid row has no id_aid")
    ingested_at = ingested_at or datetime.now(timezone.utc).isoformat()
    url = first_url(
        row.get("complements_sources"),
        row.get("complements_formulaires"),
        row.get("complements_reglements"),
    )
    deadline = parse_fr_date(row.get("date_fin"))
    return {
        **row,
        "id_aid": aid_id,
        "aid_nom": (row.get("aid_nom") or f"Aide {aid_id}").strip(),
        "date_fin": (row.get("date_fin") or "").strip(),
        "date_fin_parsed": deadline.isoformat() if deadline else None,
        "date_validation_parsed": (
            parse_fr_date(row.get("aid_validation")).isoformat()
            if parse_fr_date(row.get("aid_validation"))
            else None
        ),
        "source_url": url or "https://www.aides-entreprises.fr/",
        "is_open_at_ingest": is_fr_open(row.get("status"), deadline),
        "ingested_at": ingested_at,
    }


def _within_window(
    row: Dict[str, Any],
    initial_date: Optional[date],
    today: Optional[date] = None,
) -> bool:
    """Keep aids created within the window, plus permanent/still-open aids.

    ``initial_date`` is compared with ``aid_validation`` (the date the aid was
    validated/published).  Aids validated earlier are still kept when they
    remain open, including permanent schemes without a deadline.
    """
    if initial_date is None:
        return True
    validated = parse_fr_date(row.get("aid_validation"))
    if validated is not None and validated >= initial_date:
        return True
    deadline = parse_fr_date(row.get("date_fin"))
    return is_fr_open(row.get("status"), deadline, today)


@dlt.source(name="fr_aides")
def fr_aides_source(
    base_url: str | None = None,
    initial_date: str | None = None,
    max_items: Optional[int] = None,
    include_lookups: bool = True,
    timeout: float = 120.0,
):
    """Load the French aids snapshot and its lookup tables."""
    base_url = (base_url or config.fr_aides_base_url()).rstrip("/")
    window_start = parse_fr_date(initial_date or config.fr_initial_date())

    @dlt.resource(name="aides", write_disposition="merge", primary_key="id_aid")
    def aides() -> Iterator[Dict[str, Any]]:
        rows = _read_csv("aides", base_url, timeout=timeout)
        # Newest validated first, so ``max_items`` keeps the N newest aids.
        rows.sort(
            key=lambda row: parse_fr_date(row.get("aid_validation")) or date.min,
            reverse=True,
        )
        ingested_at = datetime.now(timezone.utc).isoformat()
        today = date.today()
        loaded = 0
        for row in rows:
            if not _within_window(row, window_start, today):
                continue
            try:
                record = normalize_aide(row, ingested_at)
            except ValueError as exc:
                log.warning("Skipping French aid: %s", exc)
                continue
            yield record
            loaded += 1
            if max_items is not None and loaded >= max_items:
                break
        log.info(
            "aides: %d rows loaded (window from %s, newest first)",
            loaded,
            window_start,
        )

    yield aides

    if include_lookups:
        for name in LOOKUPS:
            def make(cat: str):
                @dlt.resource(
                    name=cat,
                    write_disposition="replace",
                    primary_key=LOOKUP_KEYS[cat],
                )
                def lookup() -> Iterator[Dict[str, Any]]:
                    yield from _read_csv(cat, base_url, timeout=timeout)

                return lookup

            yield make(name)
