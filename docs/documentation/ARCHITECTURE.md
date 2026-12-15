# Architecture — Funding Finder

> **Scope.** This document describes what the repository *actually implements* as of
> 2026-12-11. It is intentionally evidence-based: every claim maps to a file in this
> repository. Anything that is planned, aspirational, or only present in the Hugging
> Face Space is labelled as such.
>
> For the Spanish documentation tracker and submission checklist, see
> [`docs/documentation/README.md`](README.md). For the documentation index
> (canonical sources and dated index snapshots), see [`../../README.md`](../../README.md).

## 1. What the system does

Funding Finder is a **human-in-the-loop funding shortlist agent**. A founder supplies a
startup profile (free text and/or structured fields). The agent retrieves public funding
opportunities, extracts their eligibility requirements, compares each requirement with
the profile, pauses for a human review, and exports a Markdown/JSON report.

The agent is deliberately **not** an eligibility oracle. It reports:

- `met` only when the source text contains explicit evidence **and** the profile supports it,
- `not_met` only on an explicit contradiction,
- `unclear` in every other case.

The exported report always carries the disclaimer that it is *“a reading aid, not an
eligibility decision.”*

## 2. System at a glance

The repository contains two cooperating planes.

```mermaid
flowchart LR
    subgraph Data["Data plane (batch, offline)"]
        A["Public sources<br/>BDNS · EU · France"] --> B["Ingestion<br/>run_weekly.py · src/extraction"]
        B --> C["DuckDB<br/>data/funding.duckdb"]
        C --> D["dbt marts<br/>dim_opportunity"]
        D --> E["Published parquet<br/>HF dataset"]
        E --> F["RAG index build<br/>src/rag/ingest.py"]
    end

    subgraph Agent["Agent plane (runtime)"]
        G["Founder profile"] --> H["Pipeline<br/>agent/pipeline.py"]
        F --> H
        H --> I["Human checkpoint<br/>checkpoint_1"]
        I --> J["Report<br/>Markdown + JSON"]
    end

    F -.->|retrieved chunks| H
```

- **Data plane:** weekly ingestion of public funding calls into DuckDB, dbt
  normalization, publication of a parquet dataset, and construction of a hybrid
  Chroma + BM25 index.
- **Agent plane:** a small explicit state machine in `agent/` that runs the pipeline,
  persists state, waits for human decisions, and exports the report.

The two planes meet through `agent/rag_bridge.py`, which converts retrieval hits into
`Opportunity` objects.

## 3. Runtime pipeline

The pipeline is defined by two lists in [`agent/pipeline.py`](../../agent/pipeline.py):

```python
STEP_ORDER = ["retrieve", "extract", "matching", "checkpoint_1", "draft", "export"]
```

| Step | Function | Responsibility | Uses a model? |
|---|---|---|---|
| `retrieve` | `retrieve_step` | Load opportunities from the RAG index, or fall back to labelled mock data. | Embedding model only (remote or local). |
| `extract` | `extract_step` | Join all retrieved chunks per opportunity, then extract criteria, documents, deadline, amount and evidence. | Optional chat model; deterministic fallback otherwise. |
| `matching` | `matching_step` | Compare each criterion with the profile; enforce evidence rules. | Optional chat model, can batch the whole shortlist. |
| `checkpoint_1` | `checkpoint_1_step` | Pause until at least one `HumanDecision` exists for this checkpoint. | No. |
| `draft` | `draft_step` | Build the shortlist, counts, excluded items and disclaimers. Pure Python. | No. |
| `export` | `export_step` | Write the run JSON and the Markdown report. | No. |

```mermaid
flowchart TD
    S["Start: founder profile"] --> R["retrieve<br/>RAG hits or mock data"]
    R --> X["extract<br/>criteria + evidence"]
    X --> M["matching<br/>met / unclear / not_met"]
    M --> C{"Shortlist empty?"}
    C -->|yes| D["draft<br/>report assembly"]
    C -->|no| H["checkpoint_1<br/>status = waiting_for_human"]
    H -->|"HumanDecision records added"| D
    D --> E["export<br/>JSON + Markdown"]
    E --> F["End: done"]
```

