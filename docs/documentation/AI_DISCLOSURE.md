# AI Disclosure and Responsible AI — Funding Finder

> **Status: draft for submission, with explicit gaps.** This document lists only models,
> providers and tools that can be verified from the repository or from the team’s AI log.
> It does **not** invent token counts, cost savings, plan details or compliance claims.
> Every unresolved item is marked `TODO` with the person who must provide it.
>
> Related documents: [`docs/README.md`](../README.md) (documentation index),
> [`docs/documentation/README.md`](README.md) (Spanish tracker),
> [`docs/documentation/ARCHITECTURE.md`](ARCHITECTURE.md), [`docs/documentation/SETUP.md`](SETUP.md),
> [`docs/rag.md`](../rag.md), [`docs/ai_log.md`](../ai_log.md),
> [`docs/AI Manifest.md`](../AI%20Manifest.md).

## 1. Why this document exists

The **AI Agents for Founders Challenge — HETIC 2026** requires a declaration of:

- every model, provider and tool used,
- its role in the agent,
- the plan used (free tier or open-weight),
- an estimate of tokens or calls per run,

plus a Responsible AI section covering data, privacy, limitations, bias and failure
cases. This file covers the runtime agent, the AI-assisted build, and the known gaps.

## 2. Runtime models and providers

### 2.1 Provider abstraction

The runtime is **provider-agnostic**:

- [`agent/llm.py`](../../agent/llm.py) uses an OpenAI-compatible client through
  **LiteLLM** conventions and reads configuration from `RAG_LLM_*`.
- The documented default provider is **OpenRouter**, base URL
  `https://openrouter.ai/api/v1`.
- `RAG_LLM_API_BASE` and `RAG_LLM_API_KEY` can point to another OpenAI-compatible
  endpoint without code changes.
- Per-stage overrides exist: `RAG_EXTRACTION_MODEL`, `RAG_MATCHING_MODEL`,
  `RAG_ANSWER_MODEL`. An unset variable inherits `RAG_LLM_MODEL`; an explicitly empty
  value disables the model for that stage.
- Optional fallback models are read from `RAG_LLM_FALLBACK_MODEL` or
  `RAG_LLM_MODELS`.

### 2.2 Models visible in the repository

| Component | Provider / route | Identifier in code or docs | Role | Access type (declared) | Evidence |
|---|---|---|---|---|---|
| Chat model (extraction, matching, RAG answer) | OpenRouter (default documentation) | `openrouter/particle-ai/particle-1:free` in the root README and `docs/ai_log.md` | Structured extraction and criterion matching; final RAG answer | Free-tier variant (`:free` suffix) | `README.md`, `docs/ai_log.md`, `RAG_LLM_MODEL` |
| Remote embedding model | OpenRouter | `nvidia/nemotron-3.5-embed-1b:free` | Query/document embeddings when `RAG_EMBEDDING_BACKEND=openrouter` | Free-tier variant (`:free` suffix) | `src/rag/config.py` (`DEFAULT_REMOTE_EMBEDDING_MODEL`) |
| Local embedding model | Local, via `sentence-transformers` | `Qwen/Qwen3-Embedding-0.6B` | Embeddings when `RAG_EMBEDDING_BACKEND=local` | Open-weight model | `src/rag/config.py` (`DEFAULT_EMBEDDING_MODEL`) |
| UI chat model (Space only) | OpenRouter | `openrouter/free` (`MODEL` env var) | Document summary and RAG answers in `app.py` | Free-tier router; the actual model varies | `MODEL` in `app.py` |
| Legacy/import-time chat call | OpenRouter | `openrouter/free` (`OPENROUTER_MODEL`) | None intended; stray module-level call in `agent/llm.py` | Free-tier router | `agent/llm.py` (see §7) |

Observation from a local import test on **2026-12-11**: `openrouter/free` reported the
real model `nvidia/nemotron-3.5-lightning:free`. This is an observation, not a fixed
configuration; the router may choose a different free model on another run.

