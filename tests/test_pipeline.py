import os
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path
from unittest.mock import patch

import duckdb

from agent.pipeline import CHECKPOINT_1, MOCK_NOTICE, REAL_NOTICE, data_notice, new_run, run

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

ROWS = [
    {
        "opportunity_id": "bdns:1", "source": "bdns", "source_id": "1",
        "title": "Ayudas a la digitalización de pymes",
        "organization": "Ministerio de Industria",
        "description": "Subvenciones para pymes que digitalicen sus procesos.",
        "summary": None, "url": "https://example.org/bdns-1", "country": "ES",
        "geography": ["España"], "opportunity_type": "subvención",
        "status": "open", "is_open": True, "is_upcoming": False,
        "is_permanent": False, "published_at": date(2026, 10, 1),
        "opens_at": date(2026, 10, 1), "deadline": date(2027, 3, 31),
        "last_seen_at": datetime(2026, 11, 20), "ingested_at": datetime(2026, 11, 20),
        "is_stale": False, "amount_text": "1000000", "currency": "EUR",
        "sectors": ["Información y comunicaciones"],
        "beneficiaries": ["PYME Y PERSONAS FÍSICAS"],
        "documents": [], "language": "es",
        "raw_json": '{"finalidad": "Digitalización", "bases_reguladoras": "Bases"}',
    },
    {
        "opportunity_id": "fr:1", "source": "fr", "source_id": "1",
        "title": "Aide à la transition numérique",
        "organization": "Région Test",
        "description": "Soutenir les PME qui se digitalisent.",
        "summary": "PME de moins de 250 salariés", "url": "https://example.org/fr-1",
        "country": "FR", "geography": ["France"], "opportunity_type": "Subvention",
        "status": "open", "is_open": True, "is_upcoming": False,
        "is_permanent": True, "published_at": date(2026, 1, 1),
        "opens_at": None, "deadline": None,
        "last_seen_at": datetime(2026, 11, 20), "ingested_at": datetime(2026, 11, 20),
        "is_stale": False, "amount_text": "5000 EUR", "currency": "EUR",
        "sectors": ["Numérisation"], "beneficiaries": ["PME"], "documents": [],
        "language": "fr",
        "raw_json": (
            '{"aid_benef": "PME de moins de 250 salariés", '
            '"aid_conditions": "Être une PME", '
            '"aid_operations_el": "Achat de logiciels"}'
        ),
    },
    {
        "opportunity_id": "eu:1", "source": "eu", "source_id": "1",
        "title": "EU civic data call", "organization": "Comisión Europea",
        "description": "Applicants must be SMEs established in the EU.",
        "summary": "Civic data for municipalities", "url": "https://example.org/eu-1",
        "country": "EU", "geography": ["Unión Europea"], "opportunity_type": "grant",
        "status": "open", "is_open": True, "is_upcoming": False,
        "is_permanent": False, "published_at": date(2026, 11, 1),
        "opens_at": date(2026, 11, 1), "deadline": date(2027, 2, 1),
        "last_seen_at": datetime(2026, 11, 20), "ingested_at": datetime(2026, 11, 20),
        "is_stale": False, "amount_text": None, "currency": "EUR",
        "sectors": [], "beneficiaries": [], "documents": [], "language": "en",
        "raw_json": "{}",
    },
]


def create_mart(path: Path, rows: list[dict]) -> None:
    con = duckdb.connect(str(path))
    con.execute("create schema marts")
    definitions = ", ".join(f'"{name}" {TYPES[name]}' for name in COLUMNS)
    con.execute(f"create table marts.dim_opportunity ({definitions})")
    placeholders = ", ".join("?" for _ in COLUMNS)
    con.executemany(
        f"insert into marts.dim_opportunity values ({placeholders})",
        [[row[column] for column in COLUMNS] for row in rows],
    )
    con.close()


class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.db_path = self.root / "funding.duckdb"
        self.env = {
            "FUNDING_DUCKDB_PATH": str(self.db_path),
            "FUNDING_FINDER_RUNS_DIR": str(self.root / "runs"),
            "FUNDING_AGENT_RESULT_LIMIT": "10",
        }

    def tearDown(self):
        self.tmp.cleanup()

    def profile(self, location: str = "Valencia, Spain", demo: bool = False) -> dict:
        return {
            "description": "A platform that helps municipalities reuse public data.",
            "sector": "Civic tech",
            "stage": "pre-seed",
            "location": location,
            "budget": "EUR 150,000",
            "demo_mode": demo,
        }

    def test_demo_mode_needs_no_database(self):
        with patch.dict(os.environ, self.env, clear=False):
            state = run(new_run(self.profile(demo=True)))
        self.assertEqual(state.status, "waiting_for_human")
        self.assertEqual(len(state.items), 3)
        self.assertTrue(all(item.is_mock for item in state.items))
        self.assertEqual(state.user_input["data_mode"], "demo")
        self.assertEqual(data_notice(state), MOCK_NOTICE)

    def test_real_mode_maps_country_filters_and_criteria(self):
        create_mart(self.db_path, ROWS)
        with patch.dict(os.environ, self.env, clear=False):
            state = run(new_run(self.profile(location="Valencia, Spain")))
            ids = [item.id for item in state.items]
            self.assertEqual(state.status, "waiting_for_human")
            self.assertIn("bdns:1", ids)
            self.assertIn("eu:1", ids)
            self.assertNotIn("fr:1", ids)
            self.assertEqual(state.user_input["data_mode"], "real")
            self.assertEqual(data_notice(state), REAL_NOTICE)

            bdns = next(item for item in state.items if item.id == "bdns:1")
            self.assertFalse(bdns.is_mock)
            self.assertEqual(bdns.source, "bdns")
            self.assertEqual(bdns.country, "ES")
            self.assertTrue(any("Beneficiarios" in c.text for c in bdns.criteria))

    def test_real_mode_includes_permanent_french_aids(self):
        create_mart(self.db_path, ROWS)
        with patch.dict(os.environ, self.env, clear=False):
            state = run(new_run(self.profile(location="Lyon, France")))
        ids = [item.id for item in state.items]
        self.assertIn("fr:1", ids)
        self.assertIn("eu:1", ids)
        self.assertNotIn("bdns:1", ids)
        french = next(item for item in state.items if item.id == "fr:1")
        self.assertTrue(french.is_permanent)
        self.assertEqual(french.deadline, "Permanente (sin plazo)")

    def test_real_mode_without_database_reports_helpfully(self):
        with patch.dict(os.environ, self.env, clear=False):
            state = run(new_run(self.profile()))
        self.assertEqual(state.status, "error")
        self.assertTrue(
            any("run_weekly.py" in error for error in state.errors),
            state.errors,
        )

    def test_demo_and_real_runs_reach_the_checkpoint(self):
        create_mart(self.db_path, ROWS)
        with patch.dict(os.environ, self.env, clear=False):
            state = run(new_run(self.profile()))
        self.assertEqual(state.step, CHECKPOINT_1)
        self.assertTrue((self.root / "runs").is_dir())


if __name__ == "__main__":
    unittest.main()
