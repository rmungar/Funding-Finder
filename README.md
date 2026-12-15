
# Funding Opportunities Finder

> An agent that takes a description of your startup and its stage, searches for public funding opportunities (grants, accelerators, competitions), reads their eligibility requirements, and returns a shortlist with a checklist per opportunity. **You decide which ones to apply to.**

---

## Start here

Each row is the canonical source for its topic; when two documents disagree, the row wins.

| Topic | Document |
|---|---|
| Submission tracker, risks and checklist (ES) | [`docs/documentation/README.md`](docs/documentation/README.md) |
| Implemented architecture and known risks | [`docs/documentation/ARCHITECTURE.md`](docs/documentation/ARCHITECTURE.md) |
| Setup and local usage | [`docs/documentation/SETUP.md`](docs/documentation/SETUP.md) |
| Runtime models, AI disclosure and responsible AI | [`docs/documentation/AI_DISCLOSURE.md`](docs/documentation/AI_DISCLOSURE.md) |
| Time-Saved Report (EN) | [`docs/documentation/TIME_SAVED.md`](docs/documentation/TIME_SAVED.md) |
| Measured calls, tokens and wall-clock time | [`docs/documentation/measurements/`](docs/documentation/measurements/) |
| RAG internals | [`docs/rag.md`](docs/rag.md) |
| AI tools used to build the project | [`docs/ai_log.md`](docs/ai_log.md) |
| Challenge brief | [`docs/Summary.md`](docs/Summary.md) |

### Index snapshots

