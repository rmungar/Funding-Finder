# Setup and Local Usage — Funding Finder

> **Verified on 2026-12-12.** These instructions were checked against the repository at
> that date: `python scripts/smoke_test.py` passes, `python -m pytest -q` reports
> `84 passed`, and the CLI pause/resume flow completes in mock mode.
>
> The technical docs are in English. The Spanish documentation tracker is
> [`docs/documentation/README.md`](README.md). The full documentation index is
> [`docs/README.md`](../README.md).

## 1. Prerequisites

- **Python 3.11 or newer.** CI runs Python 3.12; local checks were run on Python 3.14.
- **Git.**
- A free **OpenRouter** API key (or another OpenAI-compatible endpoint) for the model
  steps. A deterministic fallback exists, but see the caveat in §7 before running
  without a key.

No GPU is required for the default remote-embedding setup. A local embedding backend is
optional but downloads the open-weight `Qwen/Qwen3-Embedding-0.6B` model.

## 2. Clone and create a virtual environment

```powershell
# Windows PowerShell
git clone https://github.com/rmungar/Funding-Finder.git
cd Funding-Finder
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

```bash
# macOS / Linux
git clone https://github.com/rmungar/Funding-Finder.git
cd Funding-Finder
python -m venv .venv
source .venv/bin/activate
```

## 3. Install dependencies

The full dependency set includes ingestion (`dlt`, `dbt-duckdb`), RAG
(`chromadb`, `sentence-transformers`, `torch`) and tests. It is large.

```bash
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Known packaging notes:

- `requirements.txt` lists `streamlit`, but the deployed UI in `app.py` is **Gradio**;
  `gradio` is not listed. This does not affect the CLI or the pipeline.
- `app.py` (the Hugging Face Space) additionally needs `common.py`, which is not in this
  repository. See §8.

## 4. Configure environment variables

Create a local `.env` file in the repository root. `.env` is already listed in
`.gitignore`; never commit it and never paste its contents into docs, issues or the
demo video.

Minimal example (replace the placeholder with your own key):

```dotenv
OPENROUTER_API_KEY=<your-openrouter-key>
RAG_EMBEDDING_BACKEND=openrouter
RAG_EMBEDDING_MODEL=nvidia/nemotron-3.5-embed-1b:free
RAG_EMBEDDING_BATCH_SIZE=2048
RAG_LLM_MODEL=openrouter/meta/muse-ember-1.1:free
RAG_LLM_FALLBACK_MODEL=openrouter/nvidia/nemotron-3.5-super-vl:free
RAG_LLM_MAX_TOKENS=3000
```

Useful switches:

| Variable | Default | Effect |
|---|---|---|
| `RAG_AGENT_ENABLED` | `0` | `1` makes the agent retrieve real opportunities instead of mock data. |
| `RAG_EMBEDDING_BACKEND` | `openrouter` | `local` uses `Qwen/Qwen3-Embedding-0.6B` on your machine. |
| `RAG_LLM_MODEL` | empty | Empty disables chat models and uses deterministic extraction/matching. |
| `RAG_LLM_MAX_TOKENS` | `700` | Raise to ~`3000` for the free models: with 700 they return empty completions. The measured run used 3000. |
| `RAG_AGENT_RESULT_LIMIT` | `10` | Number of retrieved opportunities fed to the agent. |

