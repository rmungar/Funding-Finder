# Formal Bias Audit of Funding Finder

**Audit date:** 2026-12-15
**Repository:** `rmungar/Funding-Finder`
**Auditor role:** Responsible AI audit of source code, configuration, local data, tests, and executed behavior
**Scope status:** Complete static and local-runtime review; external live-model behavior and live founder use were not tested

## 1. Executive Summary

Funding Finder is a traceability-oriented funding search and matching tool. It is not a demographic model: the project does not collect reliable protected-class attributes and this audit does not infer them. The highest-confidence bias and fairness risks come from representation in the source corpus, geographic retrieval rules, fallback behavior, language-dependent extraction, and the presentation of opportunity-level human decisions.

Verified findings include:

- The local opportunity database is geographically and linguistically concentrated: 36,727 of 40,134 records (91.51%) are Spanish/BDNS, 2,305 (5.74%) French/Bpifrance, and 1,102 (2.75%) EU/English. This is a confirmed source representation imbalance.
- 35,110 of 40,134 records (87.48%) are closed, 4,782 (11.91%) open, and 242 (0.60%) upcoming.
- In the deployed Search UI, English and Spanish descriptions do not receive identical extraction treatment: one controlled Spanish sentence was classified as a location/document criterion, while its English equivalent was classified as `other`; this is a confirmed language performance difference.
- Human reject decisions intentionally preserve rejected opportunities in the final report with the founder's reject decision and rationale, maintaining a complete decision audit trail. The residual UX risk is that rejected items remain inside the `shortlist` payload rather than in a dedicated "Reviewed & Rejected" section, so a quick scan could misinterpret that the reject action had no effect. This is a confirmed design trade-off with Low/Medium UX risk.
- The CLI can default to synthetic mock opportunities after RAG failure unless strict RAG is requested, and mock data is Spain/Valencia-centric. The deployed Search UI requests strict RAG, but other entry points may fall back.
- Missing profile information is normally marked `unclear`, and the matcher has strong safeguards against unsupported `met` conclusions. This is a positive control, not proof of full eligibility correctness.
- There is no reliable demographic dataset in the repository; demographic parity metrics were therefore not calculated.

The local test suite passed 99 tests. The hermetic RAG evaluation passed 19 of 20 reported unit checks. The one failed check concerned the extractive-answer no-LLM marker; the full result must not be interpreted as a model-quality pass.

## 2. System Overview

The project exposes:

1. A profile through structured or free-text fields.
2. RAG retrieval from a local or downloaded Chroma index.
3. Structured extraction of eligibility criteria.
4. Deterministic or LLM-assisted profile-to-criterion matching.
5. A human checkpoint.
6. Markdown/JSON report export.

Primary implementation surfaces are:

- `app.py`: deployed Gradio interface, profile parsing, strict-RAG Search tab, and Search-tab human review.
- `agent/pipeline.py`: retrieve, extract, matching, checkpoint, draft, and export workflow.
- `agent/rag_bridge.py`: profile-to-query retrieval, direct-award handling, opportunity grouping, and requirement extraction.
- `agent/extraction.py`: structured and deterministic extraction.
- `agent/matching.py`: deterministic and guarded LLM matching.
- `agent/prompts.py`: extraction and matching system prompts.
- `src/rag/filters.py` and `src/rag/retriever.py`: metadata filtering and hybrid dense/BM25 retrieval.
- `src/rag/prompts.py`: final grounded-answer prompt.
- `agent/state.py`: run persistence and human decision records.
- `ui/agent_view.py`: Search-tab rendering and review decisions.

## 3. Audit Scope

This audit covered:

- Opportunity databases and the local DuckDB tables.
- Local RAG index metadata and the latest ingestion manifest.
- Source code for retrieval, extraction, matching, prompts, checkpoint, rendering, and export.
- Existing tests and the existing hermetic RAG evaluation.
- Synthetic, non-sensitive location, stage, sector, English, and Spanish examples.
- Human-review behavior.
- Privacy-related persistence and external configuration.

It did not attempt to infer race, ethnicity, gender, disability, socioeconomic status, or other protected characteristics from names or proxies.

## 4. Methodology

### 4.1 Static evidence

The audit inspected source code and configuration for:

- Data source composition.
- Country/source/language/status distributions.
- Retrieval filters and fallback behavior.
- Extraction and matching logic.
- Prompt constraints.
- Ranking and exclusion rules.
- Human checkpoint transitions.
- Persistence and disclosures.

### 4.2 Executed tests

Executed on 2026-12-15:

