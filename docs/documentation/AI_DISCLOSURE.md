# AI Disclosure and Responsible AI — Funding Finder

Submission: **AI Agents for Founders Challenge — HETIC 2026**.

This document declares every model, provider and tool that Funding Finder uses at
runtime, the access plan, a **measured** calls-and-tokens figure for one full run, the
AI-assisted build record, the human-judgment design, and the responsible-AI limits.
Everything here is verifiable from the repository or from the evidence file
[`measurements/2026-12-12-usage.json`](measurements/2026-12-12-usage.json).

Related documents: [`docs/README.md`](../README.md) (documentation index, English),
[`README.md`](README.md) (submission tracker, Spanish),
[`ARCHITECTURE.md`](ARCHITECTURE.md), [`SETUP.md`](SETUP.md), [`../rag.md`](../rag.md),
[`../ai_log.md`](../ai_log.md), [`../AI Manifest.md`](../AI%20Manifest.md).

## 1. Runtime models and providers

The runtime is provider-agnostic. [`agent/llm.py`](../../agent/llm.py) calls any
OpenAI-compatible endpoint through **LiteLLM**. The documented default provider is
**OpenRouter** (`https://openrouter.ai/api/v1`); `RAG_LLM_API_BASE` and
`RAG_LLM_API_KEY` can point to another endpoint without code changes. Per-stage
overrides (`RAG_EXTRACTION_MODEL`, `RAG_MATCHING_MODEL`, `RAG_ANSWER_MODEL`) inherit
`RAG_LLM_MODEL` when unset; an explicitly empty value disables the model for that stage.
`RAG_LLM_FALLBACK_MODEL` adds backup model ids tried after the primary is rate-limited.

| Component | Provider | Model id | Role | Access type (declared) | Evidence |
|---|---|---|---|---|---|
| Chat model, primary | OpenRouter | `openrouter/meta/muse-ember-1.1:free` | Structured extraction, criterion matching, optional RAG answer | Free variant (`:free`) | `measurements/2026-12-12-usage.json`, `docs/ai_log.md` |
| Chat model, fallback | OpenRouter | `openrouter/nvidia/nemotron-3.5-super-vl:free` | Backup when the primary is rate-limited or returns invalid JSON | Free variant (`:free`) | `RAG_LLM_FALLBACK_MODEL` in `measurements/measure_run.py` |
| Embedding model, remote | OpenRouter | `nvidia/nemotron-3.5-embed-1b:free` | Query and document embeddings when `RAG_EMBEDDING_BACKEND=openrouter` | Free variant (`:free`) | `src/rag/config.py` (`DEFAULT_REMOTE_EMBEDDING_MODEL`) |
| Embedding model, local | Local, `sentence-transformers` | `Qwen/Qwen3-Embedding-0.6B` | Embeddings when `RAG_EMBEDDING_BACKEND=local` (the measured run) | Open-weight model | `src/rag/config.py` (`DEFAULT_EMBEDDING_MODEL`) |
| Space chat model | OpenRouter | `openrouter/meta/muse-ember-1.1:free` (`MODEL` in `app.py`) | Document summary and chat answers in the Hugging Face Space | Free variant (`:free`) | `app.py` |

The deterministic fallback needs **no model at all**. When `RAG_LLM_MODEL` is empty,
extraction uses rule-based eligibility cues and matching uses category rules, so the
pipeline still runs with no provider account.

Two free-model ids that earlier documents named are no longer valid and were replaced
on 2026-12-12: an earlier OpenRouter chat id that the provider has since moved to a
paid-only slug, and `openrouter/free` as a chat target (the router answered “No
endpoints available”). They are recorded here only to explain the change; no paid model
is configured anywhere.

### 1.1 Plan used

Every model configured at runtime is a `:free` variant on OpenRouter, plus an
open-weight embedding model that runs locally. Free variants are subject to a shared
quota (documented by OpenRouter as 20 requests/minute and 50 requests/day for accounts
with less than $10 in purchased credits). The code cannot read the account plan; the
team must confirm the plan on the provider dashboard before submission.

### 1.2 Pipeline stages and model use

| Stage | Model use | Fallback when no model is configured |
|---|---|---|
| `retrieve` | Query embedding (remote or local). | Deterministic retrieval against the index; mock data without an index. |
| `extract` | Chat model returns validated JSON: criteria, evidence, documents, deadline, amount. | Rule-based sentence extraction with eligibility cues. |
| `matching` | Chat model compares criteria with the profile, optionally batched. | Deterministic category rules (`location`, `stage`, `financial`, `sector`, `other`). |
| `checkpoint_1` | None. | Human decisions are required. |
| `draft` | None; deterministic assembly. | — |
| `export` | None; writes JSON and Markdown. | — |
| Space PDF/TXT summary (`app.py`) | Chat model summarizes an uploaded document. | Not part of the CLI. |

