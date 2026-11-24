import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path

import duckdb

from src.funding_finder.storage.repository import OpportunityRepository, RepositoryError

COLUMNS = [
    "opportunity_id", "source", "source_id", "title", "organization",
    "description", "summary", "url", "country", "geography",
    "opportunity_type", "status", "is_open", "is_upcoming", "is_permanent",
    "published_at", "opens_at", "deadline", "last_seen_at", "ingested_at",
    "is_stale", "amount_text", "currency", "sectors", "beneficiaries",
    "documents", "language", "raw_json",
]

TYPES = {
    "opportunity_id": "VARCHAR", "source": "VARCHAR", "source_id": "VARCHAR",
    "title": "VARCHAR", "organization": "VARCHAR", "description": "VARCHAR",
    "summary": "VARCHAR", "url": "VARCHAR", "country": "VARCHAR",
    "geography": "VARCHAR[]", "opportunity_type": "VARCHAR", "status": "VARCHAR",
    "is_open": "BOOLEAN", "is_upcoming": "BOOLEAN", "is_permanent": "BOOLEAN",
    "published_at": "DATE", "opens_at": "DATE", "deadline": "DATE",
    "last_seen_at": "TIMESTAMP", "ingested_at": "TIMESTAMP", "is_stale": "BOOLEAN",
    "amount_text": "VARCHAR", "currency": "VARCHAR", "sectors": "VARCHAR[]",
    "beneficiaries": "VARCHAR[]", "documents": "VARCHAR[]", "language": "VARCHAR",
    "raw_json": "VARCHAR",
}


def row(**overrides):
    base = {
        "opportunity_id": "bdns:1",
        "source": "bdns",
        "source_id": "1",
        "title": "Civic data grant",
        "organization": "City",
        "description": "A grant for public data platforms in municipalities.",
        "summary": None,
        "url": "https://example.org/1",
        "country": "ES",
        "geography": ["España"],
        "opportunity_type": "subvención",
        "status": "open",
        "is_open": True,
        "is_upcoming": False,
        "is_permanent": False,
        "published_at": date(2026, 10, 1),
        "opens_at": date(2026, 10, 1),
        "deadline": date(2027, 1, 1),
        "last_seen_at": datetime(2026, 11, 20),
        "ingested_at": datetime(2026, 11, 20),
        "is_stale": False,
        "amount_text": "50000",
        "currency": "EUR",
        "sectors": ["Civic tech"],
        "beneficiaries": ["PYME"],
        "documents": [],
        "language": "es",
        "raw_json": '{"finalidad": "public data"}',
    }
    base.update(overrides)
    return [base[column] for column in COLUMNS]


class RepositoryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "test.duckdb"
        con = duckdb.connect(str(self.db_path))
        con.execute("create schema marts")
        definitions = ", ".join(f'"{name}" {TYPES[name]}' for name in COLUMNS)
        con.execute(f"create table marts.dim_opportunity ({definitions})")
        placeholders = ", ".join("?" for _ in COLUMNS)
        con.executemany(
            f"insert into marts.dim_opportunity values ({placeholders})",
            [
                row(),
                row(
                    opportunity_id="bdns:2", source_id="2", title="Health grant",
                    sectors=["Health"], description="Health innovation for SMEs.",
                ),
                row(
                    opportunity_id="eu:1", source="eu", source_id="1",
                    title="EU civic call", country="EU", geography=["Unión Europea"],
                    sectors=[], deadline=date(2027, 3, 1),
                ),
                row(
                    opportunity_id="fr:1", source="fr", source_id="1",
                    title="Aide permanente", country="FR", geography=["France"],
                    status="open", deadline=None, is_permanent=True,
                ),
                row(
                    opportunity_id="bdns:3", source_id="3", title="Closed grant",
                    status="closed", is_open=False, deadline=date(2025, 1, 1),
                ),
                row(
                    opportunity_id="bdns:4", source_id="4", title="Stale grant",
                    is_stale=True, last_seen_at=datetime(2025, 1, 1),
                ),
                row(
                    opportunity_id="bdns:5", source_id="5", title="Upcoming grant",
                    description="", sectors=[], beneficiaries=[],
                    status="upcoming", is_open=False, is_upcoming=True,
                    deadline=date(2027, 6, 1),
                ),
            ],
        )
        con.close()

    def tearDown(self):
        self.tmp.cleanup()

    def test_available_and_get(self):
        repo = OpportunityRepository(self.db_path)
        self.assertTrue(repo.available())
        record = repo.get("bdns:1")
        self.assertIsNotNone(record)
        self.assertEqual(record.source, "bdns")
        self.assertEqual(record.sectors, ["Civic tech"])
        self.assertEqual(record.raw["finalidad"], "public data")
        self.assertIsNone(repo.get("missing"))

    def test_search_filters_country_status_and_staleness(self):
        repo = OpportunityRepository(self.db_path)
        records = repo.search(
            {"location": "Valencia, Spain", "sector": "Civic tech",
             "description": "public data platform"},
            limit=10,
        )
        ids = [record.opportunity_id for record in records]
        self.assertIn("bdns:1", ids)
        self.assertIn("eu:1", ids)
        self.assertIn("bdns:5", ids)       # upcoming is included by default
        self.assertNotIn("fr:1", ids)      # France is not served by a Spain profile
        self.assertNotIn("bdns:3", ids)    # closed
        self.assertNotIn("bdns:4", ids)    # stale
        self.assertEqual(ids[0], "bdns:1")  # keyword score puts civic first

    def test_search_can_exclude_upcoming_and_respect_limit(self):
        repo = OpportunityRepository(self.db_path)
        records = repo.search(
            {"location": "Spain"}, include_upcoming=False, limit=1
        )
        self.assertEqual(len(records), 1)
        self.assertNotEqual(records[0].status, "upcoming")

    def test_search_france_includes_french_and_eu(self):
        repo = OpportunityRepository(self.db_path)
        records = repo.search({"location": "Lyon, France"}, limit=10)
        ids = [record.opportunity_id for record in records]
        self.assertIn("fr:1", ids)
        self.assertIn("eu:1", ids)
        self.assertNotIn("bdns:1", ids)
        # National source first, then EU: a French profile still sees French aids.
        self.assertEqual(ids[0], "fr:1")

    def test_stats_counts_sources_and_stale(self):
        repo = OpportunityRepository(self.db_path)
        stats = repo.stats()
        total = sum(item["n"] for item in stats)
        stale = sum(item["stale"] for item in stats)
        self.assertEqual(total, 7)
        self.assertEqual(stale, 1)

    def test_missing_database_raises_clear_error(self):
        repo = OpportunityRepository(Path(self.tmp.name) / "missing.duckdb")
        self.assertFalse(repo.available())
        with self.assertRaises(RepositoryError):
            repo.search({"location": "Spain"})


if __name__ == "__main__":
    unittest.main()
