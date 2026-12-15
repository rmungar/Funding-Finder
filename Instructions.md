# Execution instructions - Data ingestion

Quick guide for loading funding opportunities locally. The canonical
reference, including the agent pipeline and RAG, is
[`docs/documentation/SETUP.md`](docs/documentation/SETUP.md).

> **Last reviewed:** December 12, 2026. Previous versions mentioned
> `run_eu_weekly.py` and a separate database per source; neither exists now.
> There is now a single script (`run_weekly.py`) and a single DuckDB.

## Requirements

- Python 3.11 or later (tested with 3.12 and 3.14).
- Git.
- Internet access to query public APIs.
- No credentials are required: BDNS, EU Funding & Tenders, and French aid
  opportunities are queried through public endpoints.

## Set up the virtual environment

Linux / macOS:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

Windows PowerShell:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

Activate `.venv` whenever you open a new terminal. Activation also allows the
scripts to find the `dbt` command.

## Configuration

Everything is stored in **a single DuckDB file** (`data/funding.duckdb` by
default). Paths and load windows can be changed in `.env`:

```dotenv
# Paths (optional)
FUNDING_DUCKDB_PATH=data/funding.duckdb
FUNDING_DBT_DIR=src/dbt
DLT_PIPELINES_DIR=.dlt_pipelines

# First-load window (default: last 3 months)
FUNDING_INITIAL_DATE=2025-01-01
BDNS_INITIAL_DATE=2025-01-01
EU_INITIAL_DATE=2025-01-01
FR_INITIAL_DATE=2025-01-01

# Optional limits
INGESTION_MAX_ITEMS=100
INGESTION_RATE_LIMIT=9
```

All values have a default in [`src/config.py`](src/config.py).

## Run ingestion

```bash
python run_weekly.py
```

The script loads the three sources (`bdns`, `eu`, `fr`), runs the dbt models,
and writes a run manifest. Options:

```bash
python run_weekly.py --sources eu,fr          # only two sources
python run_weekly.py --max-items 20           # limited test
python run_weekly.py --initial-date 2025-01-01
python run_weekly.py --page-size 50
python run_weekly.py --skip-dbt               # raw load, without transformation
python run_weekly.py -v                       # detailed log
```

Exit codes:

| Code | Meaning |
|---:|---|
| `0` | Everything succeeded. |
| `3` | Partial ingestion: one source failed, but the mart was built with the others. |
| `1` | No source could be ingested. |
| `2` | Ingestion completed, but dbt failed (or did not run). |

`--max-items` keeps the most recent records from each source and is useful for
validating the workflow without waiting for the complete load. `--initial-date`
only affects the first load; subsequent loads use dlt's state.

## Resulting data

- `raw_bdns`: BDNS opportunities (Spain).
- `raw_eu_funding.opportunities`: EU Funding & Tenders.
- `raw_fr_aides`: French aid opportunities.
- `marts.dim_opportunity`: canonical table consumed by RAG and the agent.
- `data/ingestion_runs/latest.json`: manifest with source status, dbt results,
  and a small quality report.

API queries are read-only. dlt consolidates results only in the local DuckDB.
`data/` is ignored by git.

## After ingestion

Rebuild the RAG index so the agent can see the new opportunities:

```bash
python -m src.rag.cli ingest --rebuild
python -m src.rag.cli stats
```

Run the agent in RAG mode:

```bash
RAG_AGENT_ENABLED=1 python -m agent.cli run --profile profile.json --pause
```

In PowerShell:

```powershell
$env:RAG_AGENT_ENABLED = "1"
python -m agent.cli run --profile profile.json --pause
```

The RAG layer details are available in [`docs/rag.md`](docs/rag.md).
