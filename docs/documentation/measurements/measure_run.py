"""Reproducible measurement of LLM calls, tokens and wall-clock time.

This script runs the real pipeline once, on the real RAG index, with a fixed
profile, caches disabled and only free OpenRouter models. It records what the
provider reports for every chat request, including the final RAG answer, and
writes the result next to this file.

Why the harness exists: ``RunState.usage`` tracks extraction and matching calls
through ``agent.llm``, but ``agent.rag_bridge.answer_for_profile`` returns only
``RagAnswer.answer`` and drops its usage. This script wraps both
``agent.llm._completion`` and ``src.rag.service.RagService.ask`` so no request is
missing from the totals.

Run from anywhere:

    python docs/documentation/measurements/measure_run.py

Configuration (environment variables, all optional):

    FF_MEASURE_MODEL           default: openrouter/meta/muse-ember-1.1:free
    FF_MEASURE_FALLBACK        default: openrouter/nvidia/nemotron-3.5-super-vl:free
    FF_MEASURE_LIMIT           opportunities to process (default 10)
    FF_MEASURE_MAX_TOKENS      answer cap per request (default 3000)
    FF_MEASURE_OUT             output JSON path (default: this folder/usage.json)

The pipeline's own deterministic fallback still applies: if a free model is
rate-limited or returns invalid JSON, the run continues and the status fields
(``extraction_status`` / ``matching_status``) show it. Report them as they are.
"""
from __future__ import annotations

import json
import logging
import os
import sys
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve()
REPO = HERE.parents[3]

MODEL = os.getenv("FF_MEASURE_MODEL", "openrouter/meta/muse-ember-1.1:free")
FALLBACK = os.getenv("FF_MEASURE_FALLBACK", "openrouter/nvidia/nemotron-3.5-super-vl:free")
LIMIT = os.getenv("FF_MEASURE_LIMIT", "10")
MAX_TOKENS = os.getenv("FF_MEASURE_MAX_TOKENS", "3000")
OUT = Path(os.getenv("FF_MEASURE_OUT", HERE.parent / "usage.json"))

PROFILE = {
    "description": (
        "Pyme hotelera rural que quiere digitalizar reservas y mejorar la eficiencia energetica"
    ),
    "sector": "turismo y hosteleria",
    "stage": "consolidada",
    "location": "Canarias, Espana",
    "budget": "120000 EUR",
}

# Free models, cold cache, real index: this is the configuration under test.
os.environ["RAG_LLM_MODEL"] = MODEL
os.environ["RAG_LLM_FALLBACK_MODEL"] = FALLBACK
os.environ["RAG_LLM_MAX_TOKENS"] = MAX_TOKENS
os.environ["RAG_LLM_TIMEOUT"] = os.getenv("FF_MEASURE_TIMEOUT", "90")
os.environ["RAG_LLM_MAX_RETRIES"] = os.getenv("FF_MEASURE_RETRIES", "2")
os.environ["RAG_LLM_CIRCUIT_BREAKER_SECONDS"] = "0"
os.environ["RAG_CACHE_ENABLED"] = "0"
os.environ["RAG_AGENT_GENERATE_ANSWER"] = "1"
os.environ["RAG_AGENT_RESULT_LIMIT"] = LIMIT
os.environ["RAG_AGENT_BATCH_MATCHING"] = "1"
os.environ["RAG_EMBEDDING_BACKEND"] = os.getenv("FF_MEASURE_EMBEDDING_BACKEND", "local")

# Import the embedding stack before the repository root is on sys.path. The
# repository has a top-level ``profile.py`` that shadows the stdlib module and
# breaks torch/sentence-transformers imports when the repo root comes first.
import sentence_transformers  # noqa: E402,F401

sys.path.insert(0, str(REPO))

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

import agent.llm as llm  # noqa: E402
from src.rag import service as service_mod  # noqa: E402

completion_records: list[dict] = []
_original_completion = llm._completion


def _completion_with_record(**kwargs):
    response = _original_completion(**kwargs)
    completion_records.append(
        {
            "requested_model": kwargs.get("model"),
            "served_model": getattr(response, "model", None),
            "usage": llm._usage_dict(response),
        }
    )
    return response