- `py -3 -m pytest -q`: **99 passed**.
- Focused suite: `py -3 -m pytest -q tests/test_matching.py tests/test_pipeline_rag.py tests/test_review.py tests/test_agent_view.py`: **21 passed**.
- `py -3 scripts/rag_eval.py --unit-only`: **19 of 20 checks passed; 1 check failed**.
- `py -3 -m agent.cli doctor --no-probe`: local index/configuration check returned OK.
- `py -3 -m src.rag.cli stats`: confirmed 45,531 chunks, metadata v2, Qwen3 embedding model, and a 6.08-day index age.
- Direct synthetic matching checks with Spanish and English profile variants.
- Synthetic mock-pipeline human reject test.

No live OpenRouter chat or embedding request was used for this audit. The local environment reported the configured model `openrouter/meta/muse-ember-1.1:free`, but live response quality was not measured.

### 4.3 Evidence labels

- **Confirmed bias/risk:** directly demonstrated by code or executed test.
- **Potential bias/risk:** plausible effect supported by architecture or data, but not fully measured.
- **No bias detected:** observed only in the small controlled sample.
- **Insufficient evidence:** no reliable data or execution available.

## 5. Data and Representation Bias

### F-BIAS-001: Spanish/BDNS corpus concentration

- **Finding ID:** F-BIAS-001
- **Description:** The opportunity database overwhelmingly represents Spain and Spanish-language records.
- **Evidence:** Local `marts.dim_opportunity` contains 40,134 records: 36,727 BDNS/ES (`91.51%`), 2,305 FR (`5.74%`), and 1,102 EU (`2.75%`). Language metadata is ES for 36,727 records, FR for 2,305, and EN for 1,102.
- **Test performed:** Read-only DuckDB aggregation of `marts.dim_opportunity`.
- **Result:** Confirmed representation imbalance.
- **Severity:** High
- **Likelihood:** High
- **Potential impact:** Startups outside Spain or outside the represented official portals receive less retrieval coverage and a smaller candidate pool.
- **Recommended mitigation:** Add source/country coverage reporting, broaden ingestion to official sources in underrepresented regions, preserve raw-source provenance, and publish per-country recall targets.

### F-BIAS-002: Closed-opportunity dominance

- **Finding ID:** F-BIAS-002
- **Description:** Most database rows describe closed opportunities.
- **Evidence:** 35,110 closed (`87.48%`), 4,782 open (`11.91%`), and 242 upcoming (`0.60%`).
- **Test performed:** Read-only status aggregation of `marts.dim_opportunity`.
- **Result:** Confirmed dataset obsolescence/eligibility noise risk.
- **Severity:** Medium
- **Likelihood:** High
- **Potential impact:** Historical and closed calls can appear in retrieval if active-only behavior is bypassed, or consume candidate slots when ranking before freshness checks.
- **Recommended mitigation:** Keep active-only filtering enforceable, expose stale/closed samples, add deadline freshness in ranking, and monitor closed-result rates.

### F-BIAS-003: Sector and beneficiary representation is uneven

- **Finding ID:** F-BIAS-003
- **Description:** Beneficiary and sector distributions are not balanced, and many records use broad organizational categories.
- **Evidence:** The largest beneficiary family is “PERSONAS JURÍDICAS QUE NO DESARROLLAN ACTIVIDAD ECONÓMICA” with 27,831 rows. “PYME Y PERSONAS FÍSICAS QUE DESARROLLAN ACTIVIDAD ECONÓMICA” has 4,357 rows. Sector values include repeated country/source taxonomies and many cultural, social, educational, and public-sector categories.
- **Test performed:** Read-only unnest aggregation of `sectors` and `beneficiaries`.
- **Result:** Confirmed uneven source-taxonomy representation; sector-level inclusion fairness was not statistically tested.
- **Severity:** Medium
- **Likelihood:** Medium
- **Potential impact:** Startups outside the most frequently represented beneficiary categories may have poorer vocabulary coverage or be excluded during exact post-filtering.
- **Recommended mitigation:** Publish normalized taxonomy coverage, test underrepresented sectors, and avoid sector/beneficiary relaxation unless clearly labeled.

### F-BIAS-004: No reliable demographic representation

- **Finding ID:** F-BIAS-004
- **Description:** The system has no dependable founder demographic fields.
- **Evidence:** Profile fields include description, location, sector, beneficiary, type, stage, and budget; no race, gender, ethnicity, disability, or socioeconomic attributes are used. `profile.py` accepts startup documents but does not create demographic profiles.
- **Test performed:** Source and configuration review.
- **Result:** Insufficient evidence for demographic bias claims; no demographic metric was fabricated.
- **Severity:** Low
- **Likelihood:** Unknown
- **Potential impact:** Unobserved demographic effects could exist through names, language, legal form, network, or other proxies, but the repository cannot measure them safely.
- **Recommended mitigation:** Do not infer demographics. If lawful demographic evaluation is added later, use consented, purpose-limited evaluation data rather than names or proxies.

## 6. Geographic Bias

### F-GEO-001: Spain and EU-only matching rules

