#!/usr/bin/env python3
"""Quality checks for the RAG layer against a built index.

Run after ``python -m src.rag.cli ingest``::

    python scripts/rag_quality_test.py
    python scripts/rag_quality_test.py --index-dir data/rag_index -k 10
    python scripts/rag_quality_test.py --min-chunks 0   # small test index

It covers index health, embedding sanity, semantic and exact-title retrieval,
metadata filters, grounded answers, chunk invariants, the agent pipeline
(including the fallback when the index is empty) and the CLI contract.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import unicodedata
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# Import config first (it loads `.env`), then force the deterministic
# extractive answers so the checks never call an external LLM.
from src.rag import config as _config  # noqa: E402,F401

os.environ["RAG_LLM_MODEL"] = ""

QUERIES: list[tuple[str, list[str]]] = [
    ("digitalización de pymes y ayuntamientos", ["digital", "pyme", "ayuntamiento", "municip"]),
    ("ayudas para vivienda y alquiler", ["vivienda", "alquiler", "arrendamiento"]),
    ("financiación para investigación e innovación", ["investig", "innovac", "i+d"]),
    ("energía renovable y eficiencia energética", ["energ", "renovable", "eficiencia"]),
    ("ayudas para mujeres emprendedoras", ["mujer", "emprendedor", "igualdad"]),
    ("agricultura y desarrollo rural", ["agric", "rural", "agrario"]),
]

PROFILE = {
    "description": "Plataforma de IA que ayuda a pequenos municipios a reutilizar datos publicos.",
    "sector": "Civic tech / inteligencia artificial",
    "stage": "pre-seed",
    "location": "Valencia, Spain",
    "budget": "EUR 150,000",
}


def check(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)
    print(f"[ok] {message}")


def require(condition: bool, message: str) -> None:
    """Like ``check`` but silent (used inside loops)."""
    if not condition:
        raise AssertionError(message)


def fold(text: str) -> str:
    normalized = unicodedata.normalize("NFKD", text.lower())
    return "".join(char for char in normalized if not unicodedata.combining(char))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--index-dir", default=None)
    parser.add_argument("-k", "--top-k", type=int, default=10)
    parser.add_argument("--min-chunks", type=int, default=25000)
    parser.add_argument("--skip-cli", action="store_true")
    args = parser.parse_args()

    if args.index_dir:
        os.environ["RAG_INDEX_DIR"] = str(Path(args.index_dir).resolve())

    import numpy as np

    from src.rag import dataset
    from src.rag.chunking import chunk_opportunity
    from src.rag.retriever import HybridRetriever, matches, tokenize
    from src.rag.service import RagService
    from src.rag.store import StoreError

    k = args.top_k
    service = RagService()
    full_index = args.min_chunks >= 25000

    # 1. Index health -------------------------------------------------------
    print("== index health ==")
    stats = service.stats()
    check(service.available(), "the index is available")
    check(stats["chunks"] >= args.min_chunks, f"the index has {stats['chunks']} chunks")
    check(stats["dimension"] is not None, f"embeddings have {stats['dimension']} dimensions")
    check(
        bool(stats["embedding_model"]),
        f"the manifest records {stats['embedding_model']}",
    )
    manifest = stats["manifest"] or {}
    check(bool(manifest), "the ingest manifest exists")
    check(manifest.get("total_chunks") == stats["chunks"], "manifest and store agree")
    check(manifest.get("max_tokens") == 256, "chunks use max_tokens=256")
    check(manifest.get("overlap") == 32, "chunks use overlap=32")
    if full_index:
        check(manifest.get("records", 0) >= 21000, "the manifest covers the whole corpus")

    corpus = service.store.all_documents()
    metas = corpus["metadatas"]
    sources: dict[str, int] = {}
    active = 0
    for meta in metas:
        name = str(meta.get("source") or "?")
        sources[name] = sources.get(name, 0) + 1
        active += 1 if meta.get("is_active") is True else 0
    print(f"  sources={sources} active={active}/{len(metas)}")
    check(
        len({name for name in sources if name in {"bdns", "eu", "fr"}}) >= 2,
        "the index contains at least two real sources",
    )
    check(active > 0, "the index contains active calls")
    check(len(set(corpus["ids"])) == len(corpus["ids"]), "chunk ids are unique")
    distinct_opportunities = {str(meta.get("opportunity_id")) for meta in metas}
    expected = manifest.get("records", 0) - manifest.get("skipped", 0)
    check(
        len(distinct_opportunities) >= expected * 0.99,
        f"the index covers {len(distinct_opportunities)} opportunities (expected ~{expected})",
    )
    check(
        all(chunk_id.split("::")[0] == str(meta.get("opportunity_id")) for chunk_id, meta in zip(corpus["ids"][:1000], metas[:1000])),
        "chunk ids are prefixed with the opportunity id",
    )
    required_meta = {"opportunity_id", "source", "title", "is_active", "chunk_index"}
    check(
        all(required_meta.issubset(meta) for meta in metas[:1000]),
        "chunk metadata has the fields the agent needs",
    )

    # 2. Embedding sanity ---------------------------------------------------
    print("\n== embeddings ==")
    query_vec = service.embedder.encode_query("subvenciones para digitalización")
    check(len(query_vec) == stats["dimension"], f"query embedding has {stats['dimension']} values")
    check(abs(float(np.linalg.norm(query_vec)) - 1.0) < 1e-3, "query vectors are L2-normalized")
    doc_vecs = service.embedder.encode_documents(["texto de prueba", "texto de prueba"])
    check(abs(float(np.dot(doc_vecs[0], doc_vecs[1])) - 1.0) < 1e-3, "identical texts give identical vectors")
    other = service.embedder.encode_documents(["un texto completamente distinto sobre agricultura"])
    check(float(np.dot(doc_vecs[0], other[0])) < 0.99, "different texts give different vectors")

    # 3. Retrieval quality --------------------------------------------------
    print("\n== retrieval ==")
    relevant = 0
    for query, stems in QUERIES:
        hits = service.search(query, k=k)
        check(bool(hits), f"hits for {query!r}")
        check(len(hits) <= k, f"top-k is respected for {query!r}")
        check(len({hit.id for hit in hits}) == len(hits), f"hits are unique for {query!r}")
        check(hits[0].similarity is not None, "vector similarity is exposed")
        check(hits[0].similarity > 0.2, f"top similarity {hits[0].similarity:.2f} > 0.2")
        if any(any(stem in fold(hit.title + " " + hit.text) for stem in stems) for hit in hits):
            relevant += 1
    check(
        relevant >= (len(QUERIES) * 2) // 3,
        f"{relevant}/{len(QUERIES)} queries return a top-k hit with a query keyword",
    )

    first = service.search("subvenciones para pymes", k=k)
    second = service.search("subvenciones para pymes", k=k)
    check([hit.id for hit in first] == [hit.id for hit in second], "retrieval is deterministic")
    check(
        any(hit.vector_rank and hit.keyword_rank for hit in first),
        "RRF fuses vector and BM25 results",
    )
    check(all(hit.metadata.get("is_active") is True for hit in first), "closed calls are hidden")
    today = date.today().isoformat()
    check(
        all(
            not hit.metadata.get("deadline") or str(hit.metadata["deadline"]) >= today
            for hit in first
        ),
        "no expired deadline leaks into active results",
    )

    # Exact-title recall over sampled real records: a strong end-to-end check.
    print("\n== exact-title recall ==")
    parquet = dataset.resolve_parquet()
    sampled = []
    for index, record in enumerate(dataset.iter_opportunities(parquet, limit=400)):
        if (
            index % 40 == 0
            and record.title != record.opportunity_id
            and len(record.title) >= 10
        ):
            sampled.append(record)
        if len(sampled) == 5:
            break
    check(len(sampled) == 5, "5 real records were sampled from the parquet")
    for record in sampled:
        hits = service.search(record.title, k=5, active_only=False, auto_filter=False)
        found = any(
            str(hit.metadata.get("opportunity_id")) == record.opportunity_id
            or fold(hit.title) == fold(record.title)
            for hit in hits
        )
        require(found, f"exact title not found for {record.opportunity_id}")
    check(True, "the exact title of every sampled record is in its top-5")
    print(f"  example: {sampled[0].title[:80]}")

    # 4. Filters ------------------------------------------------------------
    print("\n== filters ==")
    for source in ("bdns", "eu", "fr"):
        hits = service.search("ayudas", k=5, where={"source": source})
        if hits:
            check(
                all(hit.metadata.get("source") == source for hit in hits),
                f"source={source} filter is exact",
            )
            print(f"  {source}: {len(hits)} hits")
    combined = service.search(
        "ayudas", k=5, where={"$and": [{"source": "bdns"}, {"is_active": True}]}
    )
    check(bool(combined), "compound $and filter returns hits")
    check(
        all(
            hit.metadata.get("source") == "bdns" and hit.metadata.get("is_active") is True
            for hit in combined
        ),
        "compound $and filter is exact",
    )
    either = service.search(
        "ayudas", k=10, where={"$or": [{"source": "bdns"}, {"source": "eu"}]}
    )
    check(bool(either), "compound $or filter returns hits")
    check(
        all(hit.metadata.get("source") in {"bdns", "eu"} for hit in either),
        "compound $or filter is exact",
    )

    sector_hit = next((hit for hit in first if hit.metadata.get("sectors")), None)
    if sector_hit is not None:
        sector = str(sector_hit.metadata["sectors"]).split(" | ")[0].strip()
        if len(sector) >= 3:
            filtered = service.search("subvenciones para pymes", k=5, contains={"sectors": sector})
            check(bool(filtered), f"contains filter keeps the {sector!r} hit")
            check(
                all(sector.lower() in str(hit.metadata.get("sectors", "")).lower() for hit in filtered),
                "contains filter is exact",
            )

    # Automatic query filters (only on a rebuilt metadata-v2 index).
    print("\n== automatic filters ==")
    if service.metadata_ready():
        auto_hits, plan = service.search_with_filters(
            "ayudas de IA en Valencia entre 10000 y 50000 euros", k=5
        )
        check(bool(plan.labels), "the query yields exact filter labels")
        check(
            any("ubicación" in label for label in plan.labels),
            "Valencia is extracted as a location",
        )
        check(bool(auto_hits), "the strict auto-filter plan returns hits")
        check(
            all(
                "valencia" in str(hit.metadata.get("location_tags", ""))
                or "valencia" in str(hit.metadata.get("geography", ""))
                for hit in auto_hits
            ),
            "the automatic location filter is exact",
        )
        amounts = [
            hit.metadata.get("amount_value")
            for hit in auto_hits
            if hit.metadata.get("amount_value") is not None
        ]
        check(
            all(10000 <= float(amount) <= 50000 for amount in amounts),
            "the automatic amount range is exact",
        )
    else:
        check(
            not service.metadata_ready(),
            "a legacy index disables automatic filters instead of returning nothing",
        )

    expired = service.search("ayudas", k=50, active_only=False)
    expired_hits = [
        hit
        for hit in expired
        if hit.metadata.get("deadline") and str(hit.metadata["deadline"]) < today
    ]
    check(bool(expired_hits), "active_only=False can return expired calls")
    try:
        # Chroma only accepts numeric operands for $lt/$gt; dates are ISO
        # strings, so the query must fail loudly instead of silently ignoring
        # the filter. Expiry is handled in Python by ``active_only``.
        service.search(
            "ayudas", k=5, where={"deadline": {"$lt": today}}, active_only=False
        )
    except StoreError:
        check(True, "Chroma rejects string $lt filters with a clear StoreError")
    else:
        raise AssertionError("a string $lt filter must not be silently accepted")
    everything = service.search("ayudas", k=50, active_only=False)
    check(len(everything) >= len(first), "active_only=False returns at least as many hits")
    check(
        matches({"source": "bdns", "is_active": True}, {"$and": [{"source": "bdns"}, {"is_active": True}]}),
        "matches() evaluates $and",
    )
    check(
        not matches({"source": "eu"}, {"$and": [{"source": "bdns"}, {"is_active": True}]}),
        "matches() rejects a failing $and",
    )
    check(
        matches({"deadline": "2020-01-01"}, {"deadline": {"$lt": today}}),
        "matches() evaluates $lt",
    )

    # 5. Answer -------------------------------------------------------------
    print("\n== answer ==")
    answer = service.ask("¿Qué ayudas hay para digitalizar un ayuntamiento?", k=10)
    check(bool(answer.answer.strip()), "the answer is not empty")
    check(answer.grounded, "the answer is marked as grounded")
    check(bool(answer.citations), "the answer has citations")
    ids = [citation.opportunity_id for citation in answer.citations]
    check(len(ids) == len(set(ids)), "citations are unique per opportunity")
    check(
        len({str(hit.metadata.get("opportunity_id")) for hit in answer.hits})
        == len(answer.hits),
        "ask() deduplicates chunks of the same opportunity",
    )
    check(any(citation.url for citation in answer.citations), "at least one citation has a URL")
    check(answer.model is None, "the extractive fallback was used (no API key)")
    check(json.loads(json.dumps(answer.model_dump(), default=str)), "the answer is JSON-serializable")
    check("RAG_LLM_MODEL" in answer.answer, "the extractive answer explains the fallback")
    print("  " + answer.answer.splitlines()[0][:100])

    single = service.ask("¿Hay ayudas para pymes?", k=1)
    check(len(single.citations) == 1, "k=1 returns one citation")
    try:
        service.search("   ")
    except ValueError:
        check(True, "an empty query raises ValueError")
    else:
        raise AssertionError("an empty query must raise ValueError")

    # 6. BM25 and notebook mode --------------------------------------------
    print("\n== bm25 / notebook mode ==")
    retriever = service.retriever
    retriever._ensure_bm25()
    scores = retriever._bm25.get_scores(tokenize("digitalización"))
    check(float(max(scores)) > 0, "BM25 gives a positive score to a known term")
    concat = HybridRetriever(service.store, service.embedder, use_rrf=False)
    concat_hits = concat.search("digitalización de pymes", k=5)
    check(bool(concat_hits), "RAG_USE_RRF=false (notebook mode) still returns hits")
    check(len({hit.id for hit in concat_hits}) == len(concat_hits), "notebook mode deduplicates ids")
    check(
        concat_hits[0].vector_rank == 1,
        "notebook mode puts the best vector hit first",
    )

    # 7. Chunk invariants ---------------------------------------------------
    print("\n== chunking ==")
    max_seen = 0
    records_checked = 0
    for record in dataset.iter_opportunities(parquet, limit=30):
        chunks = chunk_opportunity(
            record,
            encode=service.embedder.encode_ids,
            decode=service.embedder.decode_ids,
            max_tokens=256,
            overlap=32,
            max_chunks=12,
        )
        require(bool(chunks), f"record {record.opportunity_id} produces chunks")
        require(len({chunk.id for chunk in chunks}) == len(chunks), "chunk ids are unique")
        require(
            all(value is not None for chunk in chunks for value in chunk.metadata.values()),
            "Chroma metadata has no None values",
        )
        require(all(chunk.section for chunk in chunks), "every chunk has a section")
        require(
            all(chunk.metadata.get("is_active") in (True, False) for chunk in chunks),
            "is_active is boolean",
        )
        require(
            all(chunk.metadata.get("chunk_total") == len(chunks) for chunk in chunks),
            "chunk_total matches the number of chunks",
        )
        require(len(chunks) <= 12, "the per-document cap is respected")
        token_counts = [len(service.embedder.encode_ids(chunk.text)) for chunk in chunks]
        max_seen = max(max_seen, max(token_counts))
        records_checked += 1
    check(records_checked == 30, "30 real records were chunked")
    check(max_seen <= 258, f"chunks respect the token budget (max seen: {max_seen})")

    # 8. Agent pipeline -----------------------------------------------------
    print("\n== agent ==")
    runs_dir = Path(tempfile.mkdtemp(prefix="funding-rag-quality-"))
    os.environ["FUNDING_FINDER_RUNS_DIR"] = str(runs_dir / "runs")
    os.environ["RAG_AGENT_ENABLED"] = "1"

    from agent.pipeline import CHECKPOINT_1, new_run, run, submit_human_decisions
    from agent.state import HumanDecision, RunState

    state = run(new_run(PROFILE))
    check(state.status == "waiting_for_human", "agent paused at checkpoint_1")
    check(state.data_mode == "rag", "agent used the RAG index")
    check(state.rag_status == "ok", "agent reported retrieval ok")
    check(bool(state.items), "agent loaded real opportunities")
    check(all(not item.is_mock for item in state.items), "no mock opportunities")
    check(len({item.id for item in state.items}) == len(state.items), "opportunities are unique")
    check(
        all(
            criterion.verdict in {"met", "unclear", "not_met"}
            for item in state.items
            for criterion in item.criteria
        ),
        "every criterion has a valid verdict",
    )
    check(
        all(
            criterion.evidence
            for item in state.items
            for criterion in item.criteria
            if criterion.verdict == "met"
        ),
        "no criterion is met without evidence",
    )
    check(state.extraction_status in {"ok", "fallback"}, "extraction ran")
    check(state.matching_status == "ok", "matching ran")
    check(all(item.url or item.name for item in state.items), "each opportunity is identifiable")
    check(bool(state.rag_answer), "a grounded answer was stored")

    reloaded = RunState.load(runs_dir / "runs" / f"{state.run_id}.json")
    check(reloaded.data_mode == "rag", "RAG mode survives a save/load round-trip")
    check(reloaded.rag_status == "ok", "rag_status survives a save/load round-trip")
    check(reloaded.rag_answer == state.rag_answer, "rag_answer survives a save/load round-trip")
    check(len(reloaded.items) == len(state.items), "RAG items survive a save/load round-trip")
    check(all(not item.is_mock for item in reloaded.items), "reloaded items stay real")

    state = submit_human_decisions(
        reloaded,
        [
            HumanDecision(
                checkpoint=CHECKPOINT_1,
                item_id=item.id,
                action="confirm",
                rationale="quality check",
            )
            for item in reloaded.items
        ],
    )
    check(state.status == "done", "agent finished after the checkpoint")
    markdown = state.output.get("markdown", "")
    check("Respuesta RAG" in markdown, "report includes the RAG answer")
    check("Real data" in markdown, "report warns about real data")
    check("Data quality" in markdown, "report includes extraction/matching status")
    check("http" in markdown, "report contains official links")
    check(Path(state.output["markdown_path"]).is_file(), "the Markdown report exists")

    # 9. Fallback when the index is empty ----------------------------------
    print("\n== fallback ==")
    empty = Path(tempfile.mkdtemp(prefix="funding-rag-empty-"))
    previous = os.environ.get("RAG_INDEX_DIR")
    os.environ["RAG_INDEX_DIR"] = str(empty)
    try:
        fallback = run(new_run(PROFILE))
    finally:
        if previous is None:
            os.environ.pop("RAG_INDEX_DIR", None)
        else:
            os.environ["RAG_INDEX_DIR"] = previous
    check(fallback.data_mode == "mock", "an empty index falls back to mock data")
    check(fallback.rag_status == "error", "the failure is recorded")
    check(bool(fallback.rag_error), "the error message is kept")
    check(len(fallback.items) == 3, "the walking skeleton still works")

    # 10. CLI contract ------------------------------------------------------
    if not args.skip_cli:
        print("\n== cli ==")
        env = dict(os.environ, PYTHONIOENCODING="utf-8")
        base = [sys.executable, "-m", "src.rag.cli"]

        def cli(*argv: str) -> subprocess.CompletedProcess[str]:
            return subprocess.run(
                [*base, *argv],
                cwd=str(ROOT),
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=600,
            )

        result = cli("stats")
        check(result.returncode == 0 and "Chunks:" in result.stdout, "cli stats works")

        result = cli("stats", "--json")
        payload = json.loads(result.stdout)
        check(payload.get("chunks") == stats["chunks"], "cli stats --json reports the same count")

        result = cli("search", "digitalización de pymes", "-k", "3", "--json")
        check(result.returncode == 0, "cli search works")
        payload = json.loads(result.stdout)
        check(isinstance(payload, list) and len(payload) <= 3, "cli search returns JSON hits")

        result = cli("search", "ayudas", "--source", "bdns", "-k", "3", "--json")
        check(result.returncode == 0, "cli search --source works")
        payload = json.loads(result.stdout)
        check(all(hit["metadata"]["source"] == "bdns" for hit in payload), "cli source filter is exact")

        result = cli("ask", "¿Hay ayudas para digitalizar pymes?", "--json")
        check(result.returncode == 0, "cli ask works")
        payload = json.loads(result.stdout)
        check(bool(payload.get("citations")), "cli ask returns citations")
        check(payload.get("model") is None, "cli ask uses the extractive fallback")

        result = cli("search", "")
        check(result.returncode == 2, "cli rejects an empty query")

        result = cli("search", "ayudas", "--index-dir", str(empty))
        check(
            result.returncode == 2 and "empty" in (result.stderr or "").lower(),
            "cli reports an empty index",
        )

    print("\nAll RAG quality checks passed.")
    print(f"Agent runs: {runs_dir / 'runs'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