## 2. Measured calls and tokens per run

**This is a measurement, not an estimate.** Evidence:
[`measurements/2026-12-12-usage.json`](measurements/2026-12-12-usage.json), produced by
[`measurements/measure_run.py`](measurements/measure_run.py), which wraps
`agent.llm._completion` and `src.rag.service.RagService.ask` so the final answer request
is counted too.

| Item | Value |
|---|---|
| Date and run id | 2026-12-12, `caf433b5` |
| Profile | “Pyme hotelera rural que quiere digitalizar reservas y mejorar la eficiencia energética”, sector turismo, Canarias, 120,000 EUR |
| Configuration | 10 shortlisted opportunities, batch matching on, caches **off** (cold), local `Qwen/Qwen3-Embedding-0.6B` embeddings, `RAG_LLM_MAX_TOKENS=3000` |
| Provider requests | **26** (25 chat requests through `agent.llm` + 1 final-answer request) |
| Tokens reported by the provider | **106,461** |
| Cost reported by the provider | **$0.00** |
| Wall-clock time | **329.5 s** (includes local embedding-model load and retrieval) |
| Outcomes | `extraction_status: ok`, `matching_status: ok`; 60 criteria extracted from 17 retrieved opportunities, 10 opportunities exported (41 criteria scored) |
| Verdicts | 9 `met`, 32 `unclear`, 0 `not_met` |
| Models that actually served | `meta/muse-ember-1.1:free` for all 25 chat requests |

Caveats that belong with these numbers:

- The provider reports 26 requests but usage for the final-answer request was empty, so
  the 106,461 tokens cover the 25 requests routed through `agent.llm`. The answer
  request returned an empty completion within the token cap and the system fell back to
  the deterministic extractive answer (7,269 characters). That request may still have
  consumed tokens that the wrapper could not read.
- `RAG_LLM_MAX_TOKENS=3000` is higher than the code default of 700. The free models
  answered correctly with the larger cap; with 700 they returned empty completions. The
  harness sets the cap explicitly, and the recommended `.env` in [`SETUP.md`](SETUP.md)
  now includes it.
- Calls scale with the number of retrieved opportunities. The run retrieved 17
  opportunities, extracted their criteria, then kept the 10 requested by
  `RAG_AGENT_RESULT_LIMIT`. A smaller limit lowers the cost.
- A previous attempt the same day (`1f20c68a`, kept for traceability in
  [`measurements/README.md`](measurements/README.md)) used the 700-token cap: 62 provider
  attempts, 80,174 tokens and 382 s, but extraction fell back because the models
  returned empty answers. It is evidence of the fallback working, not of a good run.

## 3. AI-assisted build declaration

The full per-session log is [`../ai_log.md`](../ai_log.md); the summary is
[`../AI Manifest.md`](../AI%20Manifest.md). Declared entries:

| Date | Person | Tool / model | Tier | Task |
|---|---|---|---|---|
| 2026-11-07 | Team | Claude Sonnet 5.5 | Free tier | Project analysis, suggestions and architecture overview |
| 2026-11-18 | Team | OpenCode (DeepSeek V4.1 Flash Free) | Free tier | Walking skeleton: repo setup, state, pipeline, mock steps, UI, smoke test, README |
| 2026-11-27 | Team | OpenCode (DeepSeek V4.1 Flash Free) | Free tier | RAG layer: ingestion, embeddings, Chroma + BM25, grounded answers, tests, docs |
| 2026-11-30 | Team | OpenCode (DeepSeek V4.1 Flash Free) | Free tier | RAG production readiness: extraction, matching, evaluation harness, CLI, docs |
| 2026-11-30 | Team | OpenCode (DeepSeek V4.1 Flash Free) | Free tier | RAG without a local GPU: remote embeddings, regex chunking, backend switch, docs |
| 2026-12-11 | Team | OpenCode (DeepSeek V4.1 Flash Free) | Free tier | Hackathon documentation: architecture, setup, AI disclosure, Spanish tracker |
| 2026-12-12 | Team | OpenCode (DeepSeek V4.1 Flash Free) | Free tier | Documentation cleanup, index reconciliation, paid-model reference removed |
| 2026-12-12 | Team | OpenCode (DeepSeek V4.1 Flash Free) | Free tier | `agent/llm.py` import-time fix, diagram export, stale free-model ids, measured run |

**Declaration.** AI assistants wrote substantial parts of the code, tests, prompts and
documentation. All generated code was reviewed and executed locally; the verification
commands and their results are recorded in the log and in [`SETUP.md`](SETUP.md). No AI
tool listed here is a paid plan.

## 4. Human judgment section

### 4.1 What the agent does

- Retrieves public funding opportunities from the RAG index.
- Extracts eligibility requirements and keeps the source excerpt and URL.
- Compares each requirement with the founder profile.
- Produces a shortlist with `met` / `unclear` / `not_met` verdicts and required documents.
- Surfaces doubt as `unclear` instead of guessing.

