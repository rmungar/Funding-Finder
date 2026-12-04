# AI Log

Every AI tool or model used to design or build Funding Finder is recorded here.
This log feeds the **AI-assisted building** part of the submission disclosure.
Add a row whenever you use an AI tool to write code, prompts, tests, copy or
design decisions. Never paste API keys or private user data into this file.

| Date | Person | Tool or model | Tier | Task | Notes |
|---|---|---|---|---|---|
| 2026-11-18 | Team | OpenCode (DeepSeek V4.1 Flash Free) | Free tier | Walking skeleton: repo setup, `agent/state.py`, `agent/pipeline.py`, mock steps, Streamlit UI, smoke test and README instructions | Generated code reviewed and tested locally with `python scripts/smoke_test.py`; no model calls at runtime yet |
| 2026-11-27 | Team | OpenCode (DeepSeek V4.1 Flash Free) | Free tier | RAG layer: HF parquet ingestion, Qwen3 embeddings, Chroma + BM25 retrieval, grounded answers, `retrieve` pipeline step and `docs/rag.md` | Verified with `python scripts/rag_smoke_test.py`, `python scripts/rag_quality_test.py` and the agent pipeline with `RAG_AGENT_ENABLED=1`; full index (21,375 records, 42,852 chunks) built on an RTX 3060; fixed Chroma pagination for large collections and documented the string `$lt` limitation; no API keys used |
| 2026-11-30 | Team | OpenCode (DeepSeek V4.1 Flash Free) | Free tier | RAG production readiness: structured requirement extraction (`agent/extraction.py`), evidence-based profile matching (`agent/matching.py`), LiteLLM JSON wrapper with one repair retry (`agent/llm.py`), index freshness and `doctor`, `scripts/rag_eval.py`, `agent/cli.py`, pytest suite and CI workflow | Verified with `pytest -q` (20 tests), `python scripts/rag_eval.py --unit-only` (20 checks), `scripts/rag_smoke_test.py --unit-only`, `src.rag.cli stats/doctor` and a full `agent.cli run --strict-rag` against the real index; deterministic fallback keeps `met` evidence-gated and marks unclear without profile support; no model calls or API keys used in tests |
| 2026-11-30 | Team | OpenCode (DeepSeek V4.1 Flash Free) | Free tier | Gradio UI (`app.py`, `agent/ui_helpers.py`), index loader (`src/rag/index_loader.py`), shared `RagService` cache, Space deployment and index publishing scripts (`scripts/deploy_space.py`, `scripts/publish_index.py`), UI tests and `docs/ui.md` | Verified with `pytest -q` (49 tests, no model/network), the local Gradio server over HTTP 200, headless handler tests for the profile → checkpoint → report flow, and `deploy_space.py --dry-run`; found and fixed a checkpoint bug where confirming without changing inclusion was rejected as "all excluded"; merged the OpenRouter embedding backend and pinned the UI to the local backend for keyless deployments; no API keys used |
| 2026-11-30 | Team | OpenCode (DeepSeek V4.1 Flash Free) | Free tier | RAG without a local GPU: `RemoteEmbedder` over OpenRouter free embeddings (batch 1024, dimension learned from the response), regex chunking so no model download, `RAG_EMBEDDING_BACKEND=local|openrouter`, extractive fallback when a free chat model rate-limits, `.env`/docs/tests | Verified with `ingest --limit 200` (201 chunks, 2048 dims), `stats`, `doctor` and a live `ask`; free embedding and chat models share 50 requests/day, so one full ingest (~31 requests) leaves room for a few questions that day |
| 2026-12-04 | Team | OpenCode (DeepSeek V4.1 Flash Free) | Free tier | Integrated the RAG cost-control update into the Gradio UI: merged `origin/rag` (`c5dc118`), exposed the per-stage models, content caches, batch matching and optional answer cache in `.env.example`/`docs/ui.md`, showed cache hits in the report, and fixed the shared-service key so `RAG_ANSWER_MODEL` cannot reuse a stale instance | Verified with `pytest -q` (75 tests), `rag_eval --unit-only` (20/20), `rag_smoke_test --unit-only`, `smoke_test.py` and a headless profile → checkpoint → report run; answer cache remains off by default for fresh demos; the public `Funding_Finder_Index` dataset is still unavailable (401), so the real-index path could not be exercised; no API keys used |
| 2026-12-03 | Team | OpenCode (DeepSeek V4.1 Flash Free) | Free tier | Integrated the exact-metadata-filter RAG update into the Gradio UI: merged `origin/rag`, kept the local-first Space setup, documented `RAG_AUTO_FILTER`/`RAG_FILTER_FALLBACK`, added the legacy-index warning and restored the old sentence-transformers dimension method as a fallback | Verified with `pytest -q` (68 tests), `rag_eval --unit-only` (20/20), `rag_smoke_test --unit-only`, `smoke_test.py` and a headless profile → checkpoint → report run; the public `Funding_Finder_Index` dataset is still unavailable (401), so the real-index path could not be exercised; no dropdown changes were made because `rag` does not document them; no API keys used |
| 2026-11-07 | Team | Claude Sonnet 5.5 | Free tier | Project analysis, suggestions and architecture overview | Recorded in `docs/AI Manifest.md` |

## Runtime models

The deterministic fallback needs no model. When `RAG_LLM_MODEL` is set, the
same model answers questions and performs extraction and matching, always with
Pydantic-validated JSON and at most one repair retry. Add one row per model in
the fallback chain with its provider, free-tier terms, role in the pipeline, and
the calls/tokens per run measured from `data/runs/`.

Current defaults:

* `nvidia/nemotron-3.5-embed-1b:free` (OpenRouter, free, 2048 dimensions)
  embeds chunks and queries: one request per 1024 chunks, one per search.
* `openrouter/particle-ai/particle-1:free` (OpenRouter, free) answers, extracts
  and matches: one request per answer, plus one repair request at most. Free
  requests share 50/day; a 429 or empty answer falls back to the extractive
  answer. `openrouter/openai/gpt-4o-mini` is the paid swap for demos.

## Rules

- Log the tool and the exact task, not just "used AI".
- Record failed attempts too; they are useful for the Responsible AI section.
- Verify the current free-tier terms on the provider's own page before use.
- No paid credits, paid plans or payment methods on any account used here.