llm._completion = _completion_with_record

answer_records: list[dict] = []
_original_ask = service_mod.RagService.ask


def _ask_with_record(self, *args, **kwargs):
    answer = _original_ask(self, *args, **kwargs)
    answer_records.append(
        {"model": getattr(answer, "model", None), "usage": dict(answer.usage or {})}
    )
    return answer


service_mod.RagService.ask = _ask_with_record

from agent.pipeline import (  # noqa: E402
    CHECKPOINT_1,
    new_run,
    run as run_pipeline,
    submit_human_decisions,
)
from agent.state import HumanDecision  # noqa: E402

started = time.perf_counter()
state = run_pipeline(new_run(PROFILE, strict_rag=True))
if state.status == "waiting_for_human":
    decisions = [
        HumanDecision(
            checkpoint=CHECKPOINT_1,
            item_id=item.id,
            action="confirm",
            rationale="Confirmacion del run de medicion (checkpoint humano ejercitado).",
        )
        for item in state.items
    ]
    state = submit_human_decisions(state, decisions)
elapsed = time.perf_counter() - started


def _sum(records: list[dict], key: str) -> int:
    return sum(int(r["usage"].get(key) or 0) for r in records)


def _cost(records: list[dict]) -> float:
    return sum(float(r["usage"].get("cost") or 0) for r in records)


served = Counter(r["served_model"] for r in completion_records if r["served_model"])
served.update(r["model"] for r in answer_records if r.get("model"))

criteria = {"met": 0, "unclear": 0, "not_met": 0}
for item in state.items:
    for criterion in item.criteria:
        criteria[criterion.verdict] = criteria.get(criterion.verdict, 0) + 1

completion_tokens = _sum(completion_records, "total_tokens")
answer_tokens = _sum(answer_records, "total_tokens")

result = {
    "measured_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
    "run_id": state.run_id,
    "profile": PROFILE,
    "settings": {
        "RAG_LLM_MODEL": MODEL,
        "RAG_LLM_FALLBACK_MODEL": FALLBACK,
        "RAG_LLM_MAX_TOKENS": MAX_TOKENS,
        "RAG_AGENT_RESULT_LIMIT": LIMIT,
        "RAG_AGENT_GENERATE_ANSWER": "1",
        "RAG_AGENT_BATCH_MATCHING": "1",
        "RAG_CACHE_ENABLED": "0",
        "RAG_EMBEDDING_BACKEND": os.environ["RAG_EMBEDDING_BACKEND"],
        "RAG_LLM_TIMEOUT": os.environ["RAG_LLM_TIMEOUT"],
        "RAG_LLM_MAX_RETRIES": os.environ["RAG_LLM_MAX_RETRIES"],
    },
    "status": state.status,
    "data_mode": state.data_mode,
    "index_status": state.index_status,
    "extraction_status": state.extraction_status,
    "matching_status": state.matching_status,
    "opportunities": len(state.items),
    "included": sum(1 for item in state.items if item.included),
    "criteria": criteria,
    "tracked_usage": state.usage.model_dump(mode="json"),
    "successful_completion_calls": len(completion_records),
    "completion_tokens": completion_tokens,
    "completion_cost_usd": _cost(completion_records),
    "served_models": dict(served),
    "answer_calls": len(answer_records),
    "answer_tokens": answer_tokens,
    "answer_cost_usd": _cost(answer_records),
    "answer_usage": answer_records,
    "totals": {
        "provider_attempts": state.usage.calls + len(answer_records),
        "successful_responses": len(completion_records) + len(answer_records),
        "tokens": completion_tokens + answer_tokens,
        "cost_usd": _cost(completion_records) + _cost(answer_records),
        "wall_clock_seconds": round(elapsed, 2),
    },
    "rag_answer_chars": len(state.rag_answer or ""),
    "errors": state.errors,
}
result["totals"]["tokens"] = state.usage.tokens + answer_tokens

OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

print("\n=== RESULT ===")
print(json.dumps(result, ensure_ascii=False, indent=2))
print(f"\nSaved evidence to {OUT}")