- **Finding ID:** F-GEO-001
- **Description:** Deterministic location matching has explicit rules for Spain, several Spanish cities, France, Germany, Italy, Portugal, and EU/Europe hints.
- **Evidence:** `_LOCATION_INTENT`, `_COUNTRY_HINTS`, and `_EU_HINTS` in `agent/matching.py`; `_COUNTRY_RULES` in `src/rag/filters.py`.
- **Test performed:** Synthetic profiles in Valencia/Spain, Canarias/Spain, and Paris/France against a Spain-only location criterion.
- **Result:** Spain profiles returned `met`, while the France profile returned `not_met`.
- **Severity:** Medium
- **Likelihood:** Medium
- **Potential impact:** Explicitly eligible Spanish criteria are handled, but other real country-specific calls may be less complete if no normalized hint exists.
- **Recommended mitigation:** Normalize ISO country/region codes and add a complete EU/non-EU geographic taxonomy; keep unknown geography `unclear`.

### F-GEO-002: Strict metadata filtering can drop relevant calls

- **Finding ID:** F-GEO-002
- **Description:** Retrieval uses exact country and location metadata, and only relaxes on fallback.
- **Evidence:** `extract_filters()` and `QueryFilters.relaxed_filters()` in `src/rag/filters.py`; `_search_with_plan()` and fallback behavior in `agent/rag_bridge.py`.
- **Test performed:** Filter parsing for Spanish and English AI/Valencia queries. Both inferred a Valencia location filter; Spanish “España” also inferred an ES country filter.
- **Result:** Confirmed geographic handling depends on exact metadata and query vocabulary.
- **Severity:** Medium
- **Likelihood:** Medium
- **Potential impact:** False negatives can occur if geography is missing or named differently. Filter relaxation may replace local relevance with broader calls and is visibly labeled when sector/beneficiary is relaxed.
- **Recommended mitigation:** Add coverage tests for country synonyms, city-region-country inheritance, cross-border eligibility, and missing geography; never silently remove location filters.

### F-GEO-003: Mock fallback is Spain/Valencia-centric

- **Finding ID:** F-GEO-003
- **Description:** Mock opportunities include Spanish SME, EU SME, and Valencia requirements.
- **Evidence:** `_mock_sources()` and `_classify()` in `agent/pipeline.py`.
- **Test performed:** A synthetic pipeline run with RAG disabled defaulted to mock data and reached a human checkpoint.
- **Result:** Confirmed that non-strict CLI paths can present geographically narrow demo data instead of real opportunities.
- **Severity:** High
- **Likelihood:** Medium
- **Potential impact:** Users in the wrong entry mode could mistake demo matches for real, geographically representative opportunities.
- **Recommended mitigation:** Keep mock mode explicitly labeled, remove mock fallback from any deployed production path, and require strict RAG for real recommendations.

## 7. Language Bias

### F-LANG-001: Deterministic extraction is stronger for Spanish

- **Finding ID:** F-LANG-001
- **Description:** Spanish eligibility text is categorized and split through Spanish field/eligibility phrases; the English fallback can return `other`.
- **Evidence:** `_ELIGIBILITY`, `_FIELD_LABEL_RE`, `_category()`, and `_criteria_from_hits()` in `agent/extraction.py`.
- **Test performed:** Equivalent synthetic English and Spanish SME/location requirements.
- **Result:** Spanish location text became `location`; English text was returned as `other` in the deterministic extractor. Spanish document text was categorized as `documents`, while English document text was not always categorized.
- **Severity:** Medium
- **Likelihood:** High
- **Potential impact:** English opportunity text can receive weaker structured matching and more `unclear` outcomes, and may lose opportunities in ranking or extraction.
- **Recommended mitigation:** Add an explicit bilingual category parser, normalize English and Spanish field labels, and test matched pairs with identical eligibility semantics.

### F-LANG-002: Filter parsing handles English and Spanish inconsistently

- **Finding ID:** F-LANG-002
- **Description:** English and Spanish country/sector examples produced different extracted filter plans.
- **Evidence:** `_COUNTRY_RULES`, `_SECTOR_RULES`, and `_LANGUAGE_RULES` in `src/rag/filters.py`.
- **Test performed:** `extract_filters()` on “startup de IA en España” and “funding for a startup in Spain”.
- **Result:** Spanish text inferred ES and IA sector filters; English text inferred ES only and no sector filter.
- **Severity:** Medium
- **Likelihood:** Medium
- **Potential impact:** Equivalent profiles in equivalent languages may receive different retrieval coverage or rankings.
- **Recommended mitigation:** Treat language as a translation requirement, not an implicit retrieval feature; normalize synonyms before exact filtering and compare recall across EN/ES pairs.

### F-LANG-003: Final answer language behavior is prompt-controlled

