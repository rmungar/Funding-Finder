# Setup and Local Usage — Funding Finder

> **Verified on 2026-12-13.** These instructions were checked against the repository at
> that date: `python scripts/smoke_test.py` passes, `python -m pytest -q` reports
> `85 passed`, and the CLI pause/resume flow completes in mock mode.
>
> The technical docs are in English. The Spanish documentation tracker is
> [`docs/documentation/README.md`](README.md). The documentation index is
> [`../../README.md`](../../README.md).

## 1. Prerequisites

- **Python 3.11 or newer.** CI runs Python 3.12; local checks were run on Python 3.14.
- **Git.**
- A free **OpenRouter** API key (or another OpenAI-compatible endpoint) for the model
  steps. Without a key the run still completes on the deterministic fallback.

No GPU is required for the default remote-embedding setup. A local embedding backend is
optional but downloads the open-weight `Qwen/Qwen3-Embedding-0.6B` model.

## 2. Clone the repository and run setup

```powershell
# Windows PowerShell
git clone https://github.com/rmungar/Funding-Finder.git
cd Funding-Finder
python scripts/setup.py
```

```bash
# macOS / Linux
git clone https://github.com/rmungar/Funding-Finder.git
cd Funding-Finder
python3 scripts/setup.py
```

The script creates `.venv`, installs `requirements.txt`, and copies
`.env.example` to `.env` only if `.env` does not already exist. It never replaces
an existing virtual environment or credentials file.

## 3. Configure the API key

Edit `.env` in the repository root and add your OpenRouter key. `.env` is listed
in `.gitignore`; never commit it or paste its contents into docs, issues or screenshots.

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

The full dependency set includes ingestion (`dlt`, `dbt-duckdb`), RAG
(`chromadb`, `sentence-transformers`, `torch`) and tests, so installation can
take a while.

Useful switches:

| Variable | Default | Effect |
|---|---|---|
| `RAG_AGENT_ENABLED` | `0` | `1` makes the agent retrieve real opportunities instead of mock data. |
| `RAG_EMBEDDING_BACKEND` | `openrouter` | `local` uses `Qwen/Qwen3-Embedding-0.6B` on your machine. |
| `RAG_LLM_MODEL` | empty | Empty disables chat models and uses deterministic extraction/matching. |
| `RAG_LLM_MAX_TOKENS` | `700` | Raise to ~`3000` for the free models: with 700 they return empty completions. The measured run used 3000. |
| `RAG_AGENT_RESULT_LIMIT` | `10` | Number of retrieved opportunities fed to the agent. |

Every `RAG_*` variable, its default and the ingestion settings are listed in
[Configuration in `docs/rag.md`](../rag.md#configuration).

> **Do not** put real keys in `README.md`, `docs/`, shell history, or screenshots. The
> root README uses a placeholder such as `sk-or-v1-...`; that is not a secret.

Activate the virtual environment before running commands:

```powershell
# Windows PowerShell
.\.venv\Scripts\Activate.ps1
```

```bash
# macOS / Linux
source .venv/bin/activate
```

## 4. Run the Gradio app

```bash
python app.py
```

Open the local URL printed by Gradio. The first run downloads the published
search index. Remote embeddings and chat use the OpenRouter key from `.env`;
the free models have daily request limits.

## 5. Run the headless pipeline (recommended first check)

Create a profile JSON file. `description` drives the semantic search;
`sector`, `location`, `beneficiary`, `type`, `stage` and `budget` are optional and are
read by the retrieval and matching rules (extra fields are accepted).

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
- `pytest` reports `85 passed`.

The smoke test forces `RAG_AGENT_ENABLED=0` and writes to a temporary directory, so it
does not touch the real index or `data/runs/`.

## 7. Optional: build and query the RAG index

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

## 8. Troubleshooting

| Symptom | Likely cause | Action |
|---|---|---|
| `LLMNotConfiguredError` | No `RAG_LLM_MODEL`, or no key in `.env` | Set `RAG_LLM_MODEL` and `OPENROUTER_API_KEY`, or rely on the deterministic fallback. |
| `run` ends as `waiting_for_human` | `--pause` was used and no decisions exist | Run `python -m agent.cli resume <run_id>` or add decisions. |
| `data_mode: mock` unexpectedly | `RAG_AGENT_ENABLED` is not `1`, or retrieval failed | Set `RAG_AGENT_ENABLED=1`; check `rag_status` / `rag_error`. |
| `index_status: stale` | Index older than `RAG_INDEX_MAX_AGE_DAYS` (default 30) | Re-run `python -m src.rag.cli ingest --rebuild`. |
| Rate-limit errors from a free model | Shared free-tier quota | The code retries, then falls back to deterministic output or the extractive answer. |
| `ModuleNotFoundError: gradio` | Running `app.py` without the UI dependencies | `python -m pip install -r requirements.txt` (or `pip install gradio` for the Space UI alone). |
| `NameError: name 'spaces' is not defined` in the Space logs | The Space still runs the old ZeroGPU `app.py` while `spaces` is no longer installed | Redeploy with `app.py`, `agent/`, `src/rag/`, `ui/` and `requirements-space.txt` as `requirements.txt`. |
| `Index not found` / `RAG error` in the Space | `OPENROUTER_API_KEY` missing, or the 644 MB index download failed | Check the secret and the Space logs; `strict_rag=True` shows the error instead of mock data. |

## 9. Secrets and data hygiene

- `.env`, `data/`, `out.csv`, `data/funding.duckdb` and RAG indexes are ignored by git.
- Do not commit generated run reports containing a founder profile.
- Before submission, run a secret scan over the repository and the demo video.
- The public dataset and source APIs are documented in
  [`docs/rag.md`](../rag.md) and the root README; check each source’s terms before reuse.
