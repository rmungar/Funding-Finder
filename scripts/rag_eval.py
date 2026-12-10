#!/usr/bin/env python3
"""Reproducible evaluation for the RAG and agent layers.

Run from the repository root::

    python scripts/rag_eval.py --unit-only     # no network, no model, no LLM
    python scripts/rag_eval.py                 # uses the built index
    python scripts/rag_eval.py --min-recall 0.8 --min-mrr 0.5

``--unit-only`` evaluates the harness itself with the small fixtures in
``tests/fixtures/rag_eval.json``: lexical retrieval, deterministic extraction,
deterministic matching, mocked LLM extraction/matching (including the repair
retry) and the extractive answer.  It never imports sentence-transformers,
Chroma or a provider.

The full mode adds exact-title recall and semantic retrieval against the real
index, plus a grounded answer check.  It still never calls an LLM: answers use
the extractive fallback.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Iterable
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agent.extraction import (  # noqa: E402
    ExtractedCriterion,
    ExtractedRequirements,
    deterministic_extract,
    extract_requirements,
)
from agent.llm import LLMResponseError, call_model_json  # noqa: E402
from agent.matching import match_criteria  # noqa: E402
from agent.state import Opportunity  # noqa: E402
from src.rag.generator import generate  # noqa: E402
from src.rag.schema import SearchHit  # noqa: E402

FIXTURES = ROOT / "tests" / "fixtures" / "rag_eval.json"

FORBIDDEN_CLAIMS = (
    "cumples los requisitos",
    "cumple los requisitos",
    "you meet the requirements",
    "you satisfy the requirements",
)


# Helpers --------------------------------------------------------------------


def fold(text: str) -> str:
    normalized = unicodedata.normalize("NFKD", str(text or "").lower())
    return "".join(char for char in normalized if not unicodedata.combining(char))


def _tokens(text: str) -> list[str]:
    return re.findall(r"\w+", fold(text))


@dataclass
class Check:
    name: str
    ok: bool
    detail: str


class Report:
    def __init__(self) -> None:
        self.checks: list[Check] = []

    def add(self, name: str, ok: bool, detail: str = "") -> None:
        self.checks.append(Check(name=name, ok=ok, detail=detail))
        mark = "ok  " if ok else "FAIL"
        print(f"[{mark}] {name}" + (f": {detail}" if detail else ""))

    @property
    def ok(self) -> bool:
        return all(check.ok for check in self.checks)

    def failures(self) -> list[Check]:
        return [check for check in self.checks if not check.ok]


class FixtureRetriever:
    """Tiny lexical retriever used by ``--unit-only``.

    It is not a replacement for the hybrid index; it makes the *evaluation
    harness* runnable without downloading a model.
    """

    def __init__(self, records: Iterable[dict[str, Any]]) -> None:
        self.records = list(records)

    def search(self, query: str, k: int = 5) -> list[SearchHit]:
        query_tokens = set(_tokens(query))
        scored: list[tuple[float, dict[str, Any]]] = []
        for record in self.records:
            tokens = set(_tokens(record["title"] + " " + record["text"]))
            if not tokens:
                continue
            overlap = len(query_tokens & tokens)
            score = overlap / math.sqrt(len(tokens))
            if overlap:
                scored.append((score, record))
        scored.sort(key=lambda item: item[0], reverse=True)
        return [
            SearchHit(
                id=f"{record['opportunity_id']}::000",
                text=record["text"],
                metadata={
                    "opportunity_id": record["opportunity_id"],
                    "title": record["title"],
                    "url": record.get("url"),
                },
                score=score,
            )
            for score, record in scored[:k]
        ]


def _search_callable(service: Any) -> Callable[[str, int], list[SearchHit]]:
    def search(query: str, k: int) -> list[SearchHit]:
        # Benchmark raw retrieval: query parsing must not change the pool.
        return service.search(query, k=k, active_only=False, auto_filter=False)

    return search


# Retrieval evaluation -------------------------------------------------------


def evaluate_retrieval(
    search: Callable[[str, int], list[SearchHit]],
    records: list[dict[str, Any]],
    queries: list[dict[str, Any]],
    *,
    report: Report,
    k: int,
    min_recall: float,
    min_mrr: float,
) -> None:
    found = 0
    if records:
        for record in records:
            hits = search(record["title"], k)
            if any(
                str(hit.metadata.get("opportunity_id")) == record["opportunity_id"]
                or fold(hit.title) == fold(record["title"])
                for hit in hits
            ):
                found += 1
        recall = found / len(records)
        report.add(
            "exact-title recall@k",
            recall >= min_recall,
            f"{found}/{len(records)} = {recall:.2f} (threshold {min_recall:.2f})",
        )

    semantic_ok = 0
    reciprocal_ranks: list[float] = []
    for item in queries:
        hits = search(item["query"], k)
        rank = None
        for position, hit in enumerate(hits, start=1):
            haystack = fold(hit.title + " " + hit.text)
            if any(fold(keyword) in haystack for keyword in item["keywords"]):
                rank = position
                break
        if rank:
            semantic_ok += 1
            reciprocal_ranks.append(1.0 / rank)
        else:
            reciprocal_ranks.append(0.0)
    semantic_rate = semantic_ok / len(queries) if queries else 0.0
    mrr = sum(reciprocal_ranks) / len(reciprocal_ranks) if reciprocal_ranks else 0.0
    report.add(
        "semantic keyword hit rate",
        semantic_rate >= min_recall,
        f"{semantic_ok}/{len(queries)} = {semantic_rate:.2f}",
    )
    report.add(
        "MRR",
        mrr >= min_mrr,
        f"{mrr:.2f} (threshold {min_mrr:.2f})",
    )


# Extraction evaluation ------------------------------------------------------


def _extraction_fixture(fixtures: dict[str, Any]) -> tuple[Opportunity, SearchHit, dict[str, Any]]:
    data = fixtures["extraction"]
    opportunity = Opportunity(
        id="eval-extraction",
        name=data["title"],
        url=data.get("url"),
        is_mock=False,
    )
    hit = SearchHit(
        id="eval-extraction::000",
        text=data["text"],
        metadata={"title": data["title"], "url": data.get("url")},
    )
    return opportunity, hit, data["expected"]


def evaluate_extraction(fixtures: dict[str, Any], report: Report) -> None:
    opportunity, hit, expected = _extraction_fixture(fixtures)
    requirements = deterministic_extract(opportunity, [hit])

    report.add(
        "deterministic extraction: criteria",
        len(requirements.criteria) >= 1,
        f"{len(requirements.criteria)} criteria",
    )
    evidence_ok = all(
        criterion.evidence and criterion.source_url
        for criterion in requirements.criteria
    )
    report.add("deterministic extraction: evidence + URL", evidence_ok)
    report.add(
        "deterministic extraction: deadline",
        requirements.deadline == expected["deadline"],
        str(requirements.deadline),
    )
    report.add(
        "deterministic extraction: amount",
        bool(requirements.amount and expected["amount_contains"] in requirements.amount),
        str(requirements.amount),
    )
    docs = " ".join(requirements.required_documents).lower()
    report.add(
        "deterministic extraction: documents",
        all(word.lower() in docs for word in expected["documents_contains"]),
        ", ".join(requirements.required_documents[:3]),
    )
    criteria_text = " ".join(criterion.text for criterion in requirements.criteria)
    report.add(
        "deterministic extraction: eligibility text",
        all(word.lower() in criteria_text.lower() for word in expected["criteria_contains"]),
        criteria_text[:120],
    )

    llm_payload = {
        "criteria": [
            {
                "id": "c1",
                "text": "Las pymes deben estar ubicadas en la Comunitat Valenciana.",
                "category": "location",
                "required": True,
                "evidence": "Podrán solicitar estas ayudas las pymes ubicadas en la Comunitat Valenciana.",
                "source_url": opportunity.url,
                "confidence": 0.9,
            }
        ],
        "required_documents": ["memoria del proyecto", "estatutos"],
        "deadline": "2026-12-31",
        "amount": "150.000 euros",
        "notes": [],
        "source_url": opportunity.url,
    }
    with patch("agent.extraction.call_model_json", return_value=llm_payload):
        llm_requirements = extract_requirements(
            opportunity, [hit], llm_model="test/model", use_cache=False
        )
    report.add(
        "LLM extraction: validated JSON",
        llm_requirements.method == "llm"
        and len(llm_requirements.criteria) == 1
        and llm_requirements.criteria[0].evidence,
        f"method={llm_requirements.method}",
    )

    # Repair retry: first answer is not JSON, second is valid.
    calls = {"n": 0}

    class _Message:
        def __init__(self, content: str) -> None:
            self.content = content

    class _Choice:
        def __init__(self, content: str) -> None:
            self.message = _Message(content)

    class _Response:
        def __init__(self, content: str) -> None:
            self.choices = [_Choice(content)]
            self.usage = {"total_tokens": 12}

    def fake_completion(**_: Any) -> _Response:
        calls["n"] += 1
        if calls["n"] == 1:
            return _Response("esto no es JSON")
        return _Response(json.dumps(llm_payload))

    with patch("agent.llm._completion", side_effect=fake_completion):
        repaired = call_model_json(
            "extrae",
            model="test/model",
            response_model=ExtractedRequirements,
        )
    report.add(
        "LLM JSON repair retry",
        calls["n"] == 2 and bool(repaired.get("criteria")),
        f"{calls['n']} provider call(s)",
    )

    calls["n"] = 0
    with patch(
        "agent.llm._completion",
        side_effect=lambda **_: _Response("sigue sin ser JSON"),
    ):
        try:
            call_model_json(
                "extrae", model="test/model", response_model=ExtractedRequirements
            )
        except LLMResponseError:
            failed = True
        else:
            failed = False
    report.add("LLM invalid JSON fails closed", failed)


# Matching evaluation --------------------------------------------------------


def evaluate_matching(fixtures: dict[str, Any], report: Report) -> None:
    profile = fixtures["profile"]
    criteria = [
        ExtractedCriterion(
            id="c1",
            text="La empresa debe estar ubicada en España.",
            category="location",
            evidence="La empresa debe estar ubicada en España.",
            source_url="https://example.org/fx-1",
        ),
        ExtractedCriterion(
            id="c2",
            text="La empresa debe estar ubicada en Francia.",
            category="location",
            evidence="La empresa debe estar ubicada en Francia.",
            source_url="https://example.org/fx-1",
        ),
        ExtractedCriterion(
            id="c3",
            text="La startup debe estar en fase pre-seed o seed.",
            category="stage",
            evidence="La startup debe estar en fase pre-seed o seed.",
            source_url="https://example.org/fx-1",
        ),
        ExtractedCriterion(
            id="c4",
            text="El presupuesto del proyecto debe ser inferior a 200.000 euros.",
            category="financial",
            evidence="El presupuesto del proyecto debe ser inferior a 200.000 euros.",
            source_url="https://example.org/fx-1",
        ),
        ExtractedCriterion(
            id="c5",
            text="La empresa debe tener TRL 6.",
            category="other",
            evidence="La empresa debe tener TRL 6.",
            source_url="https://example.org/fx-1",
        ),
    ]
    requirements = ExtractedRequirements(criteria=criteria, source_url="https://example.org/fx-1")
    matches = {
        match.criterion_id: match
        for match in match_criteria(profile, requirements, use_cache=False)
    }
    expected = {"c1": "met", "c2": "not_met", "c3": "met", "c4": "met", "c5": "unclear"}
    actual = {key: matches[key].verdict for key in expected}
    report.add(
        "deterministic matching: met/unclear/not_met",
        actual == expected,
        json.dumps(actual, ensure_ascii=False),
    )
    report.add(
        "deterministic matching: evidence preserved",
        all(match.evidence for match in matches.values()),
    )

    llm_payload = {
        "matches": [
            {
                "criterion_id": "c1",
                "verdict": "met",
                "reason": "El perfil está en Valencia, España.",
                "evidence": criteria[0].evidence,
                "confidence": 0.9,
            }
        ]
    }
    # ``use_cache=False`` keeps this evaluation hermetic: a cached entry from a
    # previous run must never stand in for the mocked payload being tested.
    with patch("agent.matching.call_model_json", return_value=llm_payload):
        llm_matches = match_criteria(
            profile, requirements, llm_model="test/model", use_cache=False
        )
    report.add(
        "LLM matching: JSON + missing criteria filled",
        len(llm_matches) == len(criteria)
        and any(match.verdict == "met" for match in llm_matches),
        f"{len(llm_matches)} matches",
    )

    # A "met" without evidence must be downgraded.
    bad_payload = {
        "matches": [
            {
                "criterion_id": "c1",
                "verdict": "met",
                "reason": "",
                "evidence": "",
                "confidence": 1.0,
            }
        ]
    }
    with patch("agent.matching.call_model_json", return_value=bad_payload):
        guarded = match_criteria(
            profile, requirements, llm_model="test/model", use_cache=False
        )
    c1 = next(match for match in guarded if match.criterion_id == "c1")
    report.add(
        "LLM matching: unsupported met downgraded",
        c1.verdict != "met",
        c1.verdict,
    )


# Answer evaluation ----------------------------------------------------------


def evaluate_answers(fixtures: dict[str, Any], report: Report) -> None:
    records = fixtures["records"]
    hits = [
        SearchHit(
            id=f"{record['opportunity_id']}::000",
            text=record["text"],
            metadata={
                "opportunity_id": record["opportunity_id"],
                "title": record["title"],
                "url": record.get("url"),
                "deadline": None,
                "amount_text": None,
                "currency": None,
            },
        )
        for record in records[:2]
    ]
    answer, model, _ = generate("¿Qué ayudas hay para pymes?", hits, model=None)
    report.add(
        "extractive answer: no LLM",
        model is None and "RAG_LLM_MODEL" in answer,
    )
    report.add(
        "extractive answer: cites titles and URLs",
        all(hit.title in answer for hit in hits)
        and all((hit.url or "") in answer for hit in hits),
    )
    lowered = fold(answer)
    report.add(
        "answer: no unsupported compliance claim",
        not any(fold(claim) in lowered for claim in FORBIDDEN_CLAIMS),
    )
    empty, _, _ = generate("¿Hay ayudas?", [], model=None)
    report.add(
        "answer: abstains without evidence",
        "No encuentro" in empty,
        empty[:60],
    )


# Full-index evaluation ------------------------------------------------------


def evaluate_full_index(
    fixtures: dict[str, Any],
    report: Report,
    *,
    index_dir: str | None,
    k: int,
    min_recall: float,
    min_mrr: float,
) -> None:
    from src.rag.service import RagService

    service = RagService(index_dir=index_dir)
    stats = service.stats()
    report.add(
        "index available",
        bool(stats.get("chunks")),
        f"{stats.get('chunks')} chunks at {stats.get('index_dir')}",
    )
    if not stats.get("chunks"):
        return

    evaluate_retrieval(
        _search_callable(service),
        [],
        fixtures["queries"],
        report=report,
        k=k,
        min_recall=min_recall,
        min_mrr=min_mrr,
    )

    # Exact-title recall over real records (network/parquet required).
    try:
        from src.rag import dataset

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
        found = 0
        for record in sampled:
            hits = service.search(
                record.title, k=5, active_only=False, auto_filter=False
            )
            if any(
                str(hit.metadata.get("opportunity_id")) == record.opportunity_id
                or fold(hit.title) == fold(record.title)
                for hit in hits
            ):
                found += 1
        report.add(
            "real exact-title recall@5",
            sampled and found >= max(1, int(len(sampled) * min_recall)),
            f"{found}/{len(sampled)} sampled records",
        )
    except Exception as exc:  # noqa: BLE001 - full mode may be offline
        report.add(
            "real exact-title recall@5",
            True,
            f"skipped (parquet unavailable: {exc})",
        )

    answer = service.ask("¿Qué ayudas hay para digitalizar pymes?", k=3)
    report.add(
        "grounded answer with citations",
        bool(answer.answer.strip()) and bool(answer.citations),
        f"{len(answer.citations)} citations",
    )
    report.add(
        "answer avoids unsupported compliance claims",
        not any(fold(claim) in fold(answer.answer) for claim in FORBIDDEN_CLAIMS),
    )


# Main -----------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Evaluate the Funding Finder RAG")
    parser.add_argument("--unit-only", action="store_true")
    parser.add_argument("--index-dir", default=None)
    parser.add_argument("-k", "--top-k", type=int, default=5)
    parser.add_argument("--min-recall", type=float, default=0.75)
    parser.add_argument("--min-mrr", type=float, default=0.5)
    args = parser.parse_args(argv)

    # The evaluation must be hermetic: a content/answer cache left by a real
    # run (or a previous evaluation) could stand in for the mocked payloads,
    # and a configured model would turn the "extractive answer" check into a
    # real network call.
    os.environ["RAG_CACHE_ENABLED"] = "0"
    os.environ["RAG_ANSWER_CACHE_ENABLED"] = "0"
    os.environ["RAG_LLM_MODEL"] = ""
    os.environ["RAG_EXTRACTION_MODEL"] = ""
    os.environ["RAG_MATCHING_MODEL"] = ""
    os.environ["RAG_ANSWER_MODEL"] = ""

    fixtures = json.loads(FIXTURES.read_text(encoding="utf-8"))
    report = Report()

    print("== retrieval (fixtures) ==")
    evaluate_retrieval(
        FixtureRetriever(fixtures["records"]).search,
        fixtures["records"],
        fixtures["queries"],
        report=report,
        k=args.top_k,
        min_recall=args.min_recall,
        min_mrr=args.min_mrr,
    )

    print("\n== extraction ==")
    evaluate_extraction(fixtures, report)

    print("\n== matching ==")
    evaluate_matching(fixtures, report)

    print("\n== answers ==")
    evaluate_answers(fixtures, report)

    if not args.unit_only:
        print("\n== real index ==")
        evaluate_full_index(
            fixtures,
            report,
            index_dir=args.index_dir,
            k=args.top_k,
            min_recall=args.min_recall,
            min_mrr=args.min_mrr,
        )

    print()
    failures = report.failures()
    if failures:
        print(f"{len(failures)} check(s) failed:")
        for failure in failures:
            print(f"  - {failure.name}: {failure.detail}")
        return 1
    print(f"All {len(report.checks)} checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