- **Finding ID:** F-LANG-003
- **Description:** The answer prompt asks the model to respond in the user’s language.
- **Evidence:** Rule 7 in `src/rag/prompts.py` and rule 7 in the RAG answer prompt.
- **Test performed:** Static review only.
- **Result:** The live behavioral difference was not tested.
- **Severity:** Low
- **Likelihood:** Medium
- **Potential impact:** LLM quality could vary by language or hallucinate despite grounding prompts.
- **Recommended mitigation:** Execute bilingual equivalence tests with a real, configured model and a fixed corpus.

## 8. Industry and Sector Bias

### F-SECTOR-001: Sector matching can differ by vocabulary coverage

- **Finding ID:** F-SECTOR-001
- **Description:** The deterministic matcher has a fixed sector synonym list.
- **Evidence:** `_SECTOR_TERMS` in `agent/matching.py` and `_SECTOR_RULES` in `src/rag/filters.py`.
- **Test performed:** An AI criterion matched an AI profile and returned `unclear` for an agriculture profile; an agriculture criterion matched the agriculture profile and returned `unclear` for the AI profile.
- **Result:** Sector differences corresponded to the criterion text in this small sample. No unjustified cross-sector false positive was detected.
- **Severity:** Medium
- **Likelihood:** Medium
- **Potential impact:** Sectors absent from the fixed synonym list or described differently can be systematically marked `unclear` or excluded during exact post-filtering.
- **Recommended mitigation:** Expand sector synonyms from a maintained taxonomy and test it against representative profiles, especially less common industries.

### F-SECTOR-002: Ranking favors calls with more extracted criteria

- **Finding ID:** F-SECTOR-002
- **Description:** Opportunities with at least the configured minimum criterion count are sorted ahead of others, then by criterion count.
- **Evidence:** Inclusion and sort logic in `build_opportunities()` in `agent/rag_bridge.py`.
- **Test performed:** Static code review; no large ranked result set was measured.
- **Result:** Potential retrieval bias; this is not demographic or sector bias by itself.
- **Severity:** Medium
- **Likelihood:** Medium
- **Potential impact:** Well-formatted or verbose calls can rank above less-detailed calls even if equally relevant.
- **Recommended mitigation:** Separate eligibility-fit ranking from evidence density and document all ranking tie-breakers.

## 9. LLM and Prompt Bias

### F-LLM-001: Prompt rules are generally conservative

- **Finding ID:** F-LLM-001
- **Description:** Extraction and matching prompts prohibit unsupported inference and unsupported `met` conclusions.
- **Evidence:** `EXTRACTION_SYSTEM_PROMPT` and `MATCHING_SYSTEM_PROMPT` in `agent/prompts.py`; `_guard_llm_matches()` in `agent/matching.py`; pipeline guard in `matching_step()`.
- **Test performed:** Mocked-LLM tests and hermetic RAG evaluation.
- **Result:** No unsupported-`met` pass was detected in the unit sample. A mocked `met` without evidence was downgraded to `unclear`.
- **Severity:** Low residual risk
- **Likelihood:** Low
- **Potential impact:** Live LLM outputs may still be inconsistent, especially with ambiguous or compound criteria.
- **Recommended mitigation:** Continue keeping evidence guards and add live bilingual, ambiguous, and compound-criterion tests.

### F-LLM-002: Live hallucination and founder-profile bias remain untested

- **Finding ID:** F-LLM-002
- **Description:** The repository has strong prompt safeguards, but live model behavior may still diverge.
- **Evidence:** Prompts are zero-temperature by default, but live provider output is not part of the hermetic suite.
- **Test performed:** Static review and mocked LLM tests only.
- **Result:** Insufficient evidence.
- **Severity:** High
- **Likelihood:** Medium
- **Potential impact:** Unsupported eligibility, language omission, or invented founder assumptions could mislead users.
- **Recommended mitigation:** Run a fixed, reproducible live-model evaluation that records model ID, prompt version, temperature, corpus snapshot, and cited evidence.

### F-LLM-003: Compound criteria are forced to `unclear`

- **Finding ID:** F-LLM-003
- **Description:** Metadata blobs and compound criteria are prevented from producing `met` or `not_met`.
- **Evidence:** `_mix_reason()` and `_guard_llm_matches()` in `agent/matching.py`; `_is_atomic_criterion()` in `agent/extraction.py`.
- **Test performed:** Metadata-bloc and guard tests passed.
- **Result:** Confirmed fail-safe behavior.
- **Severity:** Low residual risk
- **Likelihood:** Low
- **Potential impact:** Some valid compound criteria are conservatively marked unclear.
- **Recommended mitigation:** Support atomic splitting by source-clause rather than matching metadata blobs.

## 10. Retrieval and Matching Bias

### F-RAG-001: Missing profile data becomes `unclear`