Implementation notes:

- The runner saves state after every step, which is what makes pause/resume work.
- `MAX_STEPS_PER_RUN = 50` guards against accidental loops.
- An empty shortlist **skips the checkpoint** rather than blocking forever.
- `draft` and `export` are deterministic; they do not call a language model.

## 4. Human checkpoint (`checkpoint_1`)

The checkpoint is the core safety mechanism, not a UI afterthought.

```mermaid
sequenceDiagram
    participant Founder
    participant CLI as CLI / UI
    participant Pipeline
    participant State as RunState JSON

    Founder->>Pipeline: run(profile)
    Pipeline->>Pipeline: retrieve → extract → matching
    Pipeline->>State: status = waiting_for_human
    Pipeline-->>Founder: shortlist + checklists
    Founder->>CLI: review opportunities
    Founder->>CLI: accept / edit / reject / add / confirm
    CLI->>State: append HumanDecision(s)
    Founder->>CLI: resume(run_id)
    CLI->>Pipeline: checkpoint_1 sees decisions
    Pipeline->>Pipeline: draft → export
    Pipeline->>State: status = done
    Pipeline-->>Founder: report (Markdown + JSON)
```

Verified behaviour:

- [`agent/state.py`](../../agent/state.py) defines
  `DecisionAction = Literal["accept", "edit", "reject", "add", "confirm"]`.
- [`checkpoint_1_step`](../../agent/pipeline.py) returns early with
  `status="waiting_for_human"` while `state.decisions_for("checkpoint_1")` is empty.
- Human decisions are append-only and are persisted in the run JSON.
- The headless CLI auto-confirms the checkpoint unless `--pause` is passed
  ([`agent/cli.py`](../../agent/cli.py)); this is a testing convenience, not a product
  decision. The intended product path is `--pause`.

### Guardrails that do not depend on the model

These are enforced in code, not only in prompts:

1. **No evidence, no `met`.** Matching downgrades an unsupported `met` verdict to
   `unclear` ([`agent/matching.py`](../../agent/matching.py)).
2. **Contradiction required for `not_met`.** Ambiguity stays `unclear`.
3. **Evidence retention.** Every criterion keeps the source excerpt and URL.
4. **Deterministic fallback.** With no chat model configured, extraction and matching
   use conservative rule-based logic instead of failing.
5. **Fixed disclaimer.** The report states it is a reading aid, not an eligibility
   decision.
6. **Data-mode labelling.** Mock opportunities are explicitly marked as synthetic and
   must not be used to decide whether to apply.

## 5. Data plane and retrieval

### 5.1 Ingestion

- [`run_weekly.py`](../../run_weekly.py) orchestrates all sources, with per-source failure
  isolation and run logs. It is manual by design; the scheduled path is the GitHub
  Actions workflow. A failed source does not stop the run: missing raw tables are
  stubbed, dbt rebuilds the mart from the sources that did load, and the workflow
  publishes it (green, with a warning) as long as the mart was built.
- Source clients live in `src/extraction/`:
  - `BDNS_API.py` — Spanish BDNS/SNPSAP open-data API, with a rate limiter.
  - `EU_API.py` — EU Funding & Tenders API.
  - `fr_dlt.py` — French aids dataset.
- dbt models under `src/dbt/models/` normalize everything into the canonical
  `dim_opportunity` table, which is the only table the agent reads.

### 5.2 RAG layer

The retrieval layer lives in `src/rag/` and is documented in depth in
[`docs/rag.md`](../rag.md). Key properties:

| Concern | Implementation |
|---|---|
| Corpus | Published HF parquet (`Funding-finder/Funding_Finder_Dataset`). |
| Chunking | Structure-aware ~256-token chunks. |
| Embeddings | Remote `nvidia/nemotron-3.5-embed-1b:free` by default, or local open-weight `Qwen/Qwen3-Embedding-0.6B`. |
| Vector store | Chroma with cosine distance. |
| Keyword search | BM25. |
| Fusion | Reciprocal Rank Fusion (`RAG_USE_RRF=1` by default). |
| Query filters | Exact metadata filters plus optional inference and controlled relaxation. |
| Freshness | Index age checked against `RAG_INDEX_MAX_AGE_DAYS`; surfaced as `index_status`. |