### 4.2 What the human decides

At `checkpoint_1` the founder can **accept**, **edit**, **reject**, **add** an item or
criterion, and **confirm** the shortlist before export. Decisions are stored
append-only in the run state and reproduced in the exported report. The decision
whether to apply is never automated.

### 4.3 Why eligibility is not automated

- Eligibility depends on legal and factual details the source text may not contain.
- A wrong “you qualify” can waste a founder’s time or cause real harm.
- Funding rules change; the official call is the authority.
- The product is a reading aid, not legal or financial advice.

### 4.4 Code-enforced safeguards

- `met` requires explicit evidence; an unsupported `met` is downgraded to `unclear`.
- `not_met` requires an explicit contradiction.
- The exported report always carries the disclaimer that it is a reading aid, not an
  eligibility decision.
- Mock data is labelled as synthetic.
- Human decisions are append-only and persisted with a rationale.

## 5. Responsible AI section

### 5.1 Data used

| Data | Source | Notes |
|---|---|---|
| Funding opportunities | BDNS (Spain), EU Funding & Tenders API, French aids dataset | Public open data; each source’s terms apply. |
| Published corpus | HF dataset `Funding-finder/Funding_Finder_Dataset` | Parquet that the RAG index is built from. |
| Founder profile | Supplied by the user | Free text plus structured fields. |
| Uploaded documents (Space only) | Supplied by the user | Summarized by the chat model in `app.py`. |

### 5.2 Privacy

- When a chat model is enabled, the profile and retrieved excerpts are sent to the
  configured provider (OpenRouter). This is a real data-export boundary.
- Run JSON and reports are written locally under `data/runs/`, which is gitignored.
- This repository implements no authentication, multi-user isolation or retention
  policy. Do not describe the system as privacy-preserving or GDPR-compliant.
- The BDNS concessions endpoints can include beneficiary data that may identify
  natural persons; `src/extraction/BDNS_API.py` carries a GDPR warning.

### 5.3 Known limitations

- Geographic scope is limited to the integrated sources (Spain, France, EU).
- Coverage and freshness depend on the published dataset and index age.
- Eligibility text can be ambiguous, multilingual and split across documents.
- Free models share a quota and can return empty or invalid JSON; the deterministic
  fallback is conservative but not semantically deep.
- The measured run produced 32 `unclear` verdicts out of 41, which reflects how often
  the source text does not settle a criterion.
- The Gradio Space depends on files and secrets outside this repository.

### 5.4 Bias

No formal bias audit has been performed. Plausible sources of bias to test:

- **Coverage bias:** countries and languages with better open data are over-represented.
- **Language bias:** Spanish, French and English phrasing affects extraction quality.
- **Sector bias:** technology and innovation calls may be easier to match than
  agriculture, culture or social economy.
- **Profile bias:** founders who write detailed profiles receive better matches.

The project does not claim to be unbiased. A documented bias check remains open (see
[`README.md`](README.md) §5).

### 5.5 Failure cases

| Failure | Behaviour | User-visible signal |
|---|---|---|
| Retrieval fails | Falls back to mock data unless `--strict-rag` | `rag_status: error`, `data_mode: mock` |
| Index stale | Retrieval still runs | `index_status: stale` and warnings |
| Extraction fails | Deterministic fallback | `extraction_status: fallback` |
| Matching fails | Deterministic fallback | `matching_status: error` |
| Model rate-limited | Retries, then fallback model | Warning log, then extractive/rule output |
| Empty answer | Deterministic extractive answer | Answer still returned, grounded in sources |
| No evidence for `met` | Downgraded to `unclear` | Verdict plus evidence in the report |
| Empty shortlist | Checkpoint skipped | Run finishes with an empty shortlist |

## 6. Equal Access AI Policy

The challenge requires runtime models that any participant can use for free.

- Every runtime model is a `:free` OpenRouter variant or an open-weight local model.
- The local embedding backend (`Qwen/Qwen3-Embedding-0.6B`) uses no provider account or
  quota, and is the backend used in the measured run.
- The code does **not** enforce a free-only policy: any model id can be configured. The
  documentation and the measured configuration use only free variants.
- The code cannot verify quotas, billing or plan type. The team must confirm the plan on
  the provider dashboard and keep that evidence outside the public repository.
- No paid model is configured in the repository or the documented `.env`. An earlier
  paid-model recommendation was removed on 2026-12-12.

## 7. What remains open

Items that still need a human decision or an external action are tracked, with owners
and status, in [`README.md`](README.md) §5 and the final checklist in §7. They are not
duplicated here so this document stays a statement of what is true today. The main open
items are: confirming the provider plan outside the repo, the public Space URL and its
own model secret, the bias check, and the provider’s retention policy.