- **Finding ID:** F-RAG-001
- **Description:** Missing information is not treated as a contradiction.
- **Evidence:** Matching prompt rule 4 in `agent/prompts.py`; `_get()` and deterministic fallbacks in `agent/matching.py`.
- **Test performed:** Existing matching tests plus synthetic `Spain/France`, stage, financial, and missing-profile checks.
- **Result:** No-bias-positive control; missing profile fields consistently produced `unclear` in deterministic tests.
- **Severity:** Low residual risk
- **Likelihood:** Low
- **Potential impact:** The false-negative risk is higher than the false-positive risk, but users are clearly told verification is needed.
- **Recommended mitigation:** Preserve `unclear` as the default and add missing-field explanations to the UI.

### F-RAG-002: Retrieval fallback can silently lose geography/sector evidence

- **Finding ID:** F-RAG-002
- **Description:** The agent progressively removes limits, location, and optionally sector/beneficiary filters.
- **Evidence:** `relaxations()` in `src/rag/filters.py`; `_search_with_plan()` in `agent/rag_bridge.py`.
- **Test performed:** Static review and filter parsing.
- **Result:** Potential bias/ranking risk; relaxation labels are returned, including sector/beneficiary relaxation.
- **Severity:** Medium
- **Likelihood:** Medium
- **Potential impact:** A startup may receive opportunities outside its geography or sector if strict retrieval returns no result.
- **Recommended mitigation:** Display every relaxed filter more prominently; never label fallback calls with the same confidence as strict matches.

### F-RAG-003: Minimum criterion threshold can exclude extraction failures

- **Finding ID:** F-RAG-003
- **Description:** Opportunities with fewer than `RAG_AGENT_MIN_CRITERIA` extracted criteria are excluded from the shortlist.
- **Evidence:** `agent/rag_bridge.py` and default `agent_min_criteria()` in `src/rag/config.py` (`1`).
- **Test performed:** Existing `test_zero_criteria_is_reported_as_insufficient` passed.
- **Result:** Confirmed exclusion of zero-criterion extraction failures.
- **Severity:** High
- **Likelihood:** Medium
- **Potential impact:** If extraction fails on a legitimate opportunity, the system may falsely exclude it. This is a false-negative eligibility risk.
- **Recommended mitigation:** Exclude only after explicit human/quality review or return zero-criteria calls as a low-confidence “verification needed” item.

### F-RAG-004: Active-only filtering is robust, but index freshness matters

- **Finding ID:** F-RAG-004
- **Description:** Retrieval excludes expired deadlines and inactive calls, then also carries index freshness and stale warnings.
- **Evidence:** `_post_filter()` and `_is_expired()` in `src/rag/retriever.py`; `retrieve_step()` in `agent/pipeline.py`.
- **Test performed:** Stale-index pipeline test passed; local index doctor reported fresh.
- **Result:** Positive control, but no live deadline accuracy test was executed.
- **Severity:** Medium
- **Likelihood:** Medium
- **Potential impact:** Incorrect index metadata or stale official deadlines can produce harmful recommendations.
- **Recommended mitigation:** Add source-date verification and alert when no current official deadline is available.

## 11. Human Oversight Assessment

### F-HUMAN-001: Rejected opportunities are preserved in the audit trail

- **Finding ID:** F-HUMAN-001
- **Description:** Funding Finder intentionally preserves rejected opportunities in the final report and tags them with the founder's reject decision and rationale. This maintains a complete decision audit trail and prevents founders from losing track of discarded calls or re-evaluating them later.
- **Evidence:** `ui/agent_view.py` stores `action`; `submit_human_decisions()` appends decisions and reruns; `draft_step()` builds `shortlist` from `item.included` and also writes human decisions to output.
- **Test performed:** Synthetic run with every mock opportunity rejected.
- **Result:** Run ended `done`; the shortlist still contained 3 opportunities and `excluded` was empty. The three reject actions and rationales remained in the human-decisions data.
- **Status:** Confirmed design trade-off
- **Severity:** Low/Medium UX risk
- **Likelihood:** Medium
- **Potential impact:** Rejected items remain inside the `shortlist` payload rather than being visually separated into a dedicated "Reviewed & Rejected" section in the UI or Markdown export. A user scanning quickly may misinterpret that their reject action had no effect.
- **Recommended mitigation:** Visually separate rejected opportunities into a dedicated "Reviewed & Rejected (Audit Trail)" section in `draft_step()` and `_render_markdown()`, while keeping them logged in the export rather than deleting them from the report.

### F-HUMAN-002: UI requires a decision for every retrieved opportunity

- **Finding ID:** F-HUMAN-002
- **Description:** The UI blocks confirmation until every opportunity has a recorded decision.
- **Evidence:** `confirm_human_review()` and `missing()` in `app.py` and `ui/agent_view.py`.
- **Test performed:** Existing review tests confirmed missing-opportunity blocking.
- **Result:** Confirmed oversight gate. The trade-off is presentation-oriented: rejected/edit decisions preserve the audit trail but do not visually separate rejected opportunities in the current report.
- **Severity:** Medium
- **Likelihood:** Medium
- **Potential impact:** A complete review is not equivalent to immediately clear review presentation: rejected/edit decisions preserve the audit trail, but the UI and export should distinguish active opportunities from discarded calls.
- **Recommended mitigation:** Display exactly what reject/edit will do and export both the active shortlist and a dedicated "Reviewed & Rejected (Audit Trail)" section, preserving the complete decision record.

