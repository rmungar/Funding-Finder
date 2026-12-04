# Gradio UI and Hugging Face Space

The web interface is the human checkpoint made visible. It wraps the same
pipeline the CLI uses — it does not reimplement it — so the CLI, the tests and
the Space always behave the same way.

```
profile form ──► pipeline.run() ──► checkpoint_1 ──► pipeline.run() ──► report
   app.py         agent/pipeline.py   editable table     submit_human_decisions
                                        │
                                        └─ agent/ui_helpers.py validates every
                                           row before the state is touched
```

## Quick start

```bash
pip install -r requirements.txt
cp .env.example .env          # optional; the UI sets RAG_AGENT_ENABLED=1
python app.py                 # http://127.0.0.1:7860
```

With no index on disk the app offers two honest paths:

- keep *Permitir datos sintéticos* unchecked → the run stops with an error and
  tells you how to build or download the index (no invented opportunities);
- check it → the full flow runs on the three synthetic opportunities, clearly
  labelled as demo data in the checkpoint and in the report.

## What each view does

| View | Purpose |
|---|---|
| Profile | Free-text description, sector, stage, location, budget. Validated before any retrieval: the description drives the query and the location filters territorial calls. |
| Checkpoint | Read-only evidence view (quote + official link per criterion) plus an editable table. **`ID` and `Convocatoria y criterio` are context and are ignored if edited** — the original text and its citation are the proof. |
| Report | Shortlist with the reviewer's decisions inside, data-quality strip, and both downloads (Markdown + run JSON). |
| Error | Shows the failed step and the saved partial state; *Reintentar* resumes from that step instead of starting over. |

### Audit trail

`agent/ui_helpers.py` is the only place that reads the table. It:

1. parses every row into a `CheckpointResult` **without mutating the state**;
2. rejects unknown verdicts, duplicate rows and any change without a rationale;
3. only then applies the changes and calls `submit_human_decisions`, which
   records one `HumanDecision` per edit plus one `confirm` per included item.

The walking skeleton used to mutate first and validate later; that silently lost
edits from the audit trail. The tests in `tests/test_ui_helpers.py` pin the
correct order (a failed parse leaves the state byte-identical).

### One embedding model per process

`src/rag/service.py` exposes `get_service()`, a process-wide cache. The
pipeline uses it, so the SentenceTransformer and the BM25 corpus load once, not
on every click. `RAG_SERVICE_CACHE=0` disables it (tests, or after a re-ingest).

Extraction and matching results are cached on disk under `data/cache/rag/`
(ignored by git), so a repeated run over the same corpus makes no extraction or
matching requests. Query embeddings stay in memory, and the whole shortlist is
matched in one request (`RAG_AGENT_BATCH_MATCHING=1`). Complete answers are not
cached by default (`RAG_ANSWER_CACHE_ENABLED=0`); enable that only for repeated
FAQ-style demos. The report shows local cache hits next to the model calls.

## The index at runtime

`src/rag/index_loader.py` runs before the first search and on page load:

- if `data/rag_index` holds a Chroma database → use it (`present`);
- else if `RAG_INDEX_REPO` is set and `RAG_INDEX_ALLOW_DOWNLOAD=1` → download
  it with `snapshot_download` (`downloaded`);
- else → `missing`, and the UI explains what to do.

The download is idempotent and lives on the container disk. On a free Space a
cold start pays it again; a persistent volume is not required for the demo.

The RAG layer also infers exact filters (country, source, status, type, sector,
beneficiary, location, amount and deadline) from the profile. They need the
metadata v2 layout written by the current ingest: an older index keeps working
in semantic mode, but the sidebar warns that those filters are disabled until
`python -m src.rag.cli ingest --rebuild` updates `manifest.json`. The agent
bridge relaxes only the inferred filters (never the active/legacy guard) when a
strict search returns nothing, so a profile still produces a shortlist.

### Publishing the index (one time)

```bash
python -m src.rag.cli ingest --rebuild      # needs the corpus
python scripts/publish_index.py --repo Funding-finder/Funding_Finder_Index
```

