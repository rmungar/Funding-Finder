# AI Disclosure and Responsible AI — Funding Finder

Submission: **AI Agents for Founders Challenge — HETIC 2026**.

This document declares every model, provider and tool that Funding Finder uses at
runtime, the access plan, a **measured** calls-and-tokens figure for one full run, the
AI-assisted build record, the human-judgment design, and the responsible-AI limits.
Everything here is verifiable from the repository or from the evidence file
[`measurements/2026-12-12-usage.json`](measurements/2026-12-12-usage.json), or is
explicitly identified as a team confirmation.

**Free-access declaration (team confirmation, 2026-12-15):** Every AI model used for
development, evaluation, runtime, and demo production was either open-weight or
accessed through a free tier; every AI tool was used through a free tier. The team
confirms that no paid model, paid subscription, paid API plan, or purchased credit was
used.

The demo-video tools (text-to-speech, background music and the closing animation) are
declared separately in [Demo video production tools](#31-demo-video-production-tools-not-runtime). They are
**not** runtime dependencies of the agent.

Related documents: [`README.md`](../../README.md) (documentation index, English),
[`README.md`](README.md) (submission tracker, Spanish),
[`ARCHITECTURE.md`](ARCHITECTURE.md), [`SETUP.md`](SETUP.md), [`../rag.md`](../rag.md),
[`../ai_log.md`](../ai_log.md).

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

The deterministic fallback needs **no model at all**. When `RAG_LLM_MODEL` is empty,
extraction uses rule-based eligibility cues and matching uses category rules, so the
pipeline still runs with no provider account.

Two free-model ids that earlier documents named are no longer valid and were replaced
on 2026-12-12: an earlier OpenRouter chat id that the provider has since moved to a
paid-only slug, and `openrouter/free` as a chat target (the router answered “No
endpoints available”). They are recorded here only to explain the change; no paid model
is configured anywhere.

### 1.1 Plan used

The documented default chat and remote embedding models are `:free` OpenRouter
variants; the local embedding model is open-weight. OpenRouter free endpoints are
subject to provider-defined quotas and rate limits, which may change. The team confirms
that the accounts and services actually used for this project were accessed on free
tiers or with open-weight models, with no paid plan or purchased credits.

### 1.2 Pipeline stages and model use

| Stage | Model use | Fallback when no model is configured |
|---|---|---|
| `retrieve` | Query embedding (remote or local). | Deterministic retrieval against the index; mock data without an index. |
| `extract` | Chat model returns validated JSON: criteria, evidence, documents, deadline, amount. | Rule-based sentence extraction with eligibility cues. |
| `matching` | Chat model compares criteria with the profile, optionally batched. | Deterministic category rules (`location`, `stage`, `financial`, `sector`, `other`). |
| `checkpoint_1` | None. | Human decisions are required. |
| `draft` | None; deterministic assembly. | — |
| `export` | None; writes JSON and Markdown. | — |

Since 2026-12-13 the Gradio Space (`app.py`) runs this same pipeline; the earlier
search-and-chat interface it replaced was retired.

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
  the 106,461 tokens cover the 25 requests routed through `agent.llm`. That request
  returned an empty completion and the system fell back to the deterministic extractive
  answer (7,269 characters); it may still have consumed tokens the wrapper could not read.
- `RAG_LLM_MAX_TOKENS=3000` is higher than the code default of 700 (with 700 the free
  models returned empty completions), and calls scale with the number of retrieved
  opportunities, so a smaller `RAG_AGENT_RESULT_LIMIT` lowers the cost.

The earlier 700-token attempt, the full configuration and the reproduction command are
in [`measurements/README.md`](measurements/README.md).

## 3. AI-assisted build declaration

Every AI tool used to write code, prompts, tests, copy or documentation, or to
produce the demo video, is declared below. The per-session log, with the verification
notes for each session, is [`../ai_log.md`](../ai_log.md).

| Tool / model | Sessions | Tier | Role in the build |
|---|---|---|---|
| Claude Sonnet 5.5 | 1 (2026-11-07) | Free tier | Project analysis, suggestions and architecture overview |
| OpenCode (DeepSeek V4.1 Flash Free) | 7 (2026-11-18 → 2026-12-12) | Free tier | Walking skeleton, RAG layer, extraction/matching, CLI and tests, documentation, reliability fix and measured run |
| GitHub Copilot (Copilot SDK in VS Code; model ID not exposed) | 1 (2026-12-15) | Free use (team confirmation) | Review and edits to the AI disclosure and submission documentation |

**Declaration.** AI assistants wrote substantial parts of the code, tests, prompts and
documentation. All generated code was reviewed and executed locally; the verification
commands and their results are recorded in the log and in [`SETUP.md`](SETUP.md). No AI
tool listed here is a paid plan.

### 3.1 Demo video production tools (not runtime)

These tools produced assets for the submission video only. They are not imported
anywhere in the repository and are never called by the agent.

| Tool | Model | Tier | Role in the video |
|---|---|---|---|
| SpeechGen | Text-to-speech service | Free usage only | Voiceover narration |
| Higgsfield | Magi-2 | Free tier (account created to obtain free tokens) | Final animated graph |
| Mubert (`mubert.com/render`) | Music generation | Free tier (account created to obtain free renders) | Background music, generated from a text prompt |

All three were used on free accounts: no paid plan, no purchased credits and no
payment method were needed. Only the narration text, a generic illustration of the
pipeline and a generic music prompt were submitted; no API keys, credentials or real
founder-profile data were sent to any of these services. The Mubert track is background
music for the video, not an asset of the product. Its free plan requires attribution, so
the video description credits it with the line the service provides:

> Music generated by Mubert https://mubert.com/render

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

### 5.2 Privacy

- When a chat model is enabled, the profile and retrieved excerpts are sent to the
  configured provider (OpenRouter by default). This is a real data-export boundary.
- Run JSON and reports are written locally under `data/runs/`, which is gitignored.
- This repository implements no authentication, multi-user isolation or retention
  policy. Do not describe the system as privacy-preserving or GDPR-compliant.
- The BDNS concessions endpoints can include beneficiary data that may identify
  natural persons; `src/extraction/BDNS_API.py` carries a GDPR warning.

### 5.3 Known limitations

- Geographic scope is limited to the integrated sources (Spain, France, EU).
- Coverage and freshness depend on the published dataset and index age.
- Eligibility text can be ambiguous, multilingual and split across documents.
- Free models are subject to provider quotas and can return empty or invalid JSON; the
  deterministic fallback is conservative but not semantically deep.
- The measured run produced 32 `unclear` verdicts out of 41, which reflects how often
  the source text does not settle a criterion.
- The Gradio Space needs `OPENROUTER_API_KEY` and downloads the 644 MB index from
  Hugging Face on first use; it needs no GPU.

### 5.4 Bias

The formal audit is documented in
[`BIAS_AUDIT.md`](BIAS_AUDIT.md). It found a corpus heavily concentrated in Spanish
and BDNS opportunities (91.51%), weaker extraction in controlled English samples, and
geographic and sector coverage limitations. It distinguishes confirmed findings from
risks and untested areas; no demographic fairness metrics were used because reliable
demographic data is unavailable.

The project does not claim to be unbiased. See the audit for methodology, sample sizes,
metrics, risk ratings, and limitations.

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

- The documented default chat and remote embedding models are `:free` OpenRouter
  variants; the local embedding model (`Qwen/Qwen3-Embedding-0.6B`) is open-weight and
  was used in the measured run.
- The code does **not** enforce a free-only policy: any model id can be configured. The
  documented and measured configuration uses only free variants and open-weight models.
- **Team confirmation:** no paid model, subscription, API plan, or purchased credit was
  used for development, testing, runtime, or demo production. The code cannot inspect
  provider billing or enforce this policy; model use is documented in
  [Runtime models and providers](#1-runtime-models-and-providers),
  [Measured calls and tokens per run](#2-measured-calls-and-tokens-per-run) and
  [AI-assisted build declaration](#3-ai-assisted-build-declaration).
- No paid model is configured in the repository or the documented `.env`. An earlier
  paid-model recommendation was removed on 2026-12-12.

## 7. What remains open

Items that still need a human decision or an external action are tracked, with owners
and status, in [`README.md`](README.md) ([Información pendiente](README.md#5-información-pendiente))
and the [final checklist](README.md#7-checklist-final-de-envío). The main open
items are recording the exact runtime model used in the final demo (if it differed from
the measured run), identifying the Copilot model used for this documentation session
(its ID was not exposed), confirming the public Space URL, and documenting the
provider’s retention policy.