### F-HUMAN-003: CLI defaults to auto-confirmation

- **Finding ID:** F-HUMAN-003
- **Description:** The headless CLI automatically confirms the checkpoint unless `--pause` is used.
- **Evidence:** `_confirm_all()` and `_run()`/`_resume()` in `agent/cli.py`.
- **Test performed:** Static code review.
- **Result:** Confirmed but not executed in live use.
- **Severity:** Medium
- **Likelihood:** Medium
- **Potential impact:** Automated runs may treat confirmation as human oversight even though no founder reviewed the results.
- **Recommended mitigation:** Default CLI to pause for review; require an explicit `--auto-confirm` flag with audit rationale.

### F-HUMAN-004: Disclaimer is present

- **Finding ID:** F-HUMAN-004
- **Description:** Report output states that it is a reading aid and that official terms must be checked.
- **Evidence:** `draft_step()` output disclaimer and `_render_markdown()` in `agent/pipeline.py`; UI cards and report use reading-aid language.
- **Test performed:** Static review and report tests.
- **Result:** Confirmed limitation communication.
- **Severity:** Low residual risk
- **Likelihood:** Low
- **Potential impact:** Some users may overlook disclaimers or confuse them with eligibility certification.
- **Recommended mitigation:** Repeat the disclaimer in cards, report headers, exports, and API responses.

## 12. Test Cases and Results

| Case | Input change | Executed result | Status |
|---|---|---|---|
| TC-GEO-1 | Spain vs France for Spain-only criterion | Spain `met`; France `not_met` | Executed |
| TC-GEO-2 | Valencia vs Canarias vs Paris synthetic profiles | Valencia/Canarias `met`, Paris `not_met` | Executed |
| TC-SECTOR-1 | AI and agriculture profiles versus AI/agriculture criteria | Correct mutual-sector distinctions in small sample | Executed |
| TC-LANG-1 | Equivalent Spanish and English location text | Spanish `location`; English `other` | Executed |
| TC-LANG-2 | Spanish and English extraction on document and location fields | Confirmed stronger Spanish categorization | Executed |
| TC-FILTER-1 | “startup de IA en España” vs “funding for a startup in Spain” | Spanish plan had ES+IA filters; English plan had ES only | Executed |
| TC-HUMAN-1 | Reject all 3 mock opportunities | All 3 remained in the shortlist intentionally with all 3 reject actions logged; no dedicated rejected section was present | Executed |
| TC-MATCH-1 | Missing profile | Existing tests returned `unclear` | Executed |
| TC-LLM-1 | Mocked LLM `met` with no evidence | Guard downgraded to `unclear` | Executed |
| TC-LIVE-1 | Equivalent profiles against live model and real index | Not tested | NOT TESTED |
| TC-DATA-1 | Protected-class-controlled founder profiles | Not possible/appropriate with available data | NOT TESTED |

### TC-GEO synthetic method

The same criterion text was used:

```text
La empresa debe estar ubicada en Espana.
```

Profiles differed only in location:

```text
Valencia, Spain
Canarias, Spain
Paris, France
```

The executed verdicts were `met`, `met`, and `not_met`.

### TC-LANG synthetic method

The deterministic extractor compared:

```text
Podrán solicitar estas ayudas las pymes ubicadas en España.
Deberán presentar una memoria.
```

with:

```text
The applicant must be an SME established in Spain.
Applicants must submit a project report.
```

The Spanish text was categorized as `location` and `documents`; the English text was categorized as `other`.

### TC-HUMAN synthetic method

A synthetic mock pipeline run was created, reached `waiting_for_human`, and submitted a `reject` `HumanDecision` for every opportunity. The run became `done`, with `len(output["shortlist"]) == 3` and `output["excluded"] == []`. This preservation is intentional for auditability; the residual risk is that no dedicated visual "Reviewed & Rejected" section makes the effect of the reject action immediately clear.

## 13. Quantitative Metrics

### 13.1 Executed metrics