Every `RAG_*` variable and its default is defined in
[`src/rag/config.py`](../../src/rag/config.py). Ingestion paths and source settings are in
[`src/config.py`](../../src/config.py). The full reference is
[`docs/rag.md`](../rag.md#configuration).

> **Do not** put real keys in `README.md`, `docs/`, shell history, or screenshots. The
> root README uses a placeholder such as `sk-or-v1-...`; that is not a secret.

## 5. Run the headless pipeline (recommended first check)

Create a profile JSON file. Only `description`, `sector`, `stage`, `location` and
`budget` are used by the matching rules, but extra fields are accepted.

```json
{
  "description": "A civic-tech platform reusing public data",
  "sector": "Civic tech",
  "stage": "pre-seed",
  "location": "Valencia, Spain",
  "budget": "EUR 150,000"
}
```

By default the CLI **auto-confirms** the human checkpoint so a headless run finishes:

```bash
python -m agent.cli run --profile profile.json
```

To exercise the real pause/resume flow, stop at the checkpoint:

```bash
python -m agent.cli run --profile profile.json --pause
```

The command prints the `run_id` and `status: waiting_for_human`. Resume it with:

```bash
python -m agent.cli resume <run_id>
```

`resume` without `--pause` auto-confirms any pending items. To record a realistic human
review instead, add decisions before resuming:

```python
from agent.pipeline import submit_human_decisions
from agent.state import HumanDecision, RunState

state = RunState.load("<run_id>")
decisions = [
    HumanDecision(
        checkpoint="checkpoint_1",
        item_id=state.items[0].id,
        action="edit",
        rationale="Founder corrected the eligibility reading.",
    )
]
state = submit_human_decisions(state, decisions)
print(state.status, state.output.get("markdown_path"))
```

Valid actions: `accept`, `edit`, `reject`, `add`, `confirm`
([`agent/state.py`](../../agent/state.py)).

Outputs are written to `data/runs/` by default (ignored by git) as `<run_id>.json` and
`<run_id>.md`. Set `FUNDING_FINDER_RUNS_DIR` to override the directory.

## 6. Verify the installation

```bash
python scripts/smoke_test.py     # end-to-end pause/resume, hermetic mock mode
python -m pytest -q              # unit and integration tests
```

Expected results at the time of writing:

- `scripts/smoke_test.py` ends with `Walking skeleton OK.`
- `pytest` reports `84 passed`.

The smoke test forces `RAG_AGENT_ENABLED=0` and writes to a temporary directory, so it
does not touch the real index or `data/runs/`.

## 7. Import-time behaviour in `agent/llm.py` (fixed 2026-12-12)

Earlier versions of this file executed code at module top level:

- If `OPENROUTER_API_KEY` was missing, the module called `sys.exit(...)`.
- A stray block at the end of the file performed a chat completion and printed the
  answer **when the module was imported**.

Both were removed on 2026-12-12. Importing `agent.llm` now only defines functions; a
missing key surfaces as `LLMNotConfiguredError` when a call is attempted, and the
deterministic fallback handles it. Earlier behaviour had these consequences:

1. Any path that imported extraction or matching — including a mock-mode pipeline run —
   needed a valid key.
2. The first import could make one **untracked** chat request, in addition to the calls
   counted in `RunState.usage`.

Historical note: [`docs/documentation/ARCHITECTURE.md` §9](ARCHITECTURE.md#9-known-implementation-risks-verified)
records the issue for traceability. Measurements below were taken after the fix, so
`RunState.usage` covers every chat request.

## 8. Optional: build and query the RAG index

```bash
# Quick validation: first 200 rows into a fresh collection
python -m src.rag.cli ingest --limit 200

# Full corpus build (documented as roughly 21k opportunities; chunk counts vary by build)
python -m src.rag.cli ingest --rebuild

python -m src.rag.cli search "ayudas para IA en Valencia" -k 5
python -m src.rag.cli ask "¿Hay subvenciones para una startup de IA?"
python -m src.rag.cli stats
python -m src.rag.cli doctor
```

To let the agent use the real index:

```bash
RAG_AGENT_ENABLED=1 python -m agent.cli run --profile profile.json --pause
```

On PowerShell:

```powershell
$env:RAG_AGENT_ENABLED = "1"
python -m agent.cli run --profile profile.json --pause
```

Index files live under `data/rag_index/` and caches under `data/rag_cache/` and
`data/cache/rag/`; all are ignored by git. See [`docs/rag.md`](../rag.md) for architecture,
freshness checks, cost control and troubleshooting.

## 9. The Gradio Space (`app.py`) is not a local entry point

`app.py` is the Hugging Face Space deployment file. Running it from this repository
alone does not work because:

- it imports `common.py`, which is not present here;
- it requires `HF_TOKEN`, `OPENROUTER_API_KEY` and `INDEX_REPO`;
- it downloads the index from a Hugging Face repository;
- it depends on `gradio` and the ZeroGPU `spaces` runtime.

For local testing, use the CLI and the smoke test. For judge-facing testing, document the
deployed Space URL in the submission and keep its files synchronized with the Space
repository.

## 10. Troubleshooting

| Symptom | Likely cause | Action |
|---|---|---|
| `LLMNotConfiguredError` | No `RAG_LLM_MODEL`, or no key in `.env` | Set `RAG_LLM_MODEL` and `OPENROUTER_API_KEY`, or rely on the deterministic fallback. |
| `run` ends as `waiting_for_human` | `--pause` was used and no decisions exist | Run `python -m agent.cli resume <run_id>` or add decisions. |
| `data_mode: mock` unexpectedly | `RAG_AGENT_ENABLED` is not `1`, or retrieval failed | Set `RAG_AGENT_ENABLED=1`; check `rag_status` / `rag_error`. |
| `index_status: stale` | Index older than `RAG_INDEX_MAX_AGE_DAYS` (default 30) | Re-run `python -m src.rag.cli ingest --rebuild`. |
| Rate-limit errors from a free model | Shared free-tier quota | The code retries, then falls back to deterministic output or the extractive answer. |
| `ModuleNotFoundError: gradio` | Trying to run `app.py` locally | Use the CLI; `app.py` belongs to the Space. |

## 11. Secrets and data hygiene

- `.env`, `data/`, `out.csv`, `data/funding.duckdb` and RAG indexes are ignored by git.
- Do not commit generated run reports containing a founder profile.
- Before submission, run a secret scan over the repository and the demo video.
- The public dataset and source APIs are documented in
  [`docs/rag.md`](../rag.md) and the root README; check each source’s terms before reuse.
