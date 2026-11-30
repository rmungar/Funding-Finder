# RAG layer

Retrieval-Augmented Generation over the funding corpus published in
[`Funding-finder/Funding_Finder_Dataset`](https://huggingface.co/datasets/Funding-finder/Funding_Finder_Dataset).

The implementation follows `Tutorial RAG.ipynb`:

| Notebook step | Here |
|---|---|
| `Qwen/Qwen3-Embedding-0.6B` with `encode_query` / `encode_document` | `src/rag/embeddings.py` (same model, L2-normalized vectors) |
| `HybridChunker` with `max_tokens=256` + `contextualize` | `src/rag/chunking.py` (record-aware, header in every chunk) |
| Chroma persistent collection with `hnsw.space=cosine` | `src/rag/store.py` |
| Vector search + BM25 + merge | `src/rag/retriever.py` (RRF by default) |
| Spanish grounded prompt with citations | `src/rag/prompts.py`, `src/rag/generator.py` |
| OpenAI-compatible client | LiteLLM (`RAG_LLM_MODEL`), plus an extractive fallback |
| Structured eligibility extraction | `agent/extraction.py` (LLM JSON or deterministic fallback) |
| Profile matching with evidence | `agent/matching.py` (`met` / `unclear` / `not_met`) |

Two deliberate production changes:

1. **Hybrid fusion uses Reciprocal Rank Fusion.** The notebook concatenated the
   vector and BM25 lists. That is available with `RAG_USE_RRF=false`, but RRF
   is the default because it does not let one retriever dominate.
2. **The index carries opportunity metadata** (title, organisation, URL,
   deadline, amount, sectors, beneficiaries, source) so every answer can cite
   the official call. Chroma metadata cannot hold `None`, so empty values are
   dropped and lists are joined with ` | `.

## Corpus and chunking

The dataset is the parquet export of `marts.dim_opportunity` (28 columns, one
row per opportunity from BDNS, EU Funding & Tenders and French aids).

* Text that is embedded: `title`, `organization`, `summary`, `description`,
  `raw_json.bases_reguladoras`, `raw_json.aid_conditions`,
  `raw_json.aid_benef`, `raw_json.aid_operations_el` and the application
  period. Repeated fields are de-duplicated.
* Metadata: identifiers, source, URL, dates, amount, currency, sectors,
  beneficiaries, documents, geography, language, `is_active` and `indexed_at`.
* A record that fits in 256 tokens becomes **one chunk**. Longer records are
  split section by section with 32-token overlap, and every window keeps the
  header (`Convocatoria`, `Organismo`, `Plazo`, `Importe`, …) so it is
  self-contained.
* `is_active` is computed at ingest time with the same rule as the dbt staging
  models: `is_stale`, `is_open=false`, a closed status or an expired deadline
  mark the call inactive. The retriever also drops calls whose deadline passed
  after indexing.

## Install

```powershell
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

The embedding model needs ~1.2 GB on the first run and is cached by Hugging
Face. `torch` installs the CPU build from PyPI; `RAG_EMBEDDING_DEVICE=auto`
(the default) uses a CUDA build when one is installed (see *Performance*).

### Performance

`Qwen3-Embedding-0.6B` costs roughly **6–7 s per 256-token chunk on CPU**
(measured on a Ryzen 7 5700G with the PyPI CPU wheel). The full parquet is
21,375 rows and the structure-aware chunker produces **42,852 chunks** with the
Qwen tokenizer (the regex dry-run underestimates the long EU/FR records), i.e.
roughly **three days on CPU**. With the CUDA build the same ingest took
**1,367 s (~23 min)** on an RTX 3060 (batch 32, ~0.03 s per chunk including
chunking and Chroma writes).

For the full index install a CUDA build of PyTorch (an RTX 3060 is enough).
Pick the wheel that matches your Python and driver from
<https://pytorch.org/get-started/locally/>; for Python 3.14 and CUDA 13.0:

```powershell
python -m pip install --index-url https://download.pytorch.org/whl/cu130 --no-deps torch==2.14.1+cu130
python -c "import torch; print(torch.cuda.is_available())"
```

`RAG_EMBEDDING_DEVICE=auto` (the default) then picks the GPU automatically;
set it to `cuda` or `cpu` to force one. On a modern GPU the same model encodes
the full corpus in minutes instead of days.

## Build the index

```powershell
# quick validation: first 200 rows, fresh collection
python -m src.rag.cli ingest --limit 200 --rebuild

# inspect the chunks without loading the model
python -m src.rag.cli ingest --limit 5 --dry-run

# full corpus (~21k opportunities)
python -m src.rag.cli ingest --rebuild

# index health (chunks, model, age, staleness, warnings)
python -m src.rag.cli stats
python -m src.rag.cli stats --json

# full doctor: manifest, dimension, freshness, LLM config and a test search
python -m src.rag.cli doctor
python -m src.rag.cli doctor --no-probe   # skip the test search
```

The index lives in `data/rag_index/` (`RAG_INDEX_DIR`), which is ignored by
git together with the rest of `data/`. A `manifest.json` records the model,
dimension, chunk parameters, row count and timestamp of the last run.

### Index freshness

`stats()` and `doctor` compare `manifest.created_at` with
`RAG_INDEX_MAX_AGE_DAYS` (default **30**). When the index is older, the
manifest is missing or malformed, the store cannot be read, the recorded model
differs from the configured one or `manifest.total_chunks` disagrees with the
store, they emit a warning instead of failing silently:

* `python -m src.rag.cli stats` prints `Stale: yes` and the warning list;
* `doctor` marks the `freshness` check as `FAIL` and exits with code 1;
* the agent stores `state.index_status = "stale"` and puts the warnings in the
  exported report under **Data quality**.

Rebuild after the weekly ingestion with `python -m src.rag.cli ingest --rebuild`.

## Query

```powershell
python -m src.rag.cli search "ayudas para IA en Valencia" -k 5
python -m src.rag.cli search "digitalización" --source bdns --sector tecnología
python -m src.rag.cli search "ayudas" --all          # include closed calls

python -m src.rag.cli ask "¿Qué subvenciones encajan con una startup de IA?"
python -m src.rag.cli ask "¿Cuál es el plazo?" --json
```

`ask` returns a grounded answer plus one citation per opportunity. With
`RAG_LLM_MODEL` empty (the default) it returns a deterministic extractive
answer, so the whole pipeline can be tested without API keys.

## Configure the LLM

Any LiteLLM model works:

```dotenv
RAG_LLM_MODEL=openai/gpt-4o-mini
# or a free/local OpenAI-compatible server:
RAG_LLM_MODEL=openai/my-local-model
RAG_LLM_API_BASE=http://127.0.0.1:1234/v1
RAG_LLM_API_KEY=not-needed
```

The system prompt (Spanish) forbids inventing deadlines or amounts, requires a
citation per claim and never says that a startup meets the requirements.

The same model is reused by the agent's structured steps:

* **extraction** asks for JSON with criteria, documents, deadline and amount,
  validates it with Pydantic and makes **one** repair request if the JSON is
  invalid;
* **matching** asks for one verdict per criterion, validates the JSON and then
  downgrades any unsupported `met` to `unclear`.

If the model is empty, unreachable or keeps returning invalid JSON, both steps
fall back to conservative deterministic rules. A failed extraction never stops
the pipeline.

## How requirements are extracted and matched

Extraction works per opportunity, never per isolated chunk: the retrieved
chunks of the same call are joined first, so a requirement split across two
chunks is still complete. With a model configured, it returns JSON with the
criteria (`text`, `category`, `required`, `evidence`, `source_url`), required
documents, deadline, amount and notes; the answer is validated with Pydantic
and one repair request is made if it is not valid JSON.

Without a model, the deterministic extractor keeps sentences that contain
eligibility cues such as *requisito*, *condición*, *debe*, *podrá*,
*beneficiario*, *elegible*, *solicitante* or *excluido*. It ignores metadata
headers (`Convocatoria:`, `Importe:`, …), extracts required documents
(*memoria*, *estatutos*, *certificado*, …), deadlines (ISO dates,
`DD/MM/YYYY` and Spanish month names) and money amounts. Every criterion keeps
the original sentence as evidence and the official URL.

Matching compares each criterion with the profile fields `description`,
`sector`, `stage`, `location` and `budget`, using simple categories:

* **location** — the profile location against a geographic requirement;
* **stage** — the profile stage against the stage named in the call;
* **financial** — the profile budget against a stated limit;
* **sector** — the profile activity against the sectors or activities in the
  criterion;
* **other** — no reliable rule, so the verdict stays `unclear`.

The rules are intentionally strict. `met` requires both explicit evidence in
the call and support in the profile; `not_met` requires an explicit
contradiction, such as a France-only call and a Valencia profile; anything
missing, ambiguous or unsupported is `unclear`. If a model suggests `met`
without evidence, the pipeline downgrades it to `unclear`. These verdicts are a
reading aid, not an eligibility decision.

The run records four status fields, exported in the report's **Data quality**
block:

| Field | Values | Meaning |
|---|---|---|
| `rag_status` | `ok`, `error`, `disabled` | retrieval result |
| `extraction_status` | `ok`, `fallback`, `error`, `disabled` | structured extraction result |
| `matching_status` | `ok`, `error`, `disabled` | profile matching result |
| `index_status` | `ok`, `stale`, `error`, `unknown` | index health at retrieval time |

## Configuration

All settings are read at call time from the environment (`src/rag/config.py`),
so the CLI and the agent see the same values. `.env.example` documents every
variable; the most important groups are the corpus and index
(`RAG_DATASET_ID`, `RAG_INDEX_DIR`, `RAG_INDEX_MAX_AGE_DAYS`), embeddings and
chunking (`RAG_EMBEDDING_MODEL`, `RAG_MAX_TOKENS`, `RAG_CHUNK_OVERLAP`),
retrieval (`RAG_TOP_K`, `RAG_CANDIDATE_K`, `RAG_USE_RRF`, `RAG_RRF_K`),
generation and LLM (`RAG_LLM_MODEL`, `RAG_LLM_API_BASE`, `RAG_LLM_API_KEY`) and
agent integration (`RAG_AGENT_ENABLED`, `RAG_AGENT_RESULT_LIMIT`).

## Known limitations

The dataset contains the text of each call, not a structured eligibility table,
so extraction depends on how clearly the call states its requirements. The
deterministic extractor is conservative and may return zero criteria for a
short or badly formatted record; matching is limited to the profile fields
above and cannot judge documents, legal form or project quality. The LLM path
is covered by mocked tests, not by a live provider in CI. Always confirm the
deadline, amount and requirements in the official call before applying.

## Agent pipeline

Set `RAG_AGENT_ENABLED=1` and the pipeline starts with a `retrieve` step:

```
retrieve -> extract -> matching -> checkpoint_1 -> draft -> export
```

* `retrieve` turns the best hits into the existing `Opportunity` model
  (`agent/rag_bridge.py`), groups chunks per opportunity, extracts structured
  requirements and stores a grounded answer in `state.rag_answer`.
* If retrieval fails, the run logs the reason in `state.rag_error` and falls
  back to the synthetic walking-skeleton data. With `--strict-rag` it stops
  with `status="error"` instead, so a broken index never looks like a demo.
* An empty or unreadable index sets `rag_status="error"` and the reason in
  `rag_error`; `stats()`/`doctor` explain how to rebuild it.
* `matching` compares each extracted criterion with the founder profile:
  `met` only with explicit evidence and profile support, `not_met` only on an
  explicit contradiction (for example a France-only call with a Valencia
  profile), and `unclear` everywhere else. Every verdict keeps its evidence
  and source URL.
* The exported Markdown report gets a "Respuesta RAG" section, a "Real data"
  notice and a **Data quality** block with RAG, extraction, matching and index
  status plus any freshness warning.

The extraction and matching steps are deliberately conservative. A call whose
text has no eligibility clause produces zero criteria; the matcher never
invents a verdict, and a `met` without evidence is downgraded to `unclear`.

## Headless CLI

```powershell
python -m agent.cli run --profile profile.json          # auto-confirms checkpoint 1
python -m agent.cli run --profile profile.json --pause  # stop for review
python -m agent.cli run --profile profile.json --strict-rag
python -m agent.cli resume <run_id>
python -m agent.cli doctor
```

The CLI prints the run id, data mode, RAG/extraction/matching/index status,
opportunity count, criterion counts, LLM usage and the Markdown report path.
Profiles are read from a JSON file (or stdin).

## Verify end to end

```powershell
python scripts/rag_smoke_test.py                 # 25 rows in a temp index
python scripts/rag_smoke_test.py --limit 100
python scripts/rag_smoke_test.py --unit-only     # no model, no network

python scripts/rag_eval.py --unit-only           # fixtures, no model, no LLM
python scripts/rag_eval.py                       # also checks the real index

python -m pytest -q                              # unit + integration tests
```

`scripts/rag_eval.py` is the reproducible evaluation harness. `--unit-only`
runs lexical retrieval fixtures, deterministic extraction (deadline, amount,
documents, evidence), mocked LLM extraction with the repair retry, deterministic
matching (`met` / `unclear` / `not_met`), the "unsupported met is downgraded"
guard, and the extractive answer with citations and abstention. It never
imports sentence-transformers, Chroma or a provider.

Full mode adds exact-title recall and semantic MRR against the built index plus
a grounded-answer check; thresholds are configurable:

```powershell
python scripts/rag_eval.py --min-recall 0.8 --min-mrr 0.5 -k 5
```

Any failed check exits non-zero, so the GitHub workflow
(`.github/workflows/rag.yml`) can run the model-free smoke test, the evaluation
and `pytest` on every push.

The smoke script checks chunking, freshness rules, metadata filters, hybrid
search, the extractive answer with citations and the agent bridge.

Once the full index is built, run the quality suite against it:

```powershell
python scripts/rag_quality_test.py
python scripts/rag_quality_test.py -k 10 --index-dir data/rag_index
```

It checks index health (manifest vs store, sources, metadata), embedding
sanity, retrieval quality (semantic queries, exact-title recall over sampled
records, determinism, RRF fusion, expired deadlines), every supported filter
form (`source`, `$and`, `$or`, `contains`, `active_only`) plus the clear error
for unsupported string `$lt`, grounded answers, BM25 and the notebook fusion
mode, chunk invariants over 30 real records, the agent pipeline in RAG mode,
the mock fallback for an empty index and the CLI contract. Use `--min-chunks 0`
for a small test index and `--skip-cli` to save the extra model loads.

## Tests without the model

`python scripts/rag_smoke_test.py --unit-only` exercises the model-free parts
(normalization, chunking with a regex tokenizer, `is_active`, `where` matching).
It is the fastest way to check a change before spending CPU on embeddings.

`pytest -q` covers extraction (deterministic and mocked LLM, valid JSON,
invalid JSON, repair retry, fallback), matching (all three verdicts, missing
profile data, unsupported `met` downgrade), the pipeline in RAG mode (statuses,
report quality block, empty index, `strict_rag`, stale index) and the
`RagService` contract (`stats`, staleness, `doctor`, `search`, `ask`) with a
fake store and retriever. None of these tests need a model, network or API key.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `The index is empty` | Run `python -m src.rag.cli ingest`. |
| `sentence-transformers is not installed` | `pip install -r requirements.txt`. |
| Very slow ingest | Use `--limit` for development, or `RAG_EMBEDDING_DEVICE=cuda`. |
| `Chroma query failed` | Delete `data/rag_index/` and run `ingest --rebuild`. |
| `Expected operand value to be an int or a float` | Chroma only compares numbers; deadlines are ISO strings. Use `active_only` / `--all` instead of a `$lt` date filter. |
| Answers without an LLM | Expected: set `RAG_LLM_MODEL` for generative answers. |
