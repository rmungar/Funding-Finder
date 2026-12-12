# AI Log

Every AI tool or model used to design or build Funding Finder is recorded here.
This log feeds the **AI-assisted building** part of the submission disclosure.
Add a row whenever you use an AI tool to write code, prompts, tests, copy or
design decisions. Never paste API keys or private user data into this file.
Rows are ordered by date (oldest first).

> Index figures in this log are dated snapshots. See
> [Index snapshots](README.md#index-snapshots-dated-numbers) before quoting them;
> the published index and the earlier local build have different counts.

| Date | Person | Tool or model | Tier | Task | Notes |
|---|---|---|---|---|---|
| 2026-11-07 | Team | Claude Sonnet 5.5 | Free tier | Project analysis, suggestions and architecture overview | Recorded in `docs/AI Manifest.md` |
| 2026-11-18 | Team | OpenCode (DeepSeek V4.1 Flash Free) | Free tier | Walking skeleton: repo setup, `agent/state.py`, `agent/pipeline.py`, mock steps, Streamlit UI, smoke test and README instructions | Generated code reviewed and tested locally with `python scripts/smoke_test.py`; no model calls at runtime yet |
| 2026-11-27 | Team | OpenCode (DeepSeek V4.1 Flash Free) | Free tier | RAG layer: HF parquet ingestion, Qwen3 embeddings, Chroma + BM25 retrieval, grounded answers, `retrieve` pipeline step and `docs/rag.md` | Verified with `python scripts/rag_smoke_test.py`, `python scripts/rag_quality_test.py` and the agent pipeline with `RAG_AGENT_ENABLED=1`; full index (21,375 records, 42,852 chunks) built on an RTX 3060; fixed Chroma pagination for large collections and documented the string `$lt` limitation; no API keys used |
| 2026-11-30 | Team | OpenCode (DeepSeek V4.1 Flash Free) | Free tier | RAG production readiness: structured requirement extraction (`agent/extraction.py`), evidence-based profile matching (`agent/matching.py`), LiteLLM JSON wrapper with one repair retry (`agent/llm.py`), index freshness and `doctor`, `scripts/rag_eval.py`, `agent/cli.py`, pytest suite and CI workflow | Verified with `pytest -q` (20 tests), `python scripts/rag_eval.py --unit-only` (20 checks), `scripts/rag_smoke_test.py --unit-only`, `src.rag.cli stats/doctor` and a full `agent.cli run --strict-rag` against the real index; deterministic fallback keeps `met` evidence-gated and marks unclear without profile support; no model calls or API keys used in tests |
| 2026-11-30 | Team | OpenCode (DeepSeek V4.1 Flash Free) | Free tier | RAG without a local GPU: `RemoteEmbedder` over OpenRouter free embeddings (batch 1024, dimension learned from the response), regex chunking so no model download, `RAG_EMBEDDING_BACKEND=local\|openrouter`, extractive fallback when a free chat model rate-limits, `.env`/docs/tests | Verified with `ingest --limit 200` (201 chunks, 2048 dims), `stats`, `doctor` and a live `ask`; free embedding and chat models share 50 requests/day, so one full ingest (~31 requests) leaves room for a few questions that day |
| 2026-12-11 | Team | OpenCode (DeepSeek V4.1 Flash Free) | Free tier | Hackathon documentation: verified architecture, setup guide, AI disclosure and Spanish documentation tracker | Docs-only change; no application code modified; verification used the local test suite and a controlled import test that exposed the import-time call in `agent/llm.py` |
| 2026-12-12 | Team | OpenCode (DeepSeek V4.1 Flash Free) | Free tier | Documentation cleanup: `docs/README.md` index, dated index snapshots, internal-reference banners, `Instrucciones.md` corrected to the real ingestion CLI, links and counts reconciled, paid-model recommendation removed | Docs-only change; no application code modified; all relative links and anchors checked |
| 2026-12-12 | Team | OpenCode (DeepSeek V4.1 Flash Free) | Free tier | Reliability fix in `agent/llm.py` (removed import-time `sys.exit`, module-level client and demo chat call), Mermaid diagrams exported to SVG/PNG, stale free-model ids replaced (`particle-1:free` is no longer free) and a measured pipeline run recorded | `pytest -q` → 84 passed; `scripts/smoke_test.py` → Walking skeleton OK; measurement harness and JSON under `docs/documentation/measurements/`; models used: `meta/muse-ember-1.1:free` (primary) and `nvidia/nemotron-3.5-super-vl:free` (fallback), both free |

## Runtime models

The deterministic fallback needs no model. When `RAG_LLM_MODEL` is set, the
same model answers questions and performs extraction and matching, always with
Pydantic-validated JSON and at most one repair retry. Add one row per model in
the fallback chain with its provider, free-tier terms, role in the pipeline, and
the calls/tokens per run measured from `data/runs/`.

Current defaults:

* `nvidia/nemotron-3.5-embed-1b:free` (OpenRouter, free, 2048 dimensions)
  embeds chunks and queries: one request per embedding batch, one per search.
* `openrouter/meta/muse-ember-1.1:free` (OpenRouter, free) answers, extracts
  and matches: one request per answer, plus one repair request at most. Free
  requests share 50/day; a 429 or empty answer falls back to the extractive
  answer. `RAG_LLM_FALLBACK_MODEL` adds a second free model
  (`openrouter/nvidia/nemotron-3.5-super-vl:free`) before that deterministic
  fallback. Keep `RAG_LLM_MAX_TOKENS` around 3000: with the 700 default the free
  models return empty completions.

**No paid model is used at runtime.** On 2026-12-12 the earlier mention of a
paid "swap for demos" was removed: the challenge forbids paid models and paid
plans at runtime. If a larger model is ever used for local experiments, it must
stay outside the submitted runtime and be disclosed. The team still has to
confirm that no paid model was used in a demo or judged run
([`documentation/AI_DISCLOSURE.md`](documentation/AI_DISCLOSURE.md) §6).

## Rules

- Log the tool and the exact task, not just "used AI".
- Record failed attempts too; they are useful for the Responsible AI section.
- Verify the current free-tier terms on the provider's own page before use.
- No paid credits, paid plans or payment methods on any account used here.
