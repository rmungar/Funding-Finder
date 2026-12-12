# AI Manifest

Summary of the AI models and tools used to **build** Funding Finder and the
models the agent uses at **runtime**. The detailed, per-session log is
[`docs/ai_log.md`](ai_log.md); this file is the short view for the submission.

## 1. AI-assisted building

| Date | Tool / model | Tier | Task |
|---|---|---|---|
| 2026-11-07 | Claude Sonnet 5.5 | Free tier | Project analysis, suggestions and architecture overview. |
| 2026-11-18 | OpenCode (DeepSeek V4.1 Flash Free) | Free tier | Walking skeleton: state, pipeline, mock steps, UI, smoke test and docs. |
| 2026-11-27 | OpenCode (DeepSeek V4.1 Flash Free) | Free tier | RAG layer: HF parquet ingestion, Qwen3 embeddings, Chroma + BM25 retrieval, grounded answers and `docs/rag.md`. |
| 2026-11-30 | OpenCode (DeepSeek V4.1 Flash Free) | Free tier | RAG production readiness: extraction, evidence-based matching, eval harness, tests, `doctor`/CLI and docs. |
| 2026-11-30 | OpenCode (DeepSeek V4.1 Flash Free) | Free tier | RAG without a local GPU: remote OpenRouter embeddings, regex chunking, backend switch and docs. |
| 2026-12-11 | OpenCode (DeepSeek V4.1 Flash Free) | Free tier | Hackathon documentation: verified architecture, setup, AI disclosure and Spanish tracker. |
| 2026-12-12 | OpenCode (DeepSeek V4.1 Flash Free) | Free tier | Documentation cleanup: `docs/` index, dated index snapshots, internal-reference banners and removal of the paid-model recommendation. |

## 2. Runtime models

Model IDs are the documented defaults. The code does not enforce a free-only
policy, so the team must verify every key on the provider dashboard before
submission (see [`documentation/AI_DISCLOSURE.md`](documentation/AI_DISCLOSURE.md) §6).

| Model | Provider | Access type (declared) | Role |
|---|---|---|---|
| `nvidia/nemotron-3.5-embed-1b:free` | OpenRouter | Free-tier variant | Document and query embeddings (default backend). |
| `openrouter/meta/muse-ember-1.1:free` | OpenRouter | Free-tier variant | Structured extraction, criterion matching and the optional RAG answer (model used in the measured run). |
| `openrouter/nvidia/nemotron-3.5-super-vl:free` | OpenRouter | Free-tier variant | Fallback when the primary free model is rate-limited (`RAG_LLM_FALLBACK_MODEL`). |
| `Qwen/Qwen3-Embedding-0.6B` | Local, `sentence-transformers` | Open-weight | Optional local embeddings (`RAG_EMBEDDING_BACKEND=local`). |

Runtime choices and their per-stage overrides are documented in
[`rag.md` § Configure the LLM](rag.md#configure-the-llm). No paid model is part
of the submitted runtime.
