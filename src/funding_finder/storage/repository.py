"""Read-only repository over the canonical DuckDB mart.

The agent never talks to dlt or to a source API.  It asks this repository for
open opportunities that fit the founder's country and, optionally, ranks them
by keyword overlap with the profile.  Keeping the query here means the agent,
the Streamlit app and the tests all share the same filtering rules.
"""

from __future__ import annotations

import json
import re
import unicodedata
from datetime import date
from pathlib import Path
from typing import Any, Sequence

from src.funding_finder import config
from src.funding_finder.models import OpportunityRecord

TABLE = "marts.dim_opportunity"
_MAX_DATE = date.max

# Country code in the mart -> source code.  Used to interleave results so a
# French profile still sees French aids (often without a deadline) next to the
# EU calls, instead of the EU calls filling the whole limit.
SOURCE_FOR_COUNTRY = {"ES": "bdns", "FR": "fr", "EU": "eu"}

COLUMNS = (
    "opportunity_id, source, source_id, title, organization, description, summary, url, "
    "country, geography, opportunity_type, status, is_open, is_upcoming, is_permanent, "
    "published_at, opens_at, deadline, last_seen_at, ingested_at, is_stale, "
    "amount_text, currency, sectors, beneficiaries, documents, language, raw_json"
)

_STOPWORDS = {
    "the", "and", "for", "with", "from", "that", "this", "our", "your", "their",
    "platform", "startup", "company", "project", "help", "helps", "using", "based",
    "small", "public", "data", "solutions", "solution", "services", "service",
    "de", "la", "el", "los", "las", "un", "una", "unos", "unas", "del", "con",
    "para", "por", "que", "como", "más", "mas", "sus", "les", "des", "une",
    "dans", "pour", "avec", "sur", "aux", "est", "sont",
}

_COUNTRY_HINTS = {
    "FR": ("france", "francia", "french", "français", "francais", "paris", "lyon",
           "marseille", "toulouse", "bordeaux", "lille", "nantes"),
    "ES": ("spain", "espana", "españa", "spanish", "español", "valencia", "madrid",
           "barcelona", "sevilla", "bilbao", "malaga", "málaga", "zaragoza",
           "galicia", "andalucia", "andalucía", "cataluna", "cataluña"),
}
_EU_HINTS = ("eu", "europe", "europa", "european union", "union europea",
             "unión europea", "ue")


class RepositoryError(RuntimeError):
    """Raised when the canonical database or mart is not available."""


def _norm(value: Any) -> str:
    text = unicodedata.normalize("NFKD", str(value or ""))
    return text.encode("ascii", "ignore").decode().lower().strip()


def _as_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [str(item) for item in value if item not in (None, "")]
    if isinstance(value, tuple):
        return [str(item) for item in value if item not in (None, "")]
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return []
        if text.startswith("["):
            try:
                parsed = json.loads(text)
                if isinstance(parsed, list):
                    return [str(item) for item in parsed if item not in (None, "")]
            except json.JSONDecodeError:
                pass
        return [part.strip() for part in text.split(",") if part.strip()]
    return [str(value)]


def countries_for_location(location: str) -> tuple[str, ...]:
    """Map a free-text location to the countries that can serve it.

    EU calls are open to Spanish and French entities, so they are included
    with both national sources.  Unknown locations do not filter anything.
    """
    text = _norm(location)
    if any(hint in text for hint in _COUNTRY_HINTS["FR"]):
        return ("FR", "EU")
    if any(hint in text for hint in _COUNTRY_HINTS["ES"]):
        return ("ES", "EU")
    if any(hint in text for hint in _EU_HINTS):
        return ("ES", "FR", "EU")
    return ("ES", "FR", "EU")


def profile_terms(profile: dict[str, Any]) -> list[str]:
    """Return useful lowercase keywords from the profile, without stopwords."""
    parts = [
        profile.get("sector", ""),
        profile.get("description", ""),
        profile.get("stage", ""),
    ]
    text = _norm(" ".join(str(part or "") for part in parts))
    terms: list[str] = []
    for token in re.findall(r"[a-z0-9][a-z0-9-]{2,}", text):
        if token in _STOPWORDS or token in terms:
            continue
        terms.append(token)
    return terms


