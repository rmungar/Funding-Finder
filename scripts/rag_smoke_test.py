#!/usr/bin/env python3
"""End-to-end check for the RAG layer.

Run from the repository root::

    python scripts/rag_smoke_test.py                 # 25 records, temp index
    python scripts/rag_smoke_test.py --limit 100
    python scripts/rag_smoke_test.py --index-dir data/rag_index   # reuse index

The script first runs model-free checks (normalization, chunking, filters) and
then, unless ``--unit-only`` is passed, builds a small index from the Hugging
Face parquet, runs a hybrid search, an extractive answer and the agent bridge.

The first run with `RAG_EMBEDDING_BACKEND=openrouter` (the default) only needs
`OPENROUTER_API_KEY`; with the `local` backend it downloads the Qwen3 embedding
model (~1.2 GB) and later runs reuse the Hugging Face cache.
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
import tempfile
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.rag import config  # noqa: E402
from src.rag.chunking import RegexTokenizer, chunk_opportunity  # noqa: E402
from src.rag.dataset import FundingOpportunity, is_active  # noqa: E402
from src.rag.retriever import matches  # noqa: E402

PROFILE = {
    "description": "Plataforma de IA que ayuda a pequeños municipios a reutilizar datos públicos.",
    "sector": "Civic tech / inteligencia artificial",
    "stage": "pre-seed",
    "location": "Valencia, Spain",
    "budget": "EUR 150,000",
}


def _record(**overrides) -> FundingOpportunity:
    base = dict(
        opportunity_id="test:1",
        source="bdns",
        source_id="1",
        title="Ayudas para digitalización de pymes",
        organization="Ayuntamiento de Valencia",
        description="Subvención para proyectos de transformación digital.",
        summary="Digitalización",
        url="https://example.org/call/1",
        deadline=date.today() + timedelta(days=30),
        sectors=["Tecnología"],
        beneficiaries=["PYME"],
        is_open=True,
    )
    base.update(overrides)
    return FundingOpportunity(**base)


def unit_checks() -> None:
    """Checks that do not need a model or a network connection."""
    tokenizer = RegexTokenizer()

    record = _record()
    chunks = chunk_opportunity(
        record,
        encode=tokenizer.encode,
        decode=tokenizer.decode,
        max_tokens=40,
        overlap=5,
    )
    assert chunks, "the record produced no chunks"
    assert all(chunk.text.strip() for chunk in chunks)
    assert chunks[0].metadata["opportunity_id"] == "test:1"
    assert chunks[0].metadata["is_active"] is True
    assert chunks[0].id.startswith("test:1::")

    expired = _record(deadline=date.today() - timedelta(days=1))
    assert is_active(expired) is False, "an expired call must be inactive"
    closed = _record(status="cerrada", is_open=None)
    assert is_active(closed) is False, "a closed status must be inactive"

    metadata = chunks[0].metadata
    assert matches(metadata, {"source": "bdns"})
    assert not matches(metadata, {"source": "eu"})
    assert matches(metadata, {"$and": [{"source": "bdns"}, {"is_active": True}]})
    assert matches(metadata, {"$or": [{"source": "eu"}, {"source": "bdns"}]})

    # Derived metadata: list slots, location tags and numeric ranges.
    assert metadata.get("sector_1") == "tecnologia"
    assert metadata.get("beneficiary_1") == "pyme"
    assert "valencia" in str(metadata.get("location_tags") or "")

    from src.rag.filters import extract_filters

    plan = extract_filters("ayudas de IA en Valencia")
    assert plan.contains_any.get("sectors"), "IA must map to sector terms"
    assert "valencia" in str(plan.location_where), "Valencia must be exact"
    print("[ok] unit checks (chunking, freshness, metadata filters, query filters)")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=25)
    parser.add_argument("--index-dir", default=None)
    parser.add_argument("--unit-only", action="store_true")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO if args.verbose else logging.WARNING,
        format="%(levelname)s %(name)s: %(message)s",
    )

    unit_checks()
    if args.unit_only:
        return 0

    from src.rag.ingest import ingest
    from src.rag.service import RagService

    if args.index_dir:
        index_dir = Path(args.index_dir).resolve()
        rebuild = False
    else:
        index_dir = Path(tempfile.mkdtemp(prefix="funding-rag-"))
        rebuild = True

    # Deterministic answers: never call an LLM in the smoke test.
    os.environ["RAG_LLM_MODEL"] = ""

    print(f"\n-> Indexing {args.limit} records into {index_dir}", flush=True)
    stats = ingest(limit=args.limit, index_dir=index_dir, rebuild=rebuild)
    assert stats.chunks > 0, "no chunks were produced"
    if not args.index_dir:
        assert stats.indexed == stats.chunks, "not every chunk was indexed"

    service = RagService(index_dir=index_dir)
    assert service.available(), "the index reports zero chunks"

    question = "¿Hay subvenciones para digitalizar un ayuntamiento o una pyme?"
    hits = service.search(question, k=5)
    assert hits, "hybrid search returned no hits"
    print(f"[ok] search: {len(hits)} hits, first = {hits[0].title!r}")

    filtered = service.search(question, k=5, where={"source": "bdns"})
    assert all(hit.metadata.get("source") == "bdns" for hit in filtered)
    print(f"[ok] metadata filter: {len(filtered)} bdns hits")

    answer = service.ask(question, k=3)
    assert answer.answer.strip(), "empty answer"
    assert answer.citations, "the answer has no citations"
    assert answer.model is None, "the smoke test must use the extractive fallback"
    print("[ok] extractive answer with citations")

    from agent.rag_bridge import build_opportunities

    opportunities = build_opportunities(PROFILE, limit=3, service=service)
    assert opportunities, "the bridge returned no opportunities"
    assert all(not item.is_mock for item in opportunities)
    assert all(
        criterion.verdict == "unclear"
        for item in opportunities
        for criterion in item.criteria
    ), "extraction must not claim eligibility before matching"
    print(f"[ok] agent bridge: {len(opportunities)} real opportunities")

    print("\nAll RAG checks passed.")
    if not args.index_dir:
        print(f"Temp index: {index_dir} (delete it when you are done).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
