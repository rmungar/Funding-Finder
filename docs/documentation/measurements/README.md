# Measured usage

Evidence for the calls, tokens and wall-clock time quoted in
[Measured calls and tokens per run in `../AI_DISCLOSURE.md`](../AI_DISCLOSURE.md#2-measured-calls-and-tokens-per-run).

| File | What it is |
|---|---|
| [`measure_run.py`](measure_run.py) | Reproducible harness. Runs the real pipeline on the real RAG index with caches off, wrapping `agent.llm._completion` and `RagService.ask` so every chat request is counted. |
| [`2026-12-12-usage.json`](2026-12-12-usage.json) | The official measurement (run `caf433b5`). |
| `usage.json` | Default output path of the harness when `FF_MEASURE_OUT` is not set. Overwritten on each run. |

## Official run — 2026-12-12, run `caf433b5`

| Metric | Value |
|---|---|
| Opportunities exported | 10 |
| Provider requests | 26 (25 through `agent.llm` + 1 final answer) |
| Tokens reported | 106,461 |
| Cost reported | $0.00 |
| Wall-clock | 329.5 s |
| `extraction_status` / `matching_status` | `ok` / `ok` |
| Verdicts | 9 `met`, 32 `unclear`, 0 `not_met` |
| Served model | `meta/muse-ember-1.1:free` (25/25) |

Configuration: `RAG_LLM_MODEL=openrouter/meta/muse-ember-1.1:free`,
`RAG_LLM_FALLBACK_MODEL=openrouter/nvidia/nemotron-3.5-super-vl:free`,
`RAG_LLM_MAX_TOKENS=3000`, `RAG_CACHE_ENABLED=0`,
`RAG_EMBEDDING_BACKEND=local` (`Qwen/Qwen3-Embedding-0.6B`, CUDA).

The final-answer request returned an empty completion, so the system produced the
deterministic extractive answer (7,269 characters) and the provider reported no usage
for that one request. The 106,461 tokens therefore cover the 25 requests routed through
`agent.llm`.

## Earlier attempt — run `1f20c68a` (kept for traceability)

Same profile and index, but with the code default `RAG_LLM_MAX_TOKENS=700`, which made
the free models return empty completions:

| Metric | Value |
|---|---|
| Provider attempts | 62 |
| Tokens reported | 80,174 |
| Wall-clock | 382.0 s |
| `extraction_status` | `fallback` |
| `matching_status` | `ok` (deterministic) |

This attempt shows the deterministic fallback working under rate limits and truncation.
It is **not** the figure to quote for the agent’s normal behaviour. The run JSON lives in
`data/runs/1f20c68a.json`, which is gitignored because `data/` is local run data.

## Reproduce

```bash
python docs/documentation/measurements/measure_run.py
```

Optional environment variables: `FF_MEASURE_MODEL`, `FF_MEASURE_FALLBACK`,
`FF_MEASURE_LIMIT`, `FF_MEASURE_MAX_TOKENS`, `FF_MEASURE_TIMEOUT`,
`FF_MEASURE_RETRIES`, `FF_MEASURE_EMBEDDING_BACKEND`, `FF_MEASURE_OUT`.

The script imports `sentence_transformers` before putting the repository on
`sys.path`, because the repository’s top-level `profile.py` shadows the standard-library
`profile` module and breaks the torch import when the repo root comes first. Run it as a
script (as above); `python -m` from the repo root can hit that shadowing.
