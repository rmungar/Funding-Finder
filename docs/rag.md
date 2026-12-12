# RAG layer

Retrieval-Augmented Generation over the funding corpus published in
[`Funding-finder/Funding_Finder_Dataset`](https://huggingface.co/datasets/Funding-finder/Funding_Finder_Dataset).

The implementation follows the approach prototyped in the team's original RAG
tutorial notebook (not shipped in this repository):

> Spanish companion: [`rag-funcionamiento-local-vs-remoto.md`](rag-funcionamiento-local-vs-remoto.md).
> That file is a derived summary; this document is canonical.

| Notebook step | Here |
|---|---|
| `Qwen/Qwen3-Embedding-0.6B` with `encode_query` / `encode_document` | `src/rag/embeddings.py`: free OpenRouter embeddings by default, the same Qwen model locally |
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
   dropped and lists are joined with ` | `. The schema also stores exact
   filter keys: normalized scalars (`opportunity_type_norm`,
   `organization_norm`), numbered list slots (`sector_1..N`,
   `beneficiary_1..N`, `geography_1..N`, `location_1..N`), numeric ranges
   (`amount_value`, `deadline_ordinal`, `opens_ordinal`,
   `published_ordinal`) and derived city/region tags. See
   *Exact metadata filters* below.

## Corpus and chunking

The dataset is the parquet export of `marts.dim_opportunity` (28 columns, one
row per opportunity from BDNS, EU Funding & Tenders and French aids).

* Text that is embedded: `title`, `organization`, `summary`, `description`,
  `raw_json.bases_reguladoras`, `raw_json.aid_conditions`,
  `raw_json.aid_benef`, `raw_json.aid_operations_el` and the application
  period. Repeated fields are de-duplicated.
* Metadata: identifiers, source, URL, dates, amount, currency, sectors,
  beneficiaries, documents, geography, language, `is_active` and `indexed_at`.
  `amount_text` becomes `amount_value` only when it is a plain number (French
  prose such as "80 % des dépenses" is never turned into an amount), and dates
  are stored as `date.toordinal()` integers so Chroma can compare them.
  City/region tags are extracted from the title, summary, description,
  organisation and geography with `src/rag/locations.py`, because BDNS stores
  `geography = ["España"]` for every call.
* A record that fits in 256 tokens becomes **one chunk**. Longer records are
  split section by section with 32-token overlap, and every window keeps the
  header (`Convocatoria`, `Organismo`, `Plazo`, `Importe`, …) so it is
  self-contained.
* With the remote backend the tokenizer is `RegexTokenizer` (words and
  punctuation), so a 256-token chunk is a little longer in text than a
  256-subword Qwen chunk — still far below the model's 32k context. Chunking
  never leaves the machine.
* `is_active` is computed at ingest time with the same rule as the dbt staging
  models: `is_stale`, `is_open=false`, a closed status or an expired deadline
  mark the call inactive. The retriever also drops calls whose deadline passed
  after indexing.

## Install

```powershell
python -m pip install -r requirements.txt
```

With the default `RAG_EMBEDDING_BACKEND=openrouter` no model is downloaded:
chunks are tokenized with `RegexTokenizer` and only the embeddings and the
answer cross the network. Set `OPENROUTER_API_KEY` in `.env` (a free account is
enough).

The `local` backend loads `Qwen/Qwen3-Embedding-0.6B` (~1.2 GB) the first time
and caches it in Hugging Face. `torch` installs the CPU build from PyPI;
`RAG_EMBEDDING_DEVICE=auto` (the default) uses a CUDA build when one is
installed (see *Performance*).

### Free remote embeddings (default)

`nvidia/nemotron-3.5-embed-1b:free` through OpenRouter: 2048 dimensions, 32k
tokens of context, no GPU. The full corpus (~31k chunks) is **31 requests** at
1024 chunks per request (16 at 2048), which fits the free tier in one day.

| Setting | Free tier |
|---|---|
| Requests/minute | 20 |
| Requests/day | 50 (shared with free chat models) |

Free-model requests are shared between embeddings and chat: **20/minute and
50/day** while the account has purchased less than $10 in credits, 1,000/day
after a one-time $10 top-up. One full ingest (~31 requests) leaves about 19
requests for that day, and each `ask` costs two (one query embedding, one
answer). Raise `RAG_EMBEDDING_BATCH_SIZE` to spend fewer requests, or switch to
the free local backend (`RAG_EMBEDDING_BACKEND=local`, the open-weight
`Qwen/Qwen3-Embedding-0.6B`) which uses no provider quota, followed by
`ingest --rebuild`. Paid models are out of scope for this submission.

`input_type=document` is sent for chunks and `input_type=query` for searches;
the Nemotron models apply different prefixes to each. Other providers ignore
the field. Switching the model always requires a rebuild: vectors are not
portable between models.

### Local embeddings

```dotenv
RAG_EMBEDDING_BACKEND=local
RAG_EMBEDDING_MODEL=Qwen/Qwen3-Embedding-0.6B
```

### Performance (local backend)

`Qwen3-Embedding-0.6B` costs roughly **6–7 s per 256-token chunk on CPU**
(measured on a Ryzen 7 5700G with the PyPI CPU wheel). The local build used
21,375 rows and the structure-aware chunker produced **42,852 chunks** with the
Qwen tokenizer (the regex dry-run underestimates the long EU/FR records), i.e.
roughly **three days on CPU**. With the CUDA build the same ingest took
**1,367 s (~23 min)** on an RTX 3060 (batch 32, ~0.03 s per chunk including
chunking and Chroma writes). These are the 2026-11-27 local figures; the
published index is counted separately in *Index snapshots*.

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
# quick validation: first 200 rows, fresh collection (2 remote requests)
python -m src.rag.cli ingest --limit 200 --rebuild

# inspect the chunks without calling the embedding API
python -m src.rag.cli ingest --limit 5 --dry-run

# full corpus (published index: ~22k opportunities, ~31.5k chunks)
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

### Index snapshots

The repository has built the index more than once. These figures are dated and
must not be mixed:

| Snapshot | Date | Opportunities | Chunks | Embedding backend |
|---|---|---:|---:|---|
| Local Qwen build (RTX 3060) | 2026-11-27 | 21,375 | 42,852 | `local` (`Qwen/Qwen3-Embedding-0.6B`) |
| Published index | 2026-12-11 | 22,048 | 31,561 | `openrouter` (`nvidia/nemotron-3.5-embed-1b:free`) |

The chunk count depends on the chunker and the tokenizer, which is why the two
builds differ. `python -m src.rag.cli stats` is the authority for the index on
your machine; the published counts come from the current dataset/index build.
The dropdown catalogue in
[`filtros-desplegables-oportunidades.md`](../filtros-desplegables-oportunidades.md)
is a dated snapshot of the published index.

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

## Exact metadata filters

Semantic search is good at meaning and bad at entities: "IA" can retrieve
"familia", and "Valencia" can retrieve unrelated neighbours. Before the vector
search, `src/rag/filters.py` turns the categorical parts of the question into
exact Chroma filters:

| What | Metadata | Example query |
|---|---|---|
| Country | `country` (`ES`, `FR`, `EU`) | "ayudas en Francia" |
| Source | `source` (`bdns`, `fr`, `eu`) | "convocatorias BDNS" |
| Status | `status` + `is_active` | "subvenciones abiertas" |
| Language | `language` | "en francés" |
| Type | `opportunity_type_norm` | "préstamos", "garantías" |
| Sector | `contains_any` over `sectors` | "IA", "digitalización" |
| Beneficiary | `contains_any` over `beneficiaries` | "pymes", "autónomos" |
| Location | `location_1..N` / `geography_1..N` | "en Valencia" |
| Amount | `amount_value` (`$gte`/`$lte`) | "entre 10.000 y 50.000 €" |
| Deadline | `deadline_ordinal` (`$gte`/`$lte`) | "antes de 2027-01-01" |

The same filter is applied to the vector search and the BM25 corpus, so a
keyword-only hit cannot leak from another source or region. Sector and
beneficiary synonyms use an exact, accent-folded phrase match over the
candidate pool (`contains_any`), not a loose substring.

Automatic extraction is on by default (`RAG_AUTO_FILTER=true`). It is strict:
if "Valencia" matches nothing, the search does **not** silently return Madrid.
`--relax-filters` (or `RAG_FILTER_FALLBACK=true`) retries with progressively
broader filters only when the strict plan is empty; the agent bridge enables it
so a profile always produces a shortlist, and `RagAnswer.filters.relaxed`
records what was dropped.

The filter flags are available on `search` and `ask`:

```powershell
python -m src.rag.cli search "digitalización" --country ES --status open
python -m src.rag.cli search "ayudas" --location Valencia --sector IA
python -m src.rag.cli search "financiación" --amount-min 10000 --amount-max 50000
python -m src.rag.cli search "ayudas" --deadline-after 2026-06-01 --language es
python -m src.rag.cli search "ayudas" --no-auto-filter   # pure semantic
python -m src.rag.cli search "ayudas en Valencia" --relax-filters
```

`--json` on `search` keeps returning the list of hits; add `--explain` to wrap
it as `{"filters": {...}, "hits": [...]}`. `ask` includes the applied plan
under `filters`.

> **Rebuild required.** The derived keys are written by the current ingestion
> pipeline (`METADATA_VERSION = 2`). An index built before this change has no
> `location_*`, `amount_value` or `deadline_ordinal` keys. `stats`/`doctor`
> report it as `legacy`, and the service disables automatic filters instead of
> returning zero rows. Run `python -m src.rag.cli ingest --rebuild` once to
> enable them.

## Configure the LLM

Any LiteLLM model works. The default free setup uses `OPENROUTER_API_KEY`
already in `.env`:

```dotenv
OPENROUTER_API_KEY=sk-or-v1-...
RAG_LLM_MODEL=openrouter/meta/muse-ember-1.1:free
RAG_LLM_FALLBACK_MODEL=openrouter/nvidia/nemotron-3.5-super-vl:free
RAG_LLM_MAX_TOKENS=3000
```

Keep the `openrouter/` prefix: LiteLLM routes by prefix, so a bare
`openai/<model>` would call OpenAI directly and fail without an OpenAI key.
`RAG_LLM_API_BASE` is not needed for OpenRouter. `RAG_LLM_API_KEY` still takes
precedence if both keys are set.

Free chat models share the 50 requests/day free quota and are sometimes
rate-limited upstream. A failed or empty answer falls back to the deterministic
extractive answer with a warning, so `ask` still returns something grounded.
If the router is rate-limited, pick another **free** model from the same
provider. Paid models are out of scope for this submission: the challenge
forbids paid models and paid plans at runtime, and the deterministic fallback
keeps the answer grounded when no free model is available.

Other providers and a local OpenAI-compatible server:

```dotenv
RAG_LLM_MODEL=groq/llama-3.3-70b-versatile
# or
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

## Cost control: caches, batch matching and per-stage models

Retrieval is already local: Chroma, BM25, RRF, exact filters and the report do
not call a provider. These changes reduce the **LLM bill** of the agent without
relaxing the safety rules. All caches are local files under
`data/cache/rag/` (ignored by git) and never send anything over the network.

### 1. Per-stage model selection

`RAG_LLM_MODEL` is still the shared default, but each step can now use a
different LiteLLM id:

```dotenv
RAG_LLM_MODEL=openrouter/meta/muse-ember-1.1:free
RAG_EXTRACTION_MODEL=openrouter/meta/muse-ember-1.1:free
RAG_MATCHING_MODEL=openrouter/meta/muse-ember-1.1:free
RAG_LLM_FALLBACK_MODEL=openrouter/nvidia/nemotron-3.5-super-vl:free
RAG_ANSWER_MODEL=            # empty: deterministic extractive answer
```

An unset variable inherits `RAG_LLM_MODEL`. An **explicit empty value** disables
the LLM only for that stage, so you can keep the model for extraction and use
deterministic matching, or the other way around.

### 2. Query embedding cache

`HybridRetriever` keeps the last `RAG_EMBEDDING_CACHE_SIZE` (default 32) query
embeddings in memory, keyed by the query and `RAG_QUERY_INSTRUCTION`. When a
strict filter plan returns nothing, the service retries with relaxed filters;
all attempts now reuse the same vector instead of calling `encode_query` again.
With remote embeddings this removes 1–2 requests per relaxed search. The cache
is per process and disappears when the process ends.

### 3. Extraction and matching cache

Every opportunity is cached by a content hash that includes:

* the opportunity metadata (id, title, organisation, documents, URL, dates);
* the retrieved chunk text and its stable metadata;
* the model id (or `deterministic`);
* a cache-schema version (`EXTRACTION_CACHE_VERSION` /
  `MATCHING_CACHE_VERSION`).

A repeated run against the same weekly corpus therefore makes **zero extraction
and matching requests**. The key changes automatically when the call text, the
profile, the model or the prompt version changes, so a weekly re-ingestion does
not reuse stale results. Failed LLM calls are deliberately **not cached**: the
next run retries the provider. Delete `data/cache/rag/` (or the directory in
`RAG_CONTENT_CACHE_DIR`) to start cold.

`agent.state.Usage` counts these local hits in `usage.cache_hits`, and the
headless CLI prints a `cache_hits` line.

### 4. One matching request per shortlist

With `RAG_AGENT_BATCH_MATCHING=1` (default) all opportunities go to the model in
**one** JSON request instead of one request per opportunity. Criterion ids are
prefixed as `<opportunity_id>::<criterion_id>` so the answer is mapped back
unambiguously. The batch is split every
`RAG_AGENT_MATCHING_BATCH_MAX_CRITERIA` criteria (default 80) to respect the
context window. Cache hits are resolved first, so only the uncached
opportunities are sent. If the batch fails, the matcher falls back to the
deterministic rules for that chunk and does not cache the failed result.

### 5. Optional answer cache

`RAG_ANSWER_CACHE_ENABLED=1` caches complete `ask` answers (answer, citations,
hits, filters and usage) for `RAG_ANSWER_CACHE_TTL_DAYS` days (default 7). The
key includes the normalized question, `k`, every filter argument, the embedding
and answer models, and a fingerprint of `manifest.json`, so rebuilding or
replacing the index invalidates it. A cache hit marks `usage.cache_hit=true` and
does not touch Chroma, BM25 or the provider. It is off by default because a
stale answer is more surprising than one extra request; enable it for demos or
FAQ-style usage (this repository's `.env` enables it; set it to `0` if you
prefer always-fresh answers).

### 6. Skip the extra RAG answer

The per-opportunity checklist already contains the extracted requirements,
deadlines, amounts and links. Setting `RAG_AGENT_GENERATE_ANSWER=0` skips the
extra "Respuesta RAG" section (one chat request and one query embedding per
run). The report simply omits that section; extraction, matching and the
checklist are unchanged.

### Request budget

Let `N = RAG_AGENT_RESULT_LIMIT` (default 10). "Cold" means no content cache;
"warm" means the extraction and matching entries already exist.

| Configuration | Chat requests (cold) | Chat requests (warm) | Query embeddings |
|---|---|---|---|
| Batch matching + answer (current) | `N + 2` = 12 (1–2 matching requests if the shortlist exceeds 80 criteria) | 1 | 1 per run |
| Same + `RAG_AGENT_GENERATE_ANSWER=0` | `N + 1` = 11 | **0** | 1 |
| Same + `RAG_AGENT_RESULT_LIMIT=5` | 7 | 1 | 1 |
| Batch off (old behaviour) | `2N + 1` = 21 | 1 | 1 |
| Repeated question with answer cache | 0 | **0** | 0 (on cache hit) |
| No LLM (`RAG_LLM_MODEL=`) | **0** | **0** | 1 (0 with local embeddings) |

The embedding column counts the query vector used for retrieval; the extraction
and matching steps never embed. With the local embedding backend (`RAG_EMBEDDING_BACKEND=local`) this column is always zero for OpenRouter.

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
so the CLI and the agent see the same values. Every variable has a default;
create `.env` to override. The most important groups are the corpus and index
(`RAG_DATASET_ID`, `RAG_INDEX_DIR`, `RAG_INDEX_MAX_AGE_DAYS`), embeddings and
chunking (`RAG_EMBEDDING_BACKEND`, `RAG_EMBEDDING_MODEL`,
`RAG_EMBEDDING_API_KEY`, `RAG_EMBEDDING_BATCH_SIZE`, `RAG_MAX_TOKENS`,
`RAG_CHUNK_OVERLAP`), retrieval (`RAG_TOP_K`, `RAG_CANDIDATE_K`, `RAG_USE_RRF`,
`RAG_RRF_K`), generation and LLM (`RAG_LLM_MODEL`, `RAG_EXTRACTION_MODEL`,
`RAG_MATCHING_MODEL`, `RAG_ANSWER_MODEL`, `RAG_LLM_API_BASE`,
`RAG_LLM_API_KEY` or `OPENROUTER_API_KEY`), agent integration
(`RAG_AGENT_ENABLED`, `RAG_AGENT_RESULT_LIMIT`,
`RAG_AGENT_GENERATE_ANSWER`, `RAG_AGENT_BATCH_MATCHING`,
`RAG_AGENT_MATCHING_BATCH_MAX_CRITERIA`) and local caching
(`RAG_CACHE_ENABLED`, `RAG_CONTENT_CACHE_DIR`, `RAG_EMBEDDING_CACHE_SIZE`,
`RAG_ANSWER_CACHE_ENABLED`, `RAG_ANSWER_CACHE_TTL_DAYS`).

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
  requirements and (unless `RAG_AGENT_GENERATE_ANSWER=0`) stores a grounded
  answer in `state.rag_answer`. Extraction uses `RAG_EXTRACTION_MODEL` and the
  content cache, so a repeated run is free.
* If retrieval fails, the run logs the reason in `state.rag_error` and falls
  back to the synthetic walking-skeleton data. With `--strict-rag` it stops
  with `status="error"` instead, so a broken index never looks like a demo.
* An empty or unreadable index sets `rag_status="error"` and the reason in
  `rag_error`; `stats()`/`doctor` explain how to rebuild it.
* `matching` compares each extracted criterion with the founder profile:
  `met` only with explicit evidence and profile support, `not_met` only on an
  explicit contradiction (for example a France-only call with a Valencia
  profile), and `unclear` everywhere else. Every verdict keeps its evidence
  and source URL. It uses `RAG_MATCHING_MODEL`, the content cache and, by
  default, one batched request for the whole shortlist.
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
fake store and retriever. `tests/test_rag_optimizations.py` adds the query
embedding cache, extraction/matching cache, one-request batch matching, answer
cache and per-stage model configuration. None of these tests need a model,
network or API key.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `The index is empty` | Run `python -m src.rag.cli ingest`. |
| `sentence-transformers is not installed` | Only needed for `RAG_EMBEDDING_BACKEND=local`; `pip install -r requirements.txt`. |
| Very slow ingest | Use `--limit` for development, or `RAG_EMBEDDING_DEVICE=cuda` with the local backend. |
| `No embedding API key` | Set `OPENROUTER_API_KEY` in `.env`, or use `RAG_EMBEDDING_BACKEND=local`. |
| `429` while ingesting | Free tier: 20 req/min, 50 req/day. Resume later (`ingest` is idempotent), lower `RAG_EMBEDDING_BATCH_SIZE`, or switch to the free local backend (`RAG_EMBEDDING_BACKEND=local`), which uses no provider quota. |
| `Chroma query failed` | Delete `data/rag_index/` and run `ingest --rebuild`. |
| `Expected operand value to be an int or a float` | Chroma only compares numbers. Use `deadline_ordinal` (the schema stores `date.toordinal()`), `--deadline-after/--deadline-before`, or rebuild a legacy index that only has ISO `deadline` strings. |
| Answers are the extractive list | `RAG_LLM_MODEL` empty, the free model was rate-limited, or it returned nothing. Check the warning; retry when the free quota resets or configure another `:free` model in `RAG_LLM_FALLBACK_MODEL`. |
| `manifest model ... differs` | The embedding model changed; run `ingest --rebuild`. |
| OpenRouter returns `No auth credentials found` | Set `OPENROUTER_API_KEY` (or `RAG_LLM_API_KEY`) in `.env`. |
| OpenRouter returns `model not found` | Use the `openrouter/<vendor>/<model>` id from openrouter.ai/models. |
| Extraction/matching results look stale | The cache is content-addressed; delete `data/cache/rag/` or bump the version constant after changing the prompt/rules. |
| A repeated question returns an old answer | `RAG_ANSWER_CACHE_ENABLED=1`; lower `RAG_ANSWER_CACHE_TTL_DAYS`, delete `data/cache/rag/rag_answers`, or set it to `0`. |