Before a keyless Space deploy, build it with the local backend
(`RAG_EMBEDDING_BACKEND=local`, ~43k chunks on a GPU) so the Space does not need
an OpenRouter key or burn the 50 requests/day quota.

`--dry-run` prints the files, size and manifest without uploading. The upload
is incremental, so re-publishing after a re-ingest only pushes changed files.
The dataset must be public for the judges to test it without a token; a private
dataset only works for the Space if `HF_TOKEN` is stored as a secret.

Before deploying, check the published dataset anonymously:

- the repository id matches `RAG_INDEX_REPO`;
- `manifest.json` says `metadata_version: 2` (otherwise exact filters are off);
- `embedding_model` is `Qwen/Qwen3-Embedding-0.6B` for the keyless `local`
  backend;
- an unauthenticated download of `manifest.json` returns 200, not 401.

## Deploying the Space

`scripts/deploy_space.py` builds a minimal upload folder (`app.py`, `agent/`,
`src/`, `requirements.txt`) with a Space-specific `README.md` containing the
YAML front matter, and pushes it with `huggingface_hub`. Nothing under `data/`,
`tests/`, `docs/` or the notebooks is uploaded, and your GitHub README is left
untouched.

```bash
# preview
python scripts/deploy_space.py --repo <user>/Funding-Finder --dry-run

# deploy (needs a write token)
$env:HF_TOKEN="hf_..."            # PowerShell
python scripts/deploy_space.py --repo <user>/Funding-Finder
```

Then, in the Space settings → *Variables*:

| Variable | Value | Why |
|---|---|---|
| `RAG_INDEX_REPO` | `Funding-finder/Funding_Finder_Index` | Where the prebuilt index lives. |
| `RAG_AGENT_ENABLED` | `1` | `app.py` also sets it; keep it explicit. |
| `RAG_EMBEDDING_BACKEND` | `local` | **Must match how the index was built.** Local Qwen needs no key. |
| `RAG_LLM_MODEL` | *(empty)* | Deterministic answers, no API key, no quota to exhaust. |
| `RAG_INDEX_ALLOW_DOWNLOAD` | `1` | Allow the first-use download. |

### Which embedder built the index?

An index is only searchable with the same embedding model that built it. The
repository now supports two backends:

| `RAG_EMBEDDING_BACKEND` | Model | Cost | Needs a key |
|---|---|---|---|
| `local` | `Qwen/Qwen3-Embedding-0.6B` (1024 dims) | CPU/GPU, ~1.2 GB download | No |
| `openrouter` | `nvidia/nemotron-3.5-embed-1b:free` (2048 dims) | Free tier, 50 req/day shared with chat | Yes |

`app.py` defaults to `local` **before** reading the config, so the Space works
without keys with a Qwen-built index. `manifest.json` records the model; the
sidebar shows a warning when it does not match the active backend. If the index
was built with OpenRouter embeddings, set `RAG_EMBEDDING_BACKEND=openrouter`
and `OPENROUTER_API_KEY` as a Space secret, or rebuild with
`RAG_EMBEDDING_BACKEND=local`.

`HF_TOKEN` is only needed as a **secret** when the index dataset is private.

The Space pins `sdk_version: 5.50.0` and `python_version: "3.12"`.
`requirements.txt` installs the same stack as local development, including
`torch` and `sentence-transformers`; the first build takes several minutes.

## What the UI deliberately does not do

- No eligibility decision, no application forms, no submission.
- No user accounts, no database: each browser session is a `gr.State` holding
  one `RunState`, and the run JSON is written to `FUNDING_FINDER_RUNS_DIR`.
- No paid model, no payment method. Setting `RAG_LLM_MODEL` is optional; the
  deterministic fallback is the default and is what the judges will see.
- No resident index in git: `data/` stays ignored.

## Tests

```bash
pytest -q                          # 75 tests, no model and no network
python scripts/rag_eval.py --unit-only
python scripts/rag_smoke_test.py --unit-only
```

`tests/test_ui_helpers.py` covers profile validation, table round-trips, the
rationale requirement, duplicate/unknown rows, inclusion changes, the apply
order and the Markdown rendering. Gradio itself is not imported, so CI stays
model-free and fast.