> **Plan verification is incomplete.** The `:free` suffix and the team’s documentation
> indicate free-tier variants, but the code cannot verify the account plan, quota or
> billing state behind a key. `TODO — Integrante 2`: confirm on the provider dashboard
> that every key used at runtime is on a free plan or zero-spend limit, and record the
> date of the check.

### 2.3 What each pipeline stage uses

| Stage | Model use | Fallback when no model is configured |
|---|---|---|
| `retrieve` | Embedding model for the query vector (remote or local). | Deterministic retrieval still works with the index; mock mode without an index. |
| `extract` | Optional chat model returns validated JSON (criteria, evidence, documents, deadline, amount). | Rule-based sentence extraction with eligibility cues. |
| `matching` | Optional chat model compares criteria with the profile; can batch the shortlist. | Deterministic category rules (`location`, `stage`, `financial`, `sector`, `other`). |
| `checkpoint_1` | None. | Human decisions required. |
| `draft` | None. Deterministic assembly. | — |
| `export` | None. Writes JSON and Markdown. | — |
| Space document summary (`app.py`) | Chat model summarizes an uploaded PDF/TXT. | Not part of the CLI. |

### 2.4 Token and call accounting

The code records usage in `agent.state.Usage`:

```python
calls: int
tokens: int
models: dict[str, int]
cache_hits: int
```

When at least one call occurred, these counters are included in the exported report
under `usage`, and the CLI prints `llm_calls` and `cache_hits`.

**What is measured:** calls and tokens reported by the provider for the tracked wrapper
calls, plus `cache_hits` for steps served locally.

**What is not measured:**

- The stray import-time call in `agent/llm.py` (§7) is not added to `Usage`.
- Provider-side retries or failed requests may not be reflected.
- The Space (`app.py`) has its own path and is not covered by the CLI counters.

