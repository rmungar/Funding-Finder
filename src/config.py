"""Central configuration for Funding Finder.

All paths and environment variables are resolved here so the ingestion
scripts, dbt and the Streamlit app agree on one DuckDB file and one set of
defaults. Values are read at call time (not import time) so tests can point
the app at a temporary database with an environment variable.
"""

from __future__ import annotations

import calendar
import os
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _bool(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "y", "on", "si", "sí"}


def _int(name: str, default: int | None = None) -> int | None:
    value = os.getenv(name)
    if value is None or value.strip() == "":
        return default
    try:
        return int(value)
    except ValueError:
        return default


def funding_db_path() -> Path:
    """Return the single DuckDB file used by ingestion, dbt and the agent."""
    raw = os.getenv("FUNDING_DUCKDB_PATH", str(ROOT / "data" / "funding.duckdb"))
    return Path(raw).expanduser().resolve()


def dbt_dir() -> Path:
    raw = os.getenv("FUNDING_DBT_DIR", str(ROOT / "src" / "dbt"))
    return Path(raw).expanduser().resolve()


def pipelines_dir() -> Path:
    raw = os.getenv("DLT_PIPELINES_DIR", str(ROOT / ".dlt_pipelines"))
    return Path(raw).expanduser().resolve()


def runs_dir() -> Path:
    raw = os.getenv("FUNDING_FINDER_RUNS_DIR", str(ROOT / "data" / "runs"))
    return Path(raw).expanduser().resolve()


def ingestion_runs_dir() -> Path:
    raw = os.getenv("FUNDING_INGESTION_RUNS_DIR", str(ROOT / "data" / "ingestion_runs"))
    return Path(raw).expanduser().resolve()


def _months_ago(months: int) -> date:
    """Return the same day ``months`` months ago, clamped to the month end."""
    today = date.today()
    year = today.year
    month = today.month - months
    while month <= 0:
        month += 12
        year -= 1
    day = min(today.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def initial_date() -> str:
    """Generic first-load window: the last 3 months.

    Used by sources whose full snapshot is cheap (EU, France).  BDNS uses the
    same default even though each call needs one detail request.
    """
    raw = os.getenv("FUNDING_INITIAL_DATE")
    if raw:
        return raw
    return _months_ago(3).isoformat()


def bdns_initial_date() -> str:
    """BDNS first-load window: 3 months by default.

    Three months contains roughly 19k calls and the connector fetches one
    detail per call (~1 hour at 9 req/s).  That keeps the first backfill
    practical while covering the calls a startup can still apply to.
    Override with ``BDNS_INITIAL_DATE`` or ``--initial-date``.
    """
    raw = os.getenv("BDNS_INITIAL_DATE")
    if raw:
        return raw
    return _months_ago(3).isoformat()


def bdns_base_url() -> str:
    return os.getenv(
        "BDNS_BASE_URL", "https://www.infosubvenciones.es/bdnstrans/api"
    ).rstrip("/")


def eu_api_key() -> str:
    return os.getenv("EU_FUNDING_API_KEY", "SEDIA")


def eu_include_tenders() -> bool:
    return _bool("EU_INCLUDE_TENDERS", False)


def eu_statuses() -> tuple[str, ...]:
    """Statuses fetched from the EU search API.

    The API codes are 31094501 (forthcoming), 31094502 (open) and 31094503
    (closed).  The MVP keeps only forthcoming/open calls; closed calls already
    stored become stale and are hidden by the canonical model.
    """
    raw = os.getenv("EU_STATUSES", "31094501,31094502")
    values = tuple(part.strip() for part in raw.split(",") if part.strip())
    return values or ("31094501", "31094502")


def eu_initial_date() -> str:
    """EU first-load window: the last 3 months (by first ingest date).

    The EU search is a snapshot of open/forthcoming calls, so the window only
    limits how far back an opportunity may have been first ingested.
    Override with ``EU_INITIAL_DATE`` or ``--initial-date``.
    """
    raw = os.getenv("EU_INITIAL_DATE")
    if raw:
        return raw
    return initial_date()


def fr_aides_base_url() -> str:
    return os.getenv(
        "FR_AIDES_BASE_URL", "http://data.cquest.org/dge_aides_entreprises"
    ).rstrip("/")


def fr_initial_date() -> str:
    """First-load window for French aids: the last 3 months.

    The French dataset is one CSV snapshot, so the full window is cheap.
    Override with ``FR_INITIAL_DATE`` or ``--initial-date``.
    """
    raw = os.getenv("FR_INITIAL_DATE")
    if raw:
        return raw
    return initial_date()


def stale_after_days() -> int:
    """Rows not seen in this many days are marked stale and hidden from the agent."""
    return _int("FUNDING_STALE_AFTER_DAYS", 30) or 30


def agent_result_limit() -> int:
    return _int("FUNDING_AGENT_RESULT_LIMIT", 25) or 25


def rate_limit() -> float:
    raw = os.getenv("INGESTION_RATE_LIMIT", "9")
    try:
        return float(raw)
    except ValueError:
        return 5.0


def max_items() -> int | None:
    return _int("INGESTION_MAX_ITEMS")


def demo_mode_default() -> bool:
    return _bool("FUNDING_FINDER_DEMO_MODE", False)