class OpportunityRepository:
    """Read-only access to ``marts.dim_opportunity``."""

    def __init__(self, db_path: str | Path | None = None):
        self.db_path = Path(db_path) if db_path is not None else config.funding_db_path()

    # ------------------------------------------------------------------ setup
    def _connect(self):
        if not self.db_path.is_file():
            raise RepositoryError(
                f"No existe la base de datos {self.db_path}. "
                "Ejecuta `python run_weekly.py` o activa el modo demo."
            )
        try:
            import duckdb
        except ImportError as exc:  # pragma: no cover
            raise RepositoryError("Falta el paquete duckdb.") from exc
        return duckdb.connect(str(self.db_path), read_only=True)

    def available(self) -> bool:
        """True when the canonical mart exists and can be queried."""
        if not self.db_path.is_file():
            return False
        try:
            con = self._connect()
        except Exception:
            return False
        try:
            row = con.execute(
                "select count(*) from information_schema.tables "
                "where table_schema = 'marts' and table_name = 'dim_opportunity'"
            ).fetchone()
            return bool(row and row[0])
        except Exception:
            return False
        finally:
            con.close()

    # ------------------------------------------------------------------ reads
    def get(self, opportunity_id: str) -> OpportunityRecord | None:
        con = self._connect()
        try:
            cursor = con.execute(
                f"select {COLUMNS} from {TABLE} where opportunity_id = ?",
                [opportunity_id],
            )
            row = cursor.fetchone()
            if row is None:
                return None
            return self._to_record(dict(zip([d[0] for d in cursor.description], row)))
        finally:
            con.close()

    def search(
        self,
        profile: dict[str, Any],
        limit: int | None = None,
        include_upcoming: bool = True,
        include_stale: bool = False,
    ) -> list[OpportunityRecord]:
        """Return open (and optionally upcoming) opportunities for a profile.

        Country is a hard filter.  Keyword overlap only affects ordering: a
        weak match is still shown rather than silently hidden.
        """
        limit = limit or config.agent_result_limit()
        statuses = ("open", "upcoming") if include_upcoming else ("open",)
        countries = countries_for_location(str(profile.get("location", "")))

        con = self._connect()
        try:
            placeholders = ", ".join("?" for _ in countries)
            status_placeholders = ", ".join("?" for _ in statuses)
            stale_clause = "" if include_stale else "and is_stale = false"
            sql = (
                f"select {COLUMNS} from {TABLE} "
                f"where status in ({status_placeholders}) "
                f"and country in ({placeholders}) {stale_clause} "
                "order by deadline nulls last"
            )
            cursor = con.execute(sql, [*statuses, *countries])
            columns = [d[0] for d in cursor.description]
            rows = [dict(zip(columns, row)) for row in cursor.fetchall()]
        finally:
            con.close()

        records = [self._to_record(row) for row in rows]
        terms = profile_terms(profile)
        if terms:
            records.sort(
                key=lambda record: (
                    -self._score(record, terms),
                    record.deadline or _MAX_DATE,
                )
            )
        return self._interleave_by_country(records, countries, limit)

    @staticmethod
    def _interleave_by_country(
        records: Sequence[OpportunityRecord],
        countries: Sequence[str],
        limit: int,
    ) -> list[OpportunityRecord]:
        """Alternate national sources and EU so no source fills the whole list.

        Records keep their keyword/deadline order inside each source; only the
        final interleaving changes.  A France profile therefore starts with a
        French aid, then an EU call, and so on.
        """
        buckets: dict[str, list[OpportunityRecord]] = {}
        for record in records:
            buckets.setdefault(record.source, []).append(record)

        order = [SOURCE_FOR_COUNTRY[country] for country in countries]
        selected: list[OpportunityRecord] = []
        while len(selected) < limit and any(buckets.values()):
            progressed = False
            for source in order:
                bucket = buckets.get(source)
                if not bucket:
                    continue
                selected.append(bucket.pop(0))
                progressed = True
                if len(selected) >= limit:
                    break
            if not progressed:
                break
        return selected

    def stats(self) -> list[dict[str, Any]]:
        """Counts by source and status, including stale rows."""
        con = self._connect()
        try:
            cursor = con.execute(
                f"""
                select source, status, count(*) as n,
                       count(*) filter (where is_stale) as stale
                from {TABLE}
                group by source, status
                order by source, status
                """
            )
            columns = [d[0] for d in cursor.description]
            return [dict(zip(columns, row)) for row in cursor.fetchall()]
        finally:
            con.close()

    # ---------------------------------------------------------------- mapping
    @staticmethod
    def _score(record: OpportunityRecord, terms: Sequence[str]) -> int:
        title = _norm(record.title)
        sectors = _norm(" ".join(record.sectors))
        beneficiaries = _norm(" ".join(record.beneficiaries))
        description = _norm((record.description or "") + " " + (record.summary or ""))
        score = 0
        for term in terms:
            if term in title:
                score += 3
            if term in sectors:
                score += 3
            if term in beneficiaries:
                score += 1
            if term in description:
                score += 1
        return score

    @staticmethod
    def _to_record(row: dict[str, Any]) -> OpportunityRecord:
        raw = row.get("raw_json")
        if isinstance(raw, str) and raw.strip():
            try:
                raw = json.loads(raw)
            except json.JSONDecodeError:
                raw = {"raw": raw}
        elif not isinstance(raw, dict):
            raw = None

        data = {
            **row,
            "geography": _as_list(row.get("geography")),
            "sectors": _as_list(row.get("sectors")),
            "beneficiaries": _as_list(row.get("beneficiaries")),
            "documents": _as_list(row.get("documents")),
            "raw": raw,
        }
        return OpportunityRecord.model_validate(data)