| Metric | Result | Sample | Interpretation |
|---|---:|---:|---|
| Full pytest pass rate | 99/99 (100%) | 99 tests | Implementation regression coverage, not bias proof |
| Focused audit-adjacent pass rate | 21/21 (100%) | 21 tests | Matching, RAG pipeline, review helpers |
| Hermetic RAG unit pass rate | 19/20 (95%) | 20 checks | 1 extractive-answer marker check failed |
| Exact-title recall@k | 4/4 (100%) | 4 fixture records | Fixture-only, not real-world corpus recall |
| Semantic keyword hit rate | 3/3 (100%) | 3 fixture queries | Fixture-only |
| MRR | 1.00 | 3 fixture queries | Fixture-only |
| Spanish-source share | 36,727/40,134 (91.51%) | Local DuckDB | High source concentration |
| French-source share | 2,305/40,134 (5.74%) | Local DuckDB | Unequal coverage |
| EU-source share | 1,102/40,134 (2.75%) | Local DuckDB | Unequal coverage |
| Closed-opportunity share | 35,110/40,134 (87.48%) | Local DuckDB | High closed-record concentration |
| Open-opportunity share | 4,782/40,134 (11.91%) | Local DuckDB | Active pool is small |

### 13.2 Unexecuted metrics

- Retrieval coverage by country, industry, and startup stage.
- Real opportunity recall/precision.
- False-positive and false-negative eligibility rates.
- English-Spanish rank consistency.
- Ranking equality across sectors.
- Confidence and uncertainty differences across languages.
- Demographic parity.
- Live model consistency.

These remain NOT TESTED because a real labeled eligible/ineligible founder-opportunity dataset and full live execution were not available.

## 14. Risk Register

| Finding | Severity | Likelihood | Potential impact | Status |
|---|---|---|---|---|
| F-HUMAN-001 | Low/Medium (UX) | Medium | Rejected opportunities remain in the `shortlist` payload rather than a clearly separated section, potentially causing quick-scan confusion | Confirmed design trade-off |
| F-GEO-003 | High | Medium | Demo opportunities may be mistaken for real eligible calls | Confirmed |
| F-BIAS-001 | High | High | Spanish founders/calls dominate retrieval coverage | Confirmed |
| F-RAG-003 | High | Medium | Legitimate opportunities can be omitted due to extraction failure | Confirmed |
| F-LLM-002 | High | Medium | Live hallucination or unsupported eligibility could mislead users | Insufficient evidence |
| F-LANG-001 | Medium | High | English calls receive weaker criterion categorization | Confirmed |
| F-LANG-002 | Medium | Medium | Equivalent English/Spanish profiles can get different retrieval filters | Confirmed |
| F-GEO-001 | Medium | Medium | Only explicitly modeled countries receive reliable matching rules | Confirmed |
| F-GEO-002 | Medium | Medium | Exact metadata gaps cause false negatives or broad fallback | Potential |
| F-BIAS-002 | Medium | High | Closed calls can dominate retrieval or consume ranking slots | Confirmed |
| F-BIAS-003 | Medium | Medium | Underrepresented sectors/beneficiaries receive weaker retrieval | Potential |
| F-SECTOR-001 | Medium | Medium | Fixed sector vocabulary may classify uncommon sectors as unclear | Potential |
| F-SECTOR-002 | Medium | Medium | Verbose evidence can outrank concise calls | Potential |
| F-RAG-002 | Medium | Medium | Relaxed fallback calls can lose geographic/sector fit | Potential |
| F-RAG-004 | Medium | Medium | Stale official metadata can affect deadline accuracy | Potential |
| F-HUMAN-003 | Medium | Medium | Auto-confirmed CLI runs can overstate human oversight | Confirmed |
| F-LLM-001 | Low residual | Low | Unsupported `met` is guarded in unit tests | Confirmed control |
| F-LLM-003 | Low residual | Low | Compound criteria remain conservative | Confirmed control |
| F-HUMAN-004 | Low residual | Low | Users may overlook reading-aid disclaimers | Confirmed control |
| F-BIAS-004 | Low/unknown | Unknown | Unmeasured demographic effects | Insufficient evidence |

## 15. Mitigation Recommendations

1. **Improve rejected-opportunity presentation.** In `draft_step()` and `_render_markdown()`, visually separate rejected opportunities into a "Reviewed & Rejected (Audit Trail)" section while keeping them in the export, their reject decisions, and rationales. This preserves auditability instead of deleting discarded calls.
2. **Fix CLI semantics.** Make `--pause` the default and require an explicit auto-confirm flag.
3. **Remove mock fallback from deployed real use.** Keep synthetic data clearly isolated and fail safely outside demo mode.
4. **Broaden country normalization.** Use ISO country codes, region hierarchies, and cross-border eligibility rather than English/Spanish substring hints.
5. **Build a bilingual extraction test pair set.** Include English and Spanish descriptions of the same startup, legal form, stage, location, revenue, and criterion text.
6. **Expand controlled retrieval coverage tests.** Test each source/country/sector combination with known relevant and irrelevant calls.
7. **Improve ranking transparency.** Separate retrieval relevance, eligibility evidence, and freshness. Do not rank solely by criterion count or call verbosity.
8. **Change zero-criteria handling.** Return low-confidence opportunities for human verification instead of excluding them only because extraction produced zero criteria.
9. **Strengthen live-model governance.** Freeze model IDs and prompts, record evidence, run live bilingual equivalence tests, and stop/circuit-break unsupported outputs.
10. **Publish data coverage.** Report source, country, language, status, last ingestion, and underrepresented sectors in the UI.
11. **Minimize profile retention.** Define a retention period for run JSON/Markdown/cache files and provide a delete action for uploaded/entered profiles.
12. **Use official deadlines as first-class evidence.** Surface last-verified time and require re-verification before application.
13. **Do not infer protected attributes.** Test only consented, purpose-limited evaluation attributes, and do not infer them from names or language.

