# Human Judgment Evidence — Funding Finder

Status: **FINAL — implementation evidence verified and a real human-review case
captured in the public demo video (2026-12-15).**
Last updated: 2026-12-15.

This document consolidates the evidence that Funding Finder keeps the eligibility
decision with the founder. It separates what is enforced in code, what the
published run traces record, and the real human-review action captured in the
demo video. Everything below is verifiable from the repository or from the video;
nothing is invented.

Primary video evidence:
[Funding Finder — demo video](https://www.youtube.com/watch?v=tq4lZwoIO9w)
(YouTube, channel *Eduardo Sumariva Salgado*, 2:10 min, published 2026-12-15).

Related documents:
[Human judgment section in `AI_DISCLOSURE.md`](AI_DISCLOSURE.md#4-human-judgment-section) (design),
[Human checkpoint in `ARCHITECTURE.md`](ARCHITECTURE.md#4-human-checkpoint-checkpoint_1) (checkpoint flow),
[`evidence/README.md`](evidence/README.md) (run traces),
[`README.md`](README.md) ([tracking table](README.md#3-tabla-de-seguimiento) and [risk table](README.md#6-riesgos-frente-a-los-criterios-del-reto)).

## 1. What is already verified in the repository

### 1.1 The pipeline really stops for a human

- `agent/pipeline.py` (`checkpoint_1_step`) sets `status = "waiting_for_human"`
  whenever a non-empty shortlist has no `HumanDecision` records for
  `checkpoint_1` (lines 446–466).
- The pause is covered by automated tests: `tests/test_pipeline_rag.py:29` and
  `scripts/smoke_test.py:55-66` assert the waiting status and its persistence
  after reloading the saved JSON.
- Human decisions are append-only in `RunState.human_decisions`
  (`agent/state.py:137`, `RunState.add_decisions` at lines 220–223). The state is
  saved atomically to `data/runs/<run_id>.json`.

### 1.2 The decision vocabulary and rationale are recorded

- `DecisionAction` supports `accept`, `edit`, `reject`, `add` and `confirm`
  (`agent/state.py:51`).
- `HumanDecision` stores `checkpoint`, `item_id`, `criterion_id`, `action`,
  `new_value`, `rationale` and an ISO-8601 UTC `timestamp`
  (`agent/state.py:98-109`).
- The Gradio UI exposes **Accept / Edit / Reject** per opportunity with a
  rationale field and requires every opportunity to be reviewed before export
  (`app.py:200-210` and `app.py:467-490`; review helpers in `ui/agent_view.py`).
- The CLI supports `--pause` to stop at the checkpoint instead of auto-confirming
  (`agent/cli.py:177`).
- The exported report embeds the `human_decisions` list and the disclaimer that
  the report is a reading aid, not an eligibility decision
  (`agent/pipeline.py:502-508`).

### 1.3 Code-enforced safeguards that keep eligibility human-owned

- `met` requires profile support, an evidence excerpt and a reason; otherwise the
  verdict is downgraded to `unclear` (`agent/matching.py:480-524`).
- `not_met` requires an explicit reason/contradiction; otherwise it is downgraded
  to `unclear` (`agent/matching.py:513-515`).
- Covered by `tests/test_matching.py:93` (`test_llm_met_without_evidence_is_downgraded`).
- The agent never decides whether to apply; it only produces the shortlist and
  checklist for the founder.

### 1.4 Decisions present in the three published traces

The published traces in `evidence/trazas/` contain persisted decisions, but all
of them are automated confirmations, not evidence of a person reviewing:

| Run | Profile | Decisions recorded | Action | Rationale | Timestamp |
|---|---|---|---:|---|---|
| `f7f8b59f` | Startup de IA | 4 | `confirm` | `Auto-confirmación del CLI headless.` | `2026-12-09T07:44:52+00:00` |
| `caf433b5` | Pyme hotelera rural | 10 | `confirm` | `Confirmacion del run de medicion (checkpoint humano ejercitado).` | `2026-12-12T16:50:28+00:00` |
| `5f5fad05` | Cooperativa agrícola ecológica | 6 | `confirm` | `Auto-confirmación del CLI headless.` | `2026-12-14T11:09:41+00:00` |

Total: **20 `confirm`, 0 `accept`, 0 `edit`, 0 `reject`, 0 `add`**. The
confirmations originate from `agent/cli.py` (`_confirm_all`) and
`measurements/measure_run.py:126-136`, which submit `confirm` decisions to resume
a headless run. They prove the checkpoint and audit trail work end to end, but
they are not by themselves evidence of a human changing the agent's output.

## 2. Real human-review case captured in the demo video

The public video shows a reviewer using the Gradio **Human review** panel on a
real shortlist of 3 opportunities, selecting **Reject**, typing a rationale,
recording the decision and confirming the review to generate the final report.

### 2.1 Session context shown on screen

- **Video timestamp range:** ≈ `01:10`–`01:22` (human checkpoint and resulting
  report).
- **Profile shown in the UI:** “A construction business looking for financing”;
  country Spain; sector Construction / housing; beneficiary Any; funding type Any;
  stage Any; budget `EUR 120000`; 3 opportunities to analyse.
- **Shortlist summary:** 3 of 3 included; 0 excluded for insufficient
  requirements; criteria 3 appear met, 9 unclear, 0 not met; 2 direct awards
  excluded.
- **Report timestamp shown:** `Generated: 2026-12-14T23:15:14+00:00`.
- **Reviewer identity:** not displayed in the video; the video is published on
  the team channel. No reviewer name is asserted here.

### 2.2 Reject decision timeline

At `01:10` the opportunity dropdown lists the three shortlisted items:

1. `bdns:934562` — *Resolución de 8 de octubre de 2026, del Director del Instituto
   de Fomento de la Región de Murcia, de convocatoria plurianual de ayudas para
   incentivar la contratación de servicios de innovación y competitividad por las
   Pymes regionales. Cheque TIC.*
   (source: https://www.infosubvenciones.es/bdnstrans/GE/es/convocatorias/934562)
2. `bdns:938077` — *ESPAÑA CRECE - ICO CRECIMIENTO Y EXPANSIÓN (MRR) (mínimis
   general)*
3. `bdns:945111` — *Programa Insular de Parques Infantiles 2026, para municipios
   con población inferior a los 20.000 habitantes.*

On `bdns:934562`, the reviewer:

- selects **Reject** at ≈ `01:12`;
- types the rationale **“Doesn't match this company's profile.”** at ≈ `01:12`–`01:14`;
- records the decision: the counter advances from `0/3` to `1/3 opportunities
  reviewed` at ≈ `01:14`.

The other two opportunities are successively marked **Accept**, reaching `2/3`
and then `3/3 opportunities reviewed. Report generated` at ≈ `01:18`. The
reviewer then confirms the review, and the generated report is shown.

### 2.3 Resulting exported report

At ≈ `01:22` the report includes the **Human decisions** table:

| Action | Item | Rationale |
|---|---|---|
| `reject` | `bdns:934562` | `Doesn't match this company's profile.` |
| `accept` | `bdns:938077` | `Doesn't match this company's profile.` |
| `accept` | `bdns:945111` | `Doesn't match this company's profile.` |

The report also carries the disclaimer: *“This report is a reading aid, not an
eligibility decision. Check the official terms before applying.”*

Evidence captures extracted from the video:

- [`evidence/human-review-reject-01m14s.jpg`](evidence/human-review-reject-01m14s.jpg)
  — Reject selected, rationale typed, counter at `1/3` (video `01:14`).
- [`evidence/human-decisions-report-01m22s.jpg`](evidence/human-decisions-report-01m22s.jpg)
  — generated report with the Human decisions table (video `01:22`).

### 2.4 Caveats and limits of this evidence

- **No `edit` or `add` case is shown** in this video; it demonstrates `reject`,
  `accept` and `confirm`.
- **The rationale field carried over between opportunities:** in the final table
  all three rows show the same sentence “Doesn't match this company's profile.”,
  including the two `accept` rows. The reject is clear and human-chosen, but the
  two accepts' rationales should not be read as a statement that the company
  matches; they reflect the field retaining text between reviews in this UI
  session. This is a UX/audit-clarity issue worth fixing before relying on
  accept rationale as evidence of fit.
- **No run JSON is published alongside the video:** the persisted `HumanDecision`
  records and exact ISO timestamps exist in the local run state
  (`data/runs/<run_id>.json`), but only the report timestamp and the video
  timeline are public. The reviewer's identity/role is not shown.

## 3. How to capture additional or cleaner evidence

```bash
# Pause at checkpoint_1 instead of auto-confirming
python -m agent.cli run --profile docs/documentation/evidence/perfil-hotel.json \
  --strict-rag --pause

# Inspect the saved state (status should be waiting_for_human)
python -m json.tool data/runs/<run_id>.json

# Or use the Gradio UI: analyse, record accept/edit/reject + rationale for every
# opportunity, then confirm the review to generate the report.
```

For a future capture that closes the [caveats and limits of this evidence](#24-caveats-and-limits-of-this-evidence):

1. Start with a profile and run where at least one opportunity is clearly
   rejected for a concrete reason (sector, geography, beneficiary or amount).
2. Record an `edit` or `add` decision as well, so all non-trivial actions are
   represented.
3. Clear or re-enter the rationale for each opportunity so each row has its own
   reason.
4. Keep the saved run JSON and export the report alongside the video timestamp.