**Design budget, not a measurement.** [`docs/rag.md`](../rag.md#request-budget) documents an
intended request budget for `N = RAG_AGENT_RESULT_LIMIT`:

| Configuration | Chat requests (cold cache) | Chat requests (warm cache) |
|---|---|---|
| Batch matching + answer (default) | `N + 2` (default 12) | 1 |
| Batch matching, no extra answer | `N + 1` (default 11) | 0 |
| Batch off (older behaviour) | `2N + 1` (default 21) | 1 |
| Repeated question with answer cache | 0 | 0 |

This table is a **documented design estimate**. It is not a substitute for a measured
run. `TODO — Integrante 2`: after fixing §7, run the pipeline on a fixed profile and
record `usage.calls`, `usage.tokens`, `usage.models` and wall-clock time; attach the run
JSON as evidence. Do not publish estimates as measurements.

## 3. AI-assisted building disclosure

The team keeps a per-session log in [`docs/ai_log.md`](../ai_log.md) and a summary table in
[`docs/AI Manifest.md`](../AI%20Manifest.md). Declared entries at the time of writing:

| Date | Person | Tool / model | Declared tier | Task |
|---|---|---|---|---|
| 2026-11-07 | Team | Claude Sonnet 5.5 | Free tier | Project analysis, suggestions and architecture overview |
| 2026-11-18 | Team | OpenCode (DeepSeek V4.1 Flash Free) | Free tier | Walking skeleton: repo setup, state, pipeline, mock steps, UI, smoke test, README |
| 2026-11-27 | Team | OpenCode (DeepSeek V4.1 Flash Free) | Free tier | RAG layer: ingestion, embeddings, Chroma + BM25 retrieval, grounded answers, tests, docs |
| 2026-11-30 | Team | OpenCode (DeepSeek V4.1 Flash Free) | Free tier | RAG production readiness: extraction, matching, eval harness, tests, `doctor`/CLI and docs |
| 2026-11-30 | Team | OpenCode (DeepSeek V4.1 Flash Free) | Free tier | RAG without a local GPU: remote embeddings, regex chunking, backend switch and docs |
| 2026-12-11 | Team | OpenCode (DeepSeek V4.1 Flash Free) | Free tier | Hackathon documentation: architecture, setup, AI disclosure, Spanish tracker |
| 2026-12-12 | Team | OpenCode (DeepSeek V4.1 Flash Free) | Free tier | Documentation cleanup: index, dated snapshots, link/count reconciliation, paid-model reference removed |

[`docs/ai_log.md`](../ai_log.md) is the canonical, detailed log; this table is a
summary, and [`docs/AI Manifest.md`](../AI%20Manifest.md) adds the runtime models.

`TODO — Integrante 1`: confirm every row (tool, model version, date, tier) and add any
missing AI tool used for code, prompts, tests, copy or design. The declaration must be
complete and truthful; an undeclared paid tool is a disqualification risk.

## 4. Human judgment section

### 4.1 What the agent does

- Retrieves public funding opportunities.
- Extracts eligibility requirements and keeps the source excerpt and URL.
- Compares each requirement with the founder profile.
- Produces a shortlist with `met` / `unclear` / `not_met` verdicts and required documents.
- Highlights doubts instead of guessing.

### 4.2 What the human decides

At `checkpoint_1`, the founder can:

- **accept** an opportunity’s reading,
- **edit** a verdict or value,
- **reject** an opportunity,
- **add** an item or criterion,
- **confirm** the shortlist before export.

The human also decides whether to apply, which is never automated.

### 4.3 Why this is not automated

- Eligibility depends on legal and factual details that the source text may not contain.
- A wrong “you qualify” statement can waste a founder’s time or cause harm.
- Public funding rules change; the official call is the authority.
- The product is a reading aid, not legal or financial advice.

### 4.4 Code-enforced safeguards

- `met` requires explicit evidence; an unsupported `met` is downgraded to `unclear`.
- `not_met` requires an explicit contradiction.
- The report carries a fixed disclaimer.
- Mock data is labelled as synthetic.
- Human decisions are append-only and persisted.

## 5. Responsible AI section

### 5.1 Data used

| Data | Source | Notes |
|---|---|---|
| Funding opportunities | BDNS (Spain), EU Funding & Tenders API, French aids dataset | Public open data; check each source’s terms. |
| Published corpus | HF dataset `Funding-finder/Funding_Finder_Dataset` | Parquet used to build the RAG index. |
| Founder profile | Supplied by the user | Free text and structured fields. |
| Uploaded documents (Space only) | Supplied by the user | Summarized by the chat model in `app.py`. |

`TODO — Integrante 1`: document the exact data sources, licenses and update cadence in
the project page. Do not claim a license that has not been checked.

### 5.2 Privacy

- The profile and retrieved text are sent to the configured model provider when a chat
  model is enabled. This is a real data-export boundary.
- Run JSON and reports are written locally under `data/runs/` (gitignored by default).
- There is no authentication, multi-user isolation or retention policy verified in this
  repository.
- The BDNS “concesiones” endpoints can include beneficiary data that may identify natural
  persons; `src/extraction/BDNS_API.py` warns about GDPR handling.

`TODO — Integrante 1 / Integrante 2`: state the provider’s data-retention and training
policy, define what is stored and for how long, and add a user-facing privacy note. Until
then, do **not** claim “privacy-preserving”, “no data leaves the machine” or “GDPR
compliant”.

### 5.3 Known limitations

- Geographic scope is limited to the sources integrated (Spain, France, EU).
- Coverage and freshness depend on the published dataset and index age.
- Eligibility text can be ambiguous, multilingual and split across documents.
- Free-tier models are rate-limited and may route to different models.
- The deterministic fallback is conservative but not semantically deep.
- The Gradio Space depends on files and secrets outside this repository.
- The current import-time bug in `agent/llm.py` adds an untracked request.

### 5.4 Bias

No formal bias audit has been performed. Plausible sources of bias to test:

- **Coverage bias:** countries and languages with better open data are over-represented.
- **Language bias:** Spanish/French/English phrasing and retrieval quality.
- **Sector bias:** technology and innovation calls may be easier to match than
  agriculture, culture or social economy.
- **Model bias:** free-model routing changes behaviour between runs.
- **Profile bias:** founders who write detailed profiles receive better matches.

`TODO — Integrante 2`: run a small, documented bias check across countries, sectors and
profile completeness; record failures and mitigations. Do not claim “unbiased”.

### 5.5 Failure cases

| Failure | Current behaviour | User-visible signal |
|---|---|---|
| Retrieval fails | Falls back to mock data unless `--strict-rag` | `rag_status: error`, `data_mode: mock` |
| Index is stale | Retrieval still runs | `index_status: stale`, warnings |
| Extraction fails | Deterministic fallback | `extraction_status: fallback` |
| Matching fails | Deterministic fallback | `matching_status: error` |
| Model rate-limited | Retries, then fallback | Error fields / extractive answer |
| No evidence for `met` | Downgraded to `unclear` | Verdict + evidence in report |
| Empty shortlist | Checkpoint skipped | Run finishes with an empty shortlist |
| Invalid API key on import | Process exits or raises | `AuthenticationError` / exit message |

## 6. Equal Access AI Policy

The challenge requires runtime models that any participant can use for free. The
repository’s documented path uses free-tier model variants and an open-weight local
embedding option. However:

- The code does **not** enforce a free-only policy; any model ID can be configured.
- The code cannot verify quotas, billing or plan type.
- The Space uses a free-model router (`openrouter/free`), whose actual model varies.

`TODO — Integrante 2`: before submission, verify every runtime key is on a free plan or
zero-spend limit, remove any paid model from documentation and configuration, and keep
evidence (screenshot or dashboard note) outside the public repository.

> **Compliance note (updated 2026-12-12).** The paid-model recommendation was removed
> from [`docs/ai_log.md`](../ai_log.md) and [`docs/rag.md`](../rag.md); the public docs
> now only show free-tier defaults. The team still has to confirm that no paid model was
> used in a demo or judged run. If it was used, disclose it and replace it before
> submission. Removing the recommendation does not by itself prove the model was never
> used.

## 7. Known blocker for accurate disclosure

`agent/llm.py` currently executes code at import time:

- it exits if `OPENROUTER_API_KEY` is missing;
- it performs a chat completion and prints the answer on import.

This means a normal pipeline run can make one extra, untracked request, and any import
with an invalid key fails. **Any token or call measurement taken before this is fixed is
incomplete.** The fix is out of scope for this documentation change; it is recorded in
[`docs/documentation/ARCHITECTURE.md` §9](ARCHITECTURE.md#9-known-implementation-risks-verified).

## 8. Pending information and owners

| Item | Required for | Owner | Status |
|---|---|---|---|
| Confirm plan/quota for every runtime key | AI Disclosure | Integrante 2 | TODO |
| Confirm the exact model IDs used in the final demo | AI Disclosure | Integrante 1 | TODO |
| Measured calls and tokens per run (after §7 fix) | AI Disclosure | Integrante 2 | TODO |
| Measured time saving with a real baseline | Time-Saved Report | Integrante 1 + Integrante 2 | TODO |
| Complete AI-assisted build log | AI Disclosure | Integrante 1 | IN PROGRESS |
| Data-source licenses and update cadence | Responsible AI | Integrante 1 | TODO |
| Provider retention/training policy | Responsible AI | Integrante 2 | TODO |
| Bias check across country/sector/profile completeness | Responsible AI | Integrante 2 | TODO |
| User testing notes and failure cases | Human Judgment / Responsible AI | Integrante 2 | TODO |
| Remove or document the import-time call | Reliability / Disclosure | Integrante 2 | TODO |
| Confirm the paid model was never used (reference already removed on 2026-12-12) | Equal Access compliance | Integrante 2 | IN PROGRESS |
| Confirm no secrets in repo and video | Submission | Both | TODO |

## 9. Disclosure checklist before submission

- [ ] Every runtime model and provider is listed with its role.
- [ ] Every model’s access type is verified (free tier or open weights), not assumed.
- [ ] Calls and tokens per run are measured, not estimated, and the method is shown.
- [ ] The import-time call is fixed or explicitly disclosed.
- [ ] AI-assisted build entries are complete and dated.
- [ ] Privacy boundary and provider retention policy are stated.
- [ ] Known limitations, bias checks and failure cases are written without overclaiming.
- [ ] No API key, token or private profile appears in the repository, docs or video.
- [ ] The Spanish tracker reflects the real status of each deliverable.
