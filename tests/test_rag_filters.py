"""Exact metadata filters and derived ingestion metadata (no model, no network)."""

from __future__ import annotations

from datetime import date

from src.rag import dataset
from src.rag.filters import extract_filters, location_where
from src.rag.locations import extract_locations, location_tags_for
from src.rag.retriever import matches
from src.rag.schema import FundingOpportunity
from src.rag.text import contains_phrase, normalize_key


def test_normalize_key_folds_accents_and_punctuation():
    assert normalize_key("Comunitat Valenciana!") == "comunitat valenciana"
    assert normalize_key("Prêt d'honneur") == "pret d honneur"


def test_parse_amount_handles_thousands_and_decimals():
    from src.rag.text import parse_amount

    assert parse_amount("10.000") == 10000.0
    assert parse_amount("1.000.000") == 1000000.0
    assert parse_amount("10,5") == 10.5
    assert parse_amount("15000.0") == 15000.0
    assert parse_amount("Subvention représentant 80 %") is None


def test_contains_phrase_does_not_match_inside_words():
    assert contains_phrase("familia numerosa", "IA") is False
    assert contains_phrase("ayudas de IA para pymes", "IA") is True
    assert contains_phrase("València", "Valencia") is True


def test_location_extraction_adds_parent_region():
    tags = extract_locations("Ayudas para empresas de Valencia")
    assert "valencia" in tags
    assert "comunidad valenciana" in tags

    # Countries are handled by the exact ``country`` field, not location slots.
    assert extract_locations("Ayudas en España") == []


def test_location_tags_for_unknown_value_falls_back_to_normalized_text():
    assert location_tags_for("Comunitat Valenciana") == ["comunidad valenciana"]
    assert location_tags_for("Ciudad Inventada") == ["ciudad inventada"]


def test_extract_filters_ia_in_valencia():
    plan = extract_filters("ayudas de IA para pymes en Valencia")

    assert plan.contains_any["sectors"]
    assert "valencia" in str(plan.location_where)
    assert any("ubicación" in label for label in plan.labels)
    assert any("sector" in label for label in plan.labels)


def test_extract_filters_scalar_fields():
    plan = extract_filters("subvenciones abiertas para pymes en Francia")

    assert {"country": "FR"} in plan.where["$and"]
    assert {"status": "open"} in plan.where["$and"]
    # "abiertas" keeps the default active-only restriction.
    assert plan.active_only is None


def test_extract_filters_amount_range():
    plan = extract_filters("ayudas entre 10.000 y 50.000 euros")

    assert plan.where is not None
    clause = plan.where
    # ``$and`` wraps the range condition.
    parts = clause["$and"] if "$and" in clause else [clause]
    joined = str(parts)
    assert "amount_value" in joined
    assert "10000.0" in joined
    assert "50000.0" in joined


def test_extract_filters_empty_for_generic_query():
    plan = extract_filters("financiación para startups")
    assert plan.is_empty()


def test_relaxations_keep_sector_until_explicitly_allowed():
    plan = extract_filters("ayudas de IA para pymes en Valencia")
    strict = plan.relaxations()
    assert strict[0].relaxed[-1] == "importe/plazo"
    assert strict[-1].relaxed[-1] == "ubicación"
    assert all("sectores/beneficiarios" not in item.relaxed for item in strict)

    broader = plan.relaxations(allow_unrelated_sectors=True)
    assert broader[-1].relaxed[-1] == "sectores/beneficiarios"
    assert broader[-1].contains_any == {}

    legacy = plan.relaxations(keep_sector=False)
    assert legacy[-1].relaxed[-1] == "sectores/beneficiarios"


def test_normalize_where_wraps_multiple_fields():
    from src.rag.filters import normalize_where

    assert normalize_where({"source": "bdns", "status": "open"}) == {
        "$and": [{"source": "bdns"}, {"status": "open"}]
    }
    nested = normalize_where(
        {"$and": [{"source": "bdns", "status": "open"}, {"country": "ES"}]}
    )
    assert nested == {
        "$and": [
            {"$and": [{"source": "bdns"}, {"status": "open"}]},
            {"country": "ES"},
        ]
    }


def test_location_where_checks_geography_and_location_slots():
    clause = location_where(["valencia"])
    text = str(clause)
    assert "geography_1" in text
    assert "location_1" in text


def test_matches_evaluates_location_slot_or_clause():
    clause = location_where(["valencia"])
    assert matches({"location_3": "valencia"}, clause) is True
    assert matches({"geography_2": "valencia"}, clause) is True
    assert matches({"location_1": "madrid"}, clause) is False


def test_metadata_derives_slots_amounts_and_dates():
    record = FundingOpportunity(
        opportunity_id="op-1",
        source="bdns",
        source_id="123",
        title="Ayudas para pymes de la Comunitat Valenciana",
        organization="Generalitat Valenciana",
        sectors=["PROGRAMACIÓN INFORMÁTICA", "INVESTIGACIÓN"],
        beneficiaries=["PYME Y PERSONAS FÍSICAS"],
        geography=["España"],
        amount_text="15000.0",
        currency="EUR",
        deadline=date(2026, 12, 31),
        language="es",
    )

    meta = dataset.metadata(record)

    assert meta["sector_1"] == "programacion informatica"
    assert meta["beneficiary_1"] == "pyme y personas fisicas"
    assert meta["geography_1"] == "espana"
    assert "valencia" in meta["location_tags"]
    assert meta["amount_value"] == 15000.0
    assert meta["deadline_ordinal"] == date(2026, 12, 31).toordinal()


def test_row_derives_country_and_geography_from_source():
    for source, country, geography in (
        ("bdns", "ES", ["España"]),
        ("eu", "EU", ["Unión Europea"]),
        ("fr", "FR", ["France"]),
    ):
        record = dataset._row_to_opportunity(
            {
                "opportunity_id": f"{source}:1",
                "source": source,
                "source_id": "1",
                "title": "Ayudas",
                "country": None,
                "geography": [],
            }
        )
        assert record is not None
        assert record.country == country
        assert record.geography == geography


def test_metadata_parses_thousands_separator():
    record = FundingOpportunity(
        opportunity_id="op-2",
        source="bdns",
        source_id="456",
        title="Convocatoria",
        amount_text="10.000",
    )

    meta = dataset.metadata(record)

    assert meta["amount_value"] == 10000.0


def test_metadata_ignores_prose_amounts():
    record = FundingOpportunity(
        opportunity_id="op-2b",
        source="fr",
        source_id="457",
        title="Subvention",
        amount_text="Subvention représentant 80 % maximum des dépenses éligibles.",
    )

    meta = dataset.metadata(record)

    assert "amount_value" not in meta


def test_metadata_ignores_impossible_deadline():
    record = FundingOpportunity(
        opportunity_id="op-3",
        source="bdns",
        source_id="789",
        title="Convocatoria",
        deadline=date(3112, 10, 20),
    )

    meta = dataset.metadata(record)

    assert "deadline_ordinal" not in meta
