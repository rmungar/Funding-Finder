import os
import unittest
from datetime import date, timedelta
from unittest import mock

from run_weekly import source_initial_date
from src.funding_finder import config
from src.funding_finder.extraction.bdns_dlt import is_open, parse_date
from src.funding_finder.extraction.eu_dlt import normalize_result
from src.funding_finder.extraction.fr_dlt import (
    first_url,
    is_fr_open,
    normalize_aide,
    parse_fr_date,
)
from src.funding_finder.storage.repository import (
    countries_for_location,
    profile_terms,
)


class IngestionWindowTests(unittest.TestCase):
    def test_default_windows_differ_by_source(self):
        with mock.patch.dict(os.environ):
            for key in ("BDNS_INITIAL_DATE", "FR_INITIAL_DATE", "FUNDING_INITIAL_DATE"):
                os.environ.pop(key, None)
            self.assertEqual(
                config.bdns_initial_date(), config._months_ago(6).isoformat()
            )
            self.assertEqual(
                config.fr_initial_date(), config._months_ago(24).isoformat()
            )
            self.assertEqual(
                source_initial_date("bdns"), config._months_ago(6).isoformat()
            )
            self.assertEqual(
                source_initial_date("fr"), config._months_ago(24).isoformat()
            )
            self.assertIsNone(source_initial_date("eu"))

    def test_explicit_date_overrides_both_sources(self):
        self.assertEqual(
            source_initial_date("bdns", "2024-11-23"), "2024-11-23"
        )
        self.assertEqual(
            source_initial_date("fr", "2024-11-23"), "2024-11-23"
        )

    def test_months_ago_clamps_to_month_end(self):
        class FakeDate(date):
            @classmethod
            def today(cls):
                return date(2026, 3, 31)

        with mock.patch("src.funding_finder.config.date", FakeDate):
            self.assertEqual(config._months_ago(1), date(2026, 2, 28))


class BdnsHelpersTests(unittest.TestCase):
    def test_parse_date_accepts_iso_spanish_and_epoch(self):
        self.assertEqual(parse_date("2026-11-22T10:00:00"), date(2026, 11, 22))
        self.assertEqual(parse_date("22/11/2026"), date(2026, 11, 22))
        self.assertEqual(parse_date(1_700_000_000_000), date(2023, 11, 14))
        self.assertIsNone(parse_date("not a date"))

    def test_is_open_respects_abierto_flag(self):
        today = date(2026, 11, 22)
        self.assertFalse(is_open({"abierto": False, "fechaFinSolicitud": "2027-01-01"}, today))
        self.assertTrue(is_open({"abierto": True}, today))
        self.assertFalse(is_open({"fechaFinSolicitud": "2026-01-01"}, today))
        self.assertTrue(is_open({"fechaFinSolicitud": "2027-01-01"}, today))

    def test_is_open_without_deadline_uses_receipt_window(self):
        today = date(2026, 11, 22)
        self.assertTrue(is_open({"fechaRecepcion": "2026-11-01"}, today))
        self.assertFalse(is_open({"fechaRecepcion": "2025-01-01"}, today))


class FranceHelpersTests(unittest.TestCase):
    def test_parse_fr_date_handles_zero_date(self):
        self.assertIsNone(parse_fr_date("0000-00-00 00:00:00"))
        self.assertEqual(parse_fr_date("2027-12-31 00:00:00"), date(2027, 12, 31))
        self.assertEqual(parse_fr_date("31/12/2027"), date(2027, 12, 31))

    def test_is_fr_open(self):
        today = date(2026, 11, 22)
        self.assertTrue(is_fr_open("1", None, today))
        self.assertTrue(is_fr_open("1", date(2027, 1, 1), today))
        self.assertFalse(is_fr_open("1", date(2026, 1, 1), today))
        self.assertFalse(is_fr_open("0", None, today))

    def test_first_url_and_normalize_aide(self):
        row = {
            "id_aid": "123",
            "aid_nom": "Aide test",
            "date_fin": "0000-00-00 00:00:00",
            "status": "1",
            "complements_sources": "Voir https://example.gouv.fr/aide. Fin.",
        }
        record = normalize_aide(row)
        self.assertEqual(record["id_aid"], "123")
        self.assertIsNone(record["date_fin_parsed"])
        self.assertEqual(record["source_url"], "https://example.gouv.fr/aide")
        self.assertTrue(record["is_open_at_ingest"])
        self.assertEqual(first_url("no url"), None)

    def test_normalize_aide_requires_id(self):
        with self.assertRaises(ValueError):
            normalize_aide({"aid_nom": "missing id"})


class EuHelpersTests(unittest.TestCase):
    def test_normalize_result_adds_freshness_and_country(self):
        row = normalize_result({
            "reference": "call-1",
            "metadata": {"title": ["Funding call"], "status": ["31094502"]},
        })
        self.assertEqual(row["country"], "EU")
        self.assertEqual(row["opportunity_type"], "grant")
        self.assertTrue(row["last_seen_at"])
        self.assertFalse(row["is_permanent"])


class RepositoryHelpersTests(unittest.TestCase):
    def test_countries_for_location(self):
        self.assertEqual(countries_for_location("Valencia, Spain"), ("ES", "EU"))
        self.assertEqual(countries_for_location("Lyon, France"), ("FR", "EU"))
        self.assertEqual(countries_for_location("Europe"), ("ES", "FR", "EU"))
        self.assertEqual(countries_for_location(""), ("ES", "FR", "EU"))

    def test_profile_terms_remove_stopwords(self):
        terms = profile_terms({
            "sector": "Civic tech",
            "description": "A platform that helps small municipalities reuse public data.",
            "stage": "pre-seed",
        })
        self.assertIn("civic", terms)
        self.assertIn("municipalities", terms)
        self.assertNotIn("platform", terms)


if __name__ == "__main__":
    unittest.main()
