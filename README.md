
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
mock data. No AI model is connected yet; `agent/llm.py` defines the interface
for the next iteration.

### Local setup

Requirements: Python 3.11 or 3.12.

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env      # optional until the model wrapper is connected
streamlit run app.py
```

Open <http://localhost:8501>, click **Load example profile**, then **Start
analysis**. The run pauses at the human checkpoint: change a verdict, edit a
criterion or exclude an opportunity, add a one-line rationale, and click
**Confirm and continue**. The final screen shows the report and offers Markdown
and JSON downloads.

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
  pipeline.py       # step functions and the runner (mock data)
  llm.py            # model wrapper interface (not connected yet)
app.py              # Streamlit UI (form, checkpoint, report)
data/
  runs/             # run JSON + Markdown exports (ignored by git)
  cache/            # model/search cache for later (ignored by git)
  demo_runs/        # cached runs for judge demo mode (later)
docs/
  ai_log.md         # AI tools and models used while building
  AI Manifest.md    # summary table of AI usage
scripts/
  smoke_test.py     # headless end-to-end check
requirements.txt
.env.example
```

### What is mocked

- Three synthetic funding opportunities with mock requirements and evidence.
- The `extract` and `matching` steps use deterministic rules, not a model.
- Deadlines, amounts and quotes are demo data and are labelled as such on
  screen and in the exported report.
- `agent/llm.py` intentionally raises `LLMNotConfiguredError` until the real
  free-tier fallback chain is implemented.

### Environment variables

Copy `.env.example` to `.env`. Keys are only needed once the model wrapper is
connected; the walking skeleton runs without them. `.env` is ignored by git.


## 16. Contributing and License

_Pending: contribution guide and license._