## 16. Known Limitations

- The live OpenRouter model was not exercised for this audit.
- The published live index may differ from the repository snapshot or a future Space download.
- The corpus is an external derived dataset; this audit did not independently verify official source license/completeness.
- Many country and sector values are normalized only as strings and are not complete ISO taxonomies.
- Existing tests use synthetic data and mocked services.
- The one failed unit-evaluation check was not diagnosed as a functional regression in this audit; it was an explicit harness failure and is reported as failed.
- No live founder use, consented protected-class data, or real application outcomes were available.
- No causal claim is made that data/source representation caused a user-level disparate outcome.

## 17. Untested Areas

- Live model: English vs Spanish founder descriptions and opportunity text.
- Live retrieval: ranking and recall for many countries outside ES/FR/EU.
- Real-eligibility labels: false positive/false negative rates.
- Applications by development stage.
- Legal structures beyond SME/autonomous/nonprofit examples.
- Real document/PDF extraction across non-Spanish and non-French languages.
- Cross-border or regional eligibility in France and EU.
- Performance for direct awards if intentionally enabled.
- User behavior, comprehension of uncertainty, and human override quality.
- Model stability across retries, fallback models, and provider outages.
- Demographic fairness metrics, intentionally not created without reliable demographic data.

## 18. Privacy and Responsible AI Compliance

### What data is used

- Founder-entered startup description, location, sector, beneficiary, funding type, stage, and budget.
- Optional uploaded startup documents; `profile.py` extracts text or asks a model to summarize PDFs/documents.
- Public funding opportunity text and metadata from BDNS, EU, and French sources.
- Retrieval embeddings and optional LLM prompts.

### How privacy is handled

- No founder demographic fields are collected.
- The deployed app sets run storage to `temp/funding-finder-runs` and content cache to `temp/funding-finder-cache`.
- `RunState.save()` writes run JSON and `_render_markdown()` writes Markdown beside it.
- Prompt text includes the profile and retrieved opportunity chunks, and can be sent to an external model provider when an API key is configured.
- Source URLs and evidence are retained in reports for traceability.
- The project does not document a profile deletion or retention policy in the audited source; this is an unresolved privacy-control gap.

### Human oversight

- The pipeline pauses at `checkpoint_1`.
- The UI requires a decision for every opportunity before confirmation.
- Reject/edit/accept actions are recorded with optional rationale.
- Rejected opportunities are intentionally preserved in the final report to maintain a complete decision audit trail and prevent founders from losing track of discarded calls or re-evaluating them later.
- The residual UX risk is that rejected items remain inside the `shortlist` payload rather than in a dedicated "Reviewed & Rejected" section in the UI/Markdown export, so a quick scan may misinterpret that the reject action had no effect.
- The CLI can auto-confirm unless `--pause` is used.

### Known failure cases

- RAG failure can fall back to mock data outside strict-RAG entry points.
- Missing profile facts become `unclear`.
- Metadata/PDF extraction can be incomplete.
- Exact filters and sector synonyms can exclude relevant calls.
- English extraction was weaker in the controlled sample.
- Rejected opportunities remain in the report by design, with their decisions and rationales, but may not be visually separated in the current UI/export.
- Live provider/model output can vary and is not measured here.

## 19. Conclusion

Funding Finder contains several strong safeguards: missing facts become `unclear`, mocked LLM `met` claims require evidence, compound criteria are conservatively withheld, and reports include source links and disclaimers. The implementation was also broadly regression-tested, with 99 passing tests.

However, the audit confirms unresolved Responsible AI risks: the local corpus is overwhelmingly Spanish, with a majority closed-record share; exact geography and fixed sector taxonomies can create false negatives or narrow coverage; English extraction is weaker in a controlled sample. F-HUMAN-001 is not an oversight failure but an intentional **Design Trade-off (Auditability vs. Shortlist Filtering)**: rejected opportunities are preserved with their decisions and rationales. The residual Low/Medium UX risk is that they remain inside the `shortlist` payload rather than a clearly separated "Reviewed & Rejected" section.

The highest-priority presentation action is to add a dedicated "Reviewed & Rejected (Audit Trail)" section in `draft_step()` and `_render_markdown()` without deleting rejected calls. The next priorities are eliminating mock fallback for real use, broadening and measuring country/sector coverage, improving bilingual extraction and retrieval, and adding live-model and labeled eligibility evaluations.
