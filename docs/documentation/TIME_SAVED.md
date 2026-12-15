# Time-Saved Report

**Challenge:** AI Agents for Founders Challenge — HETIC 2026
**Agent:** Funding Finder
**Step measured:** screening public funding calls for one company profile and producing a per-opportunity eligibility checklist
**Measured run:** `caf433b5`, 2026-12-12
**Method:** the "after" is **measured**; the "before" is **estimated by step breakdown**, each unit time with its own justification. The challenge accepts a measured or reasonably estimated saving; this report states which is which.

---

## 1. Scope: one concrete step, not the whole journey

The agent does not "find funding". It does one step of the founder's workflow:

> Given a description of the company and its stage, search public funding calls, read their eligibility requirements, and return a shortlist with a per-opportunity checklist of criteria — each criterion backed by evidence text and a source URL.

The decision to apply, the final reading of the official terms, and the application itself stay with the human. The comparison below is deliberately scoped to **exactly the work the agent performed**, so that the two sides of the table cover the same task and the same opportunities.

---

## 2. Task before the agent (manual baseline)

A founder or an advisor does this by hand. The quantities are not invented: they are the output of the measured run (17 calls retrieved, 10 shortlisted, 41 criteria scored). Only the **unit times** are estimates.

| # | Step | Quantity | Unit time | Total | Why this unit time |
|--:|---|---:|---:|---:|---|
| 1 | Filter the funding portal by sector, region, status and beneficiary type | 1 session | 60 min | **60 min** | The corpus exposes 8 filter dimensions and the sector tagging is multi-valued and noisy (a single call can list 19 sectors), so the person iterates over combinations instead of running one query. |
| 2 | Triage the candidate calls by title and published extract | 17 calls | 3 min | **51 min** | Same 17 calls the agent retrieved. Skimming a title plus a 2–3 line extract is fast, but it is done 17 times. |
| 3 | Read the full call: beneficiaries, territory, budget, deadlines, requirements | 10 calls | 12 min | **120 min** | *Bases reguladoras* run 20–40 pages; 12 min is a fast but complete read targeted at the eligibility sections, not a full legal read. |
| 4 | Extract the eligibility criteria and check each one against the company profile | 10 calls | 10 min | **100 min** | 41 criteria were scored in the run → about 2.4 min per criterion, including locating the supporting sentence and the source link. |
| 5 | Write the shortlist entry: summary, amount, link, per-criterion verdict | 10 calls | 5 min | **50 min** | A checklist entry with a verdict and a justification per criterion. |
| | **Total, careful manual review** | | | **381 min ≈ 6 h 21 min** | |

### 2.1 The same task at three levels of effort

Unit times are judgement calls, so the report gives the range instead of a single flattering number. The **headline figure is the careful review**, because that is the scope the agent reproduces.

| Scenario | What the person does | Total |
|---|---|---:|
| Quick scan | Filters the portal, skims the 17 titles, opens the 3–4 most promising calls | **~90 min** |
| **Careful review (headline)** | Filters, triages 17, deep-reads 10, scores the criteria, writes the checklist | **381 min (6 h 21 min)** |
| Consultant-grade | Same, plus a full read of every *base reguladora* and cross-checking regional rules | **12–16 h** |

Sensitivity: a ±30 % error on every unit time still leaves the careful review at **4.4 h – 8.3 h**.

### 2.2 Breadth the manual baseline cannot cover

| Index snapshot | Date | Opportunities |
|---|---|---:|
| Local Qwen build (used by the measured run) | 2026-11-27 | 21,375 |
| Published index | 2026-12-11 | 22,048 |