The index has been built more than once (an earlier local Qwen build and the published
remote-embedding index), so opportunity and chunk counts differ between documents. Do not
mix them; the dated table is in
[Index snapshots in `docs/rag.md`](docs/rag.md#index-snapshots).
`python -m src.rag.cli stats` is the authority for the index on your machine, and
[`filtros-desplegables-oportunidades.md`](filtros-desplegables-oportunidades.md) is a dated
snapshot of the published index.

> **Status note.** Sections 1–14 describe the product vision and may include intended
> behaviour. For what the code actually implements, use the technical docs above. In
> particular, the shipped interface is the Gradio Space (`app.py`), not Streamlit.

---

## Table of Contents

1. [Overview](#1-overview)
2. [What It Does](#2-what-it-does)
3. [How It Works (Flow)](#3-how-it-works-flow)
4. [Human Checkpoint and Design Principles](#4-human-checkpoint-and-design-principles)
5. [Use Cases](#5-use-cases)
6. [Data Sources](#6-data-sources)
7. [Architecture](#7-architecture)
8. [Output Format](#8-output-format)
9. [Known Limitations](#9-known-limitations)
10. [Risks and Time Sinks](#10-risks-and-time-sinks)
11. [Evaluation and Quality](#11-evaluation-and-quality)
12. [Legal and Ethical Considerations](#12-legal-and-ethical-considerations)
13. [MVP Scope and Roadmap](#13-mvp-scope-and-roadmap)
14. [Competition and Differentiation](#14-competition-and-differentiation)
15. [Installation and Usage](#15-installation-and-usage)
16. [License](#16-license)
17. [MIA Tutor Documentation](#17-MIA-course-report-in-Spanish)

---

## 1. Overview

Finding early-stage funding is slow, fragmented, and full of fine print. This project automates the most tedious part: **discovering relevant opportunities and reading their requirements**, leaving the final decision to the founder.

The agent never states that "you meet the requirements." It presents evidence, flags doubts, and defers confirmation to a human.

## 2. What It Does

- Receives a description of the startup (sector, stage, location, team, revenue, etc.).
- Searches for public opportunities: grants, accelerators, and competitions.
- Reads and extracts the eligibility criteria of each one.
- Produces a **prioritized shortlist** with a **checklist per opportunity**:
  - criteria that **appear to be met** (with a source citation),
  - criteria that are **unclear** or ambiguous,
  - criteria that **are not met**,
  - **required documents** and **deadlines**.

## 3. How It Works (Flow)

1. **Profile:** the founder describes their startup (or fills in a structured form).
2. **Discovery:** the agent queries the configured sources.
3. **Extraction:** the requirements text is parsed (HTML, PDF, multiple languages).
4. **Matching:** criteria are compared against the profile, one by one.
5. **Report:** shortlist plus checklists, with links and a last-verified date.
6. **Human checkpoint:** the founder reviews, corrects, and decides.

## 4. Human Checkpoint and Design Principles

- The founder **confirms the eligibility reading** of each opportunity and **decides which ones to apply to**.
- Forbidden wording: "you meet the requirements." Allowed wording: "according to the source text, this criterion appears met / is unclear / is not met."
- **Traceability:** every claim links to its source (URL, PDF page, excerpt).
- **Honesty under doubt:** when something is ambiguous, mark it "unclear" rather than guess.
- **Temporal transparency:** always show the last-verified date for each piece of data.

## 5. Use Cases

- Early-stage funding (pre-seed, seed).
- Student founders.
- **Non-dilutive** funding (grants, prizes, public programs).

## 6. Data Sources

Only sources that can be accessed **legally and reliably** will be used. To be defined and prioritized:

- Official portals (national, regional, and EU funding calls).
- Open data APIs from public administrations.
- Accelerator, competition, and program websites.
- Official gazettes (e.g. national and regional bulletins, the EU Official Journal).
- Manual upload of opportunities by the user (link or PDF).

Selection criteria: cost, stability, reuse license, geographic coverage, and update frequency.

## 7. Architecture

Proposed modules:

| Module | Responsibility |
|---|---|
| Ingestion | Source connectors, scraping/APIs, document download |
| Normalization | Cleaning, language detection, PDF/HTML to structured text |
| Storage | Opportunities database with versioning and verification date |
| Extraction | Pulling out criteria, deadlines, amounts, and required documents |
| Matching | Comparing criteria with the founder's profile |
| Reporting | Generating the shortlist and checklists |
| Interface | Profile input and human review (checkpoint) |

## 8. Output Format

Example checklist per opportunity:

```markdown
### Opportunity name
- Organization: ...
- Deadline: dd/mm/yyyy (verified on dd/mm/yyyy) — [source](URL)
- Amount / type: ...

**Criteria**
- ✅ Appears to be met: ... (quote + link)
- ❓ Unclear: ... (reason for doubt)
- ❌ Appears not to be met: ...

**Required documents**
- [ ] ...
- [ ] ...

**Founder action:** confirm reading · decide whether to apply
```

## 9. Known Limitations

- Funding calls **change and close**: outdated data is a real risk.
- Eligibility text is often **ambiguous**, and comes in **different languages and formats**.
- The tool is **only as good as the sources** that can be accessed legally and reliably.
- It does not replace professional advice or reading the official terms.

## 10. Risks and Time Sinks

- Finding **free, reliable data sources**.
- **Scraping** and **PDF parsing**.
- **Keeping data up to date** and **verifying deadlines**.
- Heavy data work can eat the whole schedule: narrow the geographic scope and the number of sources early.

## 11. Evaluation and Quality

- A hand-labeled reference set of opportunities.
- Metrics: precision/recall of extracted criteria, rate of correct deadlines, share of criteria correctly marked "unclear."
- Review of cases where the agent is overconfident.
- Freshness control: alerts for data older than a set threshold.

## 12. Legal and Ethical Considerations

- Respect terms of use, `robots.txt`, and data reuse licenses.
- Privacy: the startup profile may contain sensitive information; define what is stored and for how long.
- Avoid promising outcomes: the tool informs, it does not guarantee funding.

## 13. MVP Scope and Roadmap

**MVP**
- One region/country and a small set of sources.
- Profile input + report with checklists + human checkpoint.

**Later**
- More sources and countries, multilingual support.
- Alerts for new opportunities and deadline changes.
- Application tracking and calendar.
- Help preparing documentation.

## 14. Competition and Differentiation

This is an **uncommon** product, though it overlaps with existing grant-finder tools. Possible differentiators: traceable eligibility reading, honesty about ambiguity, focus on early-stage startups, and an explicit human checkpoint.

## 15. Installation and Usage

**Status:** walking skeleton. The complete flow works end to end with synthetic
mock data. `agent/llm.py` defines the interface for the next iteration. The
optional RAG layer (see below) can already retrieve real opportunities from the
published dataset and answer with a configurable LLM.

### Local setup

Requirements: Python 3.11 or newer (the RAG layer was validated on 3.14).

```bash
python scripts/setup.py
```

The script creates `.venv`, installs the requirements and copies `.env.example`
to `.env` without overwriting an existing file. Add your `OPENROUTER_API_KEY` to
`.env` before running the app. See
[`docs/documentation/SETUP.md`](docs/documentation/SETUP.md) for Windows,
macOS/Linux and CLI instructions.

This iteration ships the headless pipeline: the run pauses at the human
checkpoint, human decisions are submitted programmatically, and the final
report is exported as Markdown and JSON. The deployed interface is the Gradio
Space (`app.py`), which runs this same agent pipeline; it needs
`OPENROUTER_API_KEY` and downloads the published index on first use.
`python scripts/smoke_test.py` exercises the same pipeline end to end.

### Headless check

The smoke test proves the pause/resume flow without the UI:

```bash
python scripts/smoke_test.py
```

### Gradio UI

```bash
python app.py
```

The same pipeline behind a form: free-text profile, dropdowns for country, sector,
who is applying and funding type (mapped to the exact filters the index understands),
per-criterion verdicts, human checkpoint and the Markdown report. It uses the local
`data/rag_index` when present and otherwise downloads the published index; the only
secret is `OPENROUTER_API_KEY`.

### RAG search (optional)

`src/rag/` indexes the parquet published in
[`Funding-finder/Funding_Finder_Dataset`](https://huggingface.co/datasets/Funding-finder/Funding_Finder_Dataset)
with the same approach as the team's original RAG tutorial notebook (256-token
chunks, Chroma + BM25); the notebook itself is not shipped in this repository.
Embeddings and answers run on free OpenRouter models by default
(`OPENROUTER_API_KEY`), so no GPU or model download is needed;
`RAG_EMBEDDING_BACKEND=local` switches back to `Qwen3-Embedding-0.6B` on
`sentence-transformers`. See [`docs/rag.md`](docs/rag.md) for the full guide.

```bash
python -m src.rag.cli ingest --limit 200     # quick validation
python -m src.rag.cli ingest --rebuild       # full corpus (~21k rows; chunk count varies by build)
python -m src.rag.cli ask "¿Hay ayudas para una startup de IA?"
python -m src.rag.cli stats                  # chunks, model, age, staleness
python -m src.rag.cli doctor                 # index + freshness + LLM checks
python scripts/rag_smoke_test.py             # end-to-end check
python scripts/rag_quality_test.py           # quality checks on a full index
python scripts/rag_eval.py --unit-only       # reproducible eval, no model/network
```

Free-tier requests are shared: ~50/day for the whole RAG (one full ingest is
~31), 1,000/day after a $10 top-up. If the answer model is rate-limited, `ask`
returns the grounded extractive answer instead of failing.

> **Verify before submission.** Free-tier limits and plan terms change. Check the
> current limits on the provider page, and confirm that every key used at runtime is on
> a free plan or a zero-spend limit. See
> [`docs/documentation/AI_DISCLOSURE.md`](docs/documentation/AI_DISCLOSURE.md).

The agent now optimises its LLM usage locally: query embeddings are reused
across filter relaxations, extraction and matching are cached per opportunity
in `data/cache/rag/`, and the whole shortlist is matched in one batched request
(`RAG_AGENT_BATCH_MATCHING=1`). `RAG_AGENT_GENERATE_ANSWER=0` removes the
redundant "Respuesta RAG" section, and `RAG_ANSWER_CACHE_ENABLED=1` caches
complete answers. A warm run costs **0 chat requests** (or 1 if the extra answer
is enabled). See [*Cost control*](docs/rag.md#cost-control-caches-batch-matching-and-per-stage-models).

Setting `RAG_AGENT_ENABLED=1` makes the agent pipeline start with a `retrieve` step and
use real opportunities instead of the synthetic ones. The pipeline then
extracts structured requirements from each call and compares them with the
profile: `met` only with explicit evidence, `not_met` only on a contradiction,
`unclear` otherwise. `--strict-rag` fails instead of falling back to mock data.

```bash
python -m agent.cli run --profile profile.json --strict-rag
python -m agent.cli resume <run_id>
python -m agent.cli doctor
python -m pytest -q
```

### Folder map

```text
agent/                 # headless agent plane (the reproducible entry point)
  state.py             # RunState and serializable sub-models
  pipeline.py          # step functions and the runner (mock or RAG data)
  rag_bridge.py        # RAG hits -> Opportunity / grounded answer
  extraction.py        # structured requirements (LLM JSON or deterministic)
  matching.py          # profile vs criteria (met / unclear / not_met)
  prompts.py           # extraction and matching prompts
  llm.py               # LiteLLM JSON wrapper, repair retry, usage tracking
  cli.py               # python -m agent.cli run/resume/doctor
src/
  config.py            # ingestion paths and environment defaults
  rag/                 # retrieval layer (see docs/rag.md)
    config.py          # RAG_* environment variables
    dataset.py         # HF parquet download and normalization
    chunking.py        # structure-aware 256-token chunks
    embeddings.py      # OpenRouter remote embedder + local Qwen3 wrapper
    store.py           # Chroma collection (cosine)
    retriever.py       # vector + BM25 hybrid search
    filters.py         # exact metadata filters extracted from the question
    locations.py       # city/region tags derived from the call text
    generator.py       # LiteLLM prompt and extractive fallback
    service.py         # RagService.search() / RagService.ask()
    cache.py           # atomic local JSON cache (extraction/matching/answers)
    ingest.py          # ingest pipeline
    cli.py             # python -m src.rag.cli
  extraction/          # source clients: BDNS_API.py, bdns_dlt.py, EU_API.py,
                       # eu_dlt.py, fr_dlt.py
  dbt/                 # dbt project: staging, marts, snapshots, profiles
run_weekly.py          # manual ingestion of BDNS, EU and French aids
data/                  # ignored by git
  runs/                # run JSON + Markdown exports
  rag_index/           # Chroma index + manifest
  rag_cache/           # Hugging Face parquet cache
  cache/rag/           # extraction/matching/answer cache
  ingestion_runs/      # ingestion manifests (latest.json + timestamped copies)
docs/
  documentation/       # submission package: tracker, architecture, setup, disclosure
  rag.md               # canonical RAG guide
  ai_log.md            # AI tools and models used while building
  Summary.md           # challenge brief
scripts/
  smoke_test.py        # headless end-to-end check
  rag_smoke_test.py    # RAG ingest + search + answer check
  rag_quality_test.py  # index, retrieval, filters, agent and CLI checks
  rag_eval.py          # reproducible retrieval/extraction/matching evaluation
ui/                    # Gradio rendering and review helpers for the agent
app.py                 # Gradio UI: drives agent/pipeline.py (local and Space)
catalog.py, i18n.py, profile.py, chat_rag.py, pipeline.py
                       # Chat and Pipeline tabs of the Space UI
ui/results.py, ui/review.py
                       # old Search-tab rendering; no longer imported
requirements-space.txt # trimmed dependency set for the Space
tests/
  test_extraction.py   # deterministic + mocked LLM JSON, repair, fallback
  test_matching.py     # met / unclear / not_met and safety guards
  test_pipeline.py     # Space workflow-dispatch request shape
  test_pipeline_rag.py # RAG pipeline, empty index, strict mode, staleness
  test_rag_bridge.py   # RAG hits -> Opportunity bridge
  test_rag_service.py  # stats / doctor / search / ask contract
  test_rag_optimizations.py # query/content cache, batch matching, answer cache
  test_rag_config.py, test_rag_embeddings.py, test_rag_filters.py,
  test_rag_generator.py
.github/workflows/     # ingestion, index build and model-free RAG checks
requirements.txt
```

### What is mocked

- Three synthetic funding opportunities with mock requirements and evidence,
  used only when `RAG_AGENT_ENABLED` is unset or RAG retrieval fails.
- Without `RAG_LLM_MODEL`, the `extract` and `matching` steps use conservative
  deterministic rules; with a model they use validated JSON with a repair retry.
- Mock deadlines, amounts and quotes are demo data and are labelled as such on
  screen and in the exported report. RAG-mode verdicts always keep their
  evidence and source URL and remain a reading aid, not an eligibility decision.

### Environment variables

The setup script creates `.env` from `.env.example`; edit it locally (it is
ignored by git). The default free setup only needs these values:

```dotenv
OPENROUTER_API_KEY=sk-or-v1-...
RAG_EMBEDDING_BACKEND=openrouter
RAG_EMBEDDING_MODEL=nvidia/nemotron-3.5-embed-1b:free
RAG_EMBEDDING_BATCH_SIZE=2048
RAG_LLM_MODEL=openrouter/meta/muse-ember-1.1:free
RAG_LLM_FALLBACK_MODEL=openrouter/nvidia/nemotron-3.5-super-vl:free
RAG_LLM_MAX_TOKENS=3000
```

Everything else has a default in `src/config.py` and `src/rag/config.py`; see
[`docs/rag.md`](docs/rag.md) for the full list. `RAG_EMBEDDING_BACKEND=local`
switches to Qwen3 on your own machine, and the deterministic RAG fallback runs
without any key.


## 16. License

This project is licensed under the [MIT License](LICENSE.md).

---

## 17. MIA course report in Spanish

The Spanish project report for the **MIA · 26–27 tutor** (*Proyecto 1: Un asistente para una empresa*, Option C — AI Agents for Founders Challenge, HETIC) is at:

[`docs/documentation/INFORME_PROYECTO.md`](docs/documentation/INFORME_PROYECTO.md)

It explains the agent's use of natural language processing, why it is useful and when it is feasible, which decisions remain in human hands, the architecture and technical details, the traces and evidence, and each team member's contribution.