```mermaid
flowchart LR
    Q["Profile / question"] --> E["Embedding<br/>remote or local"]
    Q --> B["BM25"]
    E --> V["Chroma vector search"]
    V --> RRF["Reciprocal Rank Fusion"]
    B --> RRF
    RRF --> H["Top-k hits"]
    H --> X["Extraction + matching"]
```

The agent bridge excludes direct awards by default and records relaxed filters so the
report can show when the search was loosened
([`agent/rag_bridge.py`](../../agent/rag_bridge.py)).

## 6. Model and provider abstraction

- [`agent/llm.py`](../../agent/llm.py) is a thin LiteLLM/OpenAI-compatible wrapper with:
  - JSON parsing, Pydantic validation, and **one repair retry**,
  - token/call accounting in `agent.state.Usage`,
  - retries with backoff, a circuit breaker, and optional fallback models
    (`src/rag/config.py`).
- No provider or model is hard-coded in the matching/extraction logic; configuration
  comes from `RAG_LLM_*` variables.
- Per-stage model overrides exist: `RAG_EXTRACTION_MODEL`, `RAG_MATCHING_MODEL`,
  `RAG_ANSWER_MODEL`. An empty value disables the LLM for that stage only.
- The full model/provider disclosure and the unresolved “which plan was used” questions
  live in [`docs/documentation/AI_DISCLOSURE.md`](AI_DISCLOSURE.md).

## 7. Observability and failure handling

Each run records four status fields, exported in the report’s **Data quality** block:

| Field | Values | Meaning |
|---|---|---|
| `rag_status` | `ok`, `error`, `disabled` | Retrieval result. |
| `extraction_status` | `ok`, `fallback`, `error`, `disabled` | Structured extraction result. |
| `matching_status` | `ok`, `error`, `disabled` | Profile matching result. |
| `index_status` | `ok`, `stale`, `error`, `unknown` | Index health at retrieval time. |

Additional reliability features:

- State is saved after every step, so a failed run can be reloaded and retried.
- `--strict-rag` makes the CLI fail instead of silently falling back to mock data.
- `python -m agent.cli doctor` checks index health and LLM configuration.
- Caches for query embeddings, extraction, matching and answers reduce repeat calls
  (see [`docs/rag.md`](../rag.md#cost-control-caches-batch-matching-and-per-stage-models)).

## 8. Deployment surfaces

### Headless CLI (this repository)

This is the fully reproducible surface:

```bash
python -m agent.cli run --profile profile.json --pause
python -m agent.cli resume <run_id>
python -m agent.cli doctor
```

### Gradio Space (`app.py`)

`app.py` is the deployed Hugging Face Space entry point and runs the same agent as the
CLI: it calls `agent/pipeline.py` with `RAG_AGENT_ENABLED=1` and `strict_rag=True`, so the
demo cannot silently fall back to mock data. The index is the published
`carlosfr05/funding_finder_index` dataset (same 22,048 records and 31,561 chunks as the
local build), downloaded once through `snapshot_download` and exposed as
`RAG_INDEX_DIR`; embeddings are remote, so the Space needs no GPU.

The Space repository contains `app.py`, `agent/`, `src/rag/`, `ui/` and
`requirements-space.txt` (renamed to `requirements.txt`); its only secret is
`OPENROUTER_API_KEY`. Running `python app.py` in this repository works too: it uses
`data/rag_index` when that directory holds a Chroma database and otherwise downloads the
published one.

## 9. Known implementation risks (verified)

These are real, current issues that affect reliability or the submission. They are
recorded here instead of being silently fixed, because fixes are outside the scope of a
documentation-only change.

1. **Import-time side effects in `agent/llm.py` — fixed 2026-12-12.**
   - Previously the module called `sys.exit(...)` at import time when
     `OPENROUTER_API_KEY` was missing, and a stray top-level block built a client and
     performed a chat completion, printing the answer to stdout **on import**.
   - Consequence: importing `agent.llm` (directly or through extraction/matching) could
     make a real network request, print unrelated output, or terminate the process.
   - Fix applied: the `sys.exit`, the module-level `OpenAI` client, `MODEL` and the demo
     completion were removed. A missing key now raises `LLMNotConfiguredError` only when
     a call is attempted. Verified with `python -m py_compile agent/llm.py` and by the
     measured run in [`measurements/`](measurements/).
2. **The deployed Space can lag behind this repository.** The live build still runs the
   older ZeroGPU `app.py` and now fails with `NameError: name 'spaces' is not defined`,
   because `spaces` is no longer installed. Redeploy with this repository's `app.py`,
   `agent/`, `src/rag/`, `ui/` and `requirements-space.txt` (renamed to
   `requirements.txt`), and set `OPENROUTER_API_KEY`.
3. **`main.py` is empty.** It is not an entry point.
4. **README/plan drift.** Some root README sections describe intended product behaviour,
   not implemented behaviour. The new docs separate the two.
5. **Free-tier claims are not verified by code.** The code cannot know which account
   plan or quota a key belongs to. See `docs/documentation/AI_DISCLOSURE.md`.

## 10. Extension points

- Add a pipeline step: write `my_step(state) -> state`, register it in `STEP_FUNCTIONS`,
  and insert its name in `STEP_ORDER` (documented at the top of `agent/pipeline.py`).
- Add a data source: implement a client under `src/extraction/`, wire it into
  `run_weekly.py`, and add a staging model.
- Add a UI: keep `RunState` as the contract; the CLI and Gradio Space are both thin
  clients over the same state machine.
- Add evaluation fixtures: `tests/fixtures/rag_eval.json` feeds the reproducible
  evaluation script.

## 11. Exported diagrams (PNG/SVG)

The four Mermaid diagrams in this document were exported on **2026-12-12** so they
can be attached to the Devpost submission without relying on a Markdown renderer.
The `.mmd` files are the editable sources; the SVG is the preferred format for
Devpost and the PNG is a fallback for platforms that do not accept SVG.

| Diagram | Source | Vector | Raster |
|---|---|---|---|
| [System at a glance](#2-system-at-a-glance) | [`system-planes.mmd`](diagrams/system-planes.mmd) | [`SVG`](diagrams/system-planes.svg) | [`PNG`](diagrams/system-planes.png) |
| [Runtime pipeline](#3-runtime-pipeline) | [`runtime-pipeline.mmd`](diagrams/runtime-pipeline.mmd) | [`SVG`](diagrams/runtime-pipeline.svg) | [`PNG`](diagrams/runtime-pipeline.png) |
| [Human checkpoint](#4-human-checkpoint-checkpoint_1) | [`human-checkpoint.mmd`](diagrams/human-checkpoint.mmd) | [`SVG`](diagrams/human-checkpoint.svg) | [`PNG`](diagrams/human-checkpoint.png) |
| [RAG retrieval flow](#5-data-plane-and-retrieval) | [`rag-retrieval.mmd`](diagrams/rag-retrieval.mmd) | [`SVG`](diagrams/rag-retrieval.svg) | [`PNG`](diagrams/rag-retrieval.png) |

Regenerate an export with Mermaid CLI:

```bash
npx -y @mermaid-js/mermaid-cli \
  -i docs/documentation/diagrams/system-planes.mmd \
  -o docs/documentation/diagrams/system-planes.svg \
  -b transparent

npx -y @mermaid-js/mermaid-cli \
  -i docs/documentation/diagrams/system-planes.mmd \
  -o docs/documentation/diagrams/system-planes.png \
  -b white --size 2400
```

Mermaid CLI downloads a headless browser on first use. If the environment already
has one, point it at the binary with `-p puppeteer-config.json` instead of
downloading another copy.
