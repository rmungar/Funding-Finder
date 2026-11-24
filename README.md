
# Funding Opportunities Finder

> An agent that takes a description of your startup and its stage, searches for public funding opportunities (grants, accelerators, competitions), reads their eligibility requirements, and returns a shortlist with a checklist per opportunity. **You decide which ones to apply to.**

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
16. [Contributing and License](#16-contributing-and-license)

---

## 1. Overview

Finding early-stage funding is slow, fragmented, and full of fine print. This project automates the most tedious part: **discovering relevant opportunities and reading their requirements**, leaving the final decision to the founder.

The agent never states that "you meet the requirements." It presents evidence, flags doubts, and defers confirmation to a human.

## 2. What It Does

- Receives a description of the startup (sector, stage, location, team, revenue, etc.).
- Searches public funding databases: BDNS (Spain), EU grants/calls and French
  aids. Tenders and *concesiones* are out of scope.
- Reads and extracts the eligibility criteria each source exposes.
- Produces a **prioritized shortlist** with a **checklist per opportunity**:
  - criteria that **appear to be met** (with a source citation),
  - criteria that are **unclear** or ambiguous,
  - criteria that **are not met**,
  - **required documents** and **deadlines**.

## 3. How It Works (Flow)

1. **Profile:** the founder describes their startup (or fills in a structured form).
2. **Discovery:** the agent reads fresh opportunities from the canonical DuckDB
   mart, filtered by country and status.
3. **Extraction:** criteria come from the sources' structured fields
   (beneficiaries, sectors, conditions, descriptions). PDFs and *bases
   reguladoras* are phase C.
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

The current MVP (phase A+B) uses three public sources, all loaded into one local
DuckDB file (`data/funding.duckdb`):

| Source | Coverage | Scope |
|---|---|---|
| **BDNS** (`infosubvenciones.es`) | Spain | All administrations (state, regional, local, other). Public API. |
| **EU Funding & Tenders** | European Union | Grants and calls only. **Tenders are excluded.** |
| **Base des aides aux entreprises** | France | Open-data mirror published via `data.gouv.fr` (`data.cquest.org`). Permanent aids without a deadline are included. |

Rules:

- First load covers the **last 6 months for BDNS** and the **last 24 months for
  France** (see [Installation and Usage](#15-installation-and-usage)).
- French aids with `date_fin = 0000-00-00` are treated as permanent/open.
- BDNS `concesiones` are **not** ingested (personal data, not needed).
- PDFs and *bases reguladoras* are **phase C** and are not parsed yet.
- Only sources that can be accessed legally and reliably are used. Selection
  criteria: cost, stability, reuse license, geographic coverage, and update
  frequency.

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

- Funding calls **change and close**: outdated data is a real risk. Rows not
  refreshed within `FUNDING_STALE_AFTER_DAYS` (default 30) are marked stale and
  hidden from the agent.
- Eligibility text is often **ambiguous**, and comes in **different languages and formats**.
- **Phase A+B does not parse PDFs or *bases reguladoras***. Criteria come from
  the structured fields the sources expose (beneficiaries, sectors, conditions,
  descriptions). The required-documents checklist is therefore incomplete.
- The BDNS API may return an HTML "access denied" page on some networks; the
  run continues with the other sources and records the failure.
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

**Status:** phase A+B. The agent reads real opportunities from a local DuckDB
built from BDNS, EU grants/calls and the French aids database. A synthetic demo
mode keeps the flow runnable without a database. No AI model is connected yet;
matching is rule-based and `agent/llm.py` defines the interface for the next
iteration.

### Local setup

Requirements: Python 3.11 or newer (tested with 3.14.9).

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
cp .env.example .env             # optional; defaults work out of the box
```

Build the database (manual run, no scheduler yet):

```bash
python run_weekly.py --max-items 100   # first validation run
python run_weekly.py                   # full load with the default windows
```

Default first-load windows differ by source:

| Source | Window | Why |
|---|---|---|
| BDNS (Spain) | **6 months** | Each call needs a detail request; the 24-month window is roughly 140k calls and about 8 hours at 5 req/s. |
| EU grants/calls | API status filter (open + forthcoming) | No date window needed; closed calls become stale. |
| France | **24 months** | One CSV snapshot; permanent aids without a deadline are always kept. |

To load the full 24 months of BDNS (or any other custom window), pass the
date explicitly:

```bash
python run_weekly.py --sources bdns --initial-date 2024-11-23
```

`--max-items` is a validation cap, not a backfill cursor: a capped BDNS run
does not advance the cursor, so the next uncapped run still covers the whole
window.

Then start the UI:

```bash
streamlit run app.py
```

Open <http://localhost:8501>, click **Load example profile**, then **Start
analysis**. By default the agent queries `marts.dim_opportunity`; tick **Use
synthetic demo data** to run without a database. The run pauses at the human
checkpoint: change a verdict, edit a criterion or exclude an opportunity, add a
one-line rationale, and click **Confirm and continue**. The final screen shows
the report and offers Markdown and JSON downloads.

The ingestion writes a manifest to `data/ingestion_runs/latest.json` with the
status of each source, the dbt result and per-source counts. A failed source does
not stop the others; see `Instrucciones.md` for the full command reference.

### Headless check

The smoke test proves the pause/resume flow without Streamlit:

```bash
python scripts/smoke_test.py
```

It runs the pipeline, verifies the pause at `checkpoint_1`, reloads the saved
JSON, injects human decisions, and checks that the final report is exported.

### Folder map

```text
agent/
  state.py          # RunState and serializable sub-models
  pipeline.py       # step functions; real repository by default, demo fallback
  llm.py            # model wrapper interface (not connected yet)
app.py              # Streamlit UI (form, checkpoint, report)
run_weekly.py       # manual ingestion: dlt -> dbt -> manifest
run_eu_weekly.py    # compatibility wrapper for the EU source only
src/funding_finder/
  config.py         # one DuckDB path and all environment defaults
  models.py         # canonical OpportunityRecord
  extraction/       # BDNS, EU and France dlt connectors
  dbt/              # staging, marts (dim_opportunity), tests, snapshots
  storage/          # read-only repository over marts.dim_opportunity
data/
  funding.duckdb    # raw + staging + marts (ignored by git)
  ingestion_runs/   # run manifests, latest.json (ignored by git)
  runs/             # run JSON + Markdown exports (ignored by git)
docs/
  ai_log.md         # AI tools and models used while building
  AI Manifest.md    # summary table of AI usage
scripts/
  smoke_test.py     # headless end-to-end check
tests/              # ingestion, repository and pipeline tests
requirements.txt
.env.example
```

### What is mocked

- Demo mode uses three synthetic opportunities with mock requirements and
  evidence; the UI and the exported report label them as demo data.
- Matching is deterministic and rule-based, not a model.
- In real mode, criteria come from the source's structured fields. PDFs and
  *bases reguladoras* are not parsed yet, so the document checklist is empty and
  explicitly marked as pending phase C.
- `agent/llm.py` intentionally raises `LLMNotConfiguredError` until the real
  free-tier fallback chain is implemented.

### Environment variables

Copy `.env.example` to `.env`. Every value has a working default, so the
walking skeleton runs without editing it. `.env` is ignored by git.

| Variable | Default | Purpose |
|---|---|---|
| `FUNDING_DUCKDB_PATH` | `data/funding.duckdb` | Single database used by ingestion, dbt and the agent. |
| `FUNDING_DBT_DIR` | `src/funding_finder/dbt` | dbt project directory. |
| `BDNS_INITIAL_DATE` / `FR_INITIAL_DATE` | 6 / 24 months ago | First-load window per source. |
| `FUNDING_STALE_AFTER_DAYS` | `30` | Hide rows not refreshed in this many days. |
| `FUNDING_AGENT_RESULT_LIMIT` | `25` | Maximum opportunities returned by the agent. |
| `EU_INCLUDE_TENDERS` | `false` | Keep tenders out of the EU source. |
| `FUNDING_FINDER_DEMO_MODE` | `false` | Start the UI in demo mode. |


## 16. Contributing and License

_Pending: contribution guide and license._