Source: [Index snapshots in `docs/rag.md`](../rag.md#index-snapshots). `python -m src.rag.cli stats` is the authority for the index on a given machine.

The manual step above assumes the person reaches a workable candidate list. In practice nobody reads 21,000 calls: the human baseline is a *sample* chosen by portal filters, while the agent ranks the whole index. That difference is a qualitative gain on top of the time saving and is not converted into minutes here.

---

## 3. Task after the agent (measured)

| Item | Value | Source |
|---|---|---|
| Wall-clock for a full run, cold cache | **329.53 s (5 min 29.5 s)** | `measurements/2026-12-12-usage.json` → `totals.wall_clock_seconds` |
| Provider requests | 26 (25 chat + 1 final answer) | same file → `totals.provider_attempts` |
| Tokens reported | 106,461 | same file → `totals.tokens` |
| Cost reported | **$0.00** | same file → `totals.cost_usd` |
| Calls retrieved / criteria extracted | 17 / 60 | [`AI_DISCLOSURE.md` — Measured calls and tokens per run](AI_DISCLOSURE.md#2-measured-calls-and-tokens-per-run) |
| Calls shortlisted / criteria scored | 10 / 41 | same |
| Verdicts | 9 `met`, 32 `unclear`, 0 `not_met` | same |
| Model that served | `meta/muse-ember-1.1:free` (25/25) | same |

The wall-clock includes loading the local embedding model and the retrieval step, so it is the end-to-end cost of the step, not just the model latency.

**The human checkpoint is added to the "after" side.** The agent does not remove the human, and a saving that counts only machine time would be dishonest. Reviewing 10 shortlisted calls, resolving the 32 `unclear` verdicts that matter, and accepting / editing / rejecting each one is estimated at **12 minutes** (≈70 s per call, since the evidence and the source link are already in front of the reviewer).

---

## 4. Result

| | Before | After | Saved |
|---|---:|---:|---:|
| Per search, careful review | 381 min | 5.5 min agent + 12 min human = **17.5 min** | **363.5 min** |
| Reduction | | | **95.4 %** |
| Per opportunity (10 shortlisted) | 38.1 min | 0.55 min agent (+1.2 min human) | |
| Agent-only reduction, excluding the human checkpoint | 381 min | 5.5 min | 98.6 % |

The headline is **95.4 %**, because it includes the human who must review the output. The lower 98.6 % figure is reported only so the two effects are not confused.

### 4.1 Other effort levels

| Scenario | Before | After (agent + human) | Saved |
|---|---:|---:|---:|
| Quick scan | 90 min | 17.5 min | 80.6 % |
| **Careful review** | 381 min | 17.5 min | **95.4 %** |
| Consultant-grade | 720 min | 17.5 min | 97.6 % |

### 4.2 Recurring use (scenario, not a measurement)

Funding calls change constantly, so a founder repeats this search periodically. At the careful-review level, one search per month saves about **72.7 h per year** — roughly nine working days. This is an extrapolation of the measured run, not an additional measurement, and it assumes the profile stays the same.

---

## 5. Traceability: measured versus estimated

| Number | Value | Type | Where it comes from |
|---|---|---|---|
| Agent wall-clock | 329.53 s | **Measured** | `measurements/2026-12-12-usage.json`, reproducible with `measurements/measure_run.py` |
| Requests, tokens, cost | 26 / 106,461 / $0.00 | **Measured** | same file |
| Calls retrieved, criteria, verdicts | 17 / 60 / 41 | **Measured** | same file and `evidence/trazas/caf433b5.json` |
| Manual filter session | 60 min | Estimated | 8 filter dimensions, multi-valued noisy tagging |
| Triage per call | 3 min | Estimated | title + 2–3 line extract |
| Full read per call | 12 min | Estimated | 20–40 page *bases*, eligibility sections only |
| Criteria check per call | 10 min | Estimated | 41 criteria ÷ 10 calls ≈ 2.4 min per criterion |
| Checklist entry per call | 5 min | Estimated | verdict + justification per criterion |
| Human checkpoint | 12 min | Estimated | 10 calls × ~70 s, evidence already surfaced |

No unit time was stopwatched. Every estimated row is a round number with an explicit justification, and [The same task at three levels of effort](#21-the-same-task-at-three-levels-of-effort) gives the resulting range so a judge can see how sensitive the conclusion is. The challenge brief allows a saving that is "measured **or reasonably estimated**"; this report does not claim more precision than it has.

---

## 6. Assumptions and what would change the number

- **The agent's output defines the manual scope.** If a person would realistically shortlist fewer than 10 calls, steps 3–5 fall and the saving narrows. With 4 calls instead of 10, the baseline becomes 219 min (60 + 51 + 4 × 27) and the saving 92 %.
- **The 32 `unclear` verdicts are real work.** They are not failures hidden in the average: the human still has to resolve the ones that matter. That cost is already inside the 12-minute checkpoint, and it is why the headline is 95 % and not 99 %.
- **Free-model latency is variable.** 329.53 s was a cold-cache run on a free OpenRouter model; a warm cache or a faster model would improve the "after" side, and rate limits would worsen it.
- **The corpus changes.** Index counts differ per build ([Breadth the manual baseline cannot cover](#22-breadth-the-manual-baseline-cannot-cover)); the retrieval step scales with the number of opportunities, not with the manual baseline.
- **The step is search and screening only.** It does not include writing the application, gathering supporting documents, or the final legal check of the terms.

---

## 7. What the agent does not save

This is the honest boundary of the claim:

- **Final eligibility confirmation.** The agent surfaces evidence and links; the human confirms `met` against the official call before applying.
- **The decision.** Which calls are worth the effort is a judgement about strategy, capacity and fit, and it stays human.
- **The application.** Drafting the memory, the budget and the supporting documents is outside this step.

The agent removes reading and bookkeeping, not judgement.

---

## 8. Evidence and reproduction

| What | Where |
|---|---|
| Official measurement | [`measurements/2026-12-12-usage.json`](measurements/2026-12-12-usage.json) |
| Measurement harness | [`measurements/measure_run.py`](measurements/measure_run.py) |
| Usage figures with caveats | [Measured calls and tokens per run in `AI_DISCLOSURE.md`](AI_DISCLOSURE.md#2-measured-calls-and-tokens-per-run) |
| Run trace (JSON + Markdown) | [`evidence/trazas/caf433b5.json`](evidence/trazas/caf433b5.json) · [`caf433b5.md`](evidence/trazas/caf433b5.md) |
| Two further profiles | [`evidence/README.md`](evidence/README.md) |
| Index snapshots | [Index snapshots in `docs/rag.md`](../rag.md#index-snapshots) |

```bash
# Re-measure a run (writes usage.json; needs a free OpenRouter key and the RAG index)
python docs/documentation/measurements/measure_run.py

# Reproduce a run end to end
python -m agent.cli run --profile docs/documentation/evidence/perfil-hotel.json --strict-rag
```
