#!/usr/bin/env python3
"""Headless end-to-end check for the walking skeleton.

Run from the repository root:

    python scripts/smoke_test.py

It verifies the full flow without Streamlit:

1. the pipeline pauses at the human checkpoint;
2. the state JSON is written and can be loaded again;
3. human decisions resume the run;
4. the report is rendered and exported;
5. the final state is ``done`` and reloads correctly.
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# Keep the smoke test hermetic: never write into the real data/runs folder.
TMP_RUNS = Path(tempfile.mkdtemp(prefix="funding-finder-smoke-"))
os.environ["FUNDING_FINDER_RUNS_DIR"] = str(TMP_RUNS)
# This check asserts the synthetic walking-skeleton data, so it must stay in
# mock mode even when `.env` enables the RAG layer.
os.environ["RAG_AGENT_ENABLED"] = "0"

from agent.pipeline import CHECKPOINT_1, new_run, run, submit_human_decisions  # noqa: E402
from agent.state import HumanDecision, RunState  # noqa: E402

PROFILE = {
    "description": "A platform that helps small municipalities reuse public data.",
    "sector": "Civic tech",
    "stage": "pre-seed",
    "location": "Valencia, Spain",
    "budget": "EUR 150,000",
}


def check(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)
    print(f"  ok - {message}")


def main() -> int:
    print("1. Starting a run and pausing at the human checkpoint")
    state = run(new_run(PROFILE))
    check(state.status == "waiting_for_human", "status is waiting_for_human")
    check(state.step == CHECKPOINT_1, "step stays at checkpoint_1")
    check(len(state.items) == 3, "three mock opportunities were extracted")
    check(state.decisions_for(CHECKPOINT_1) == [], "no decisions recorded yet")

    json_path = TMP_RUNS / f"{state.run_id}.json"
    check(json_path.is_file(), f"state saved to {json_path.name}")

    print("2. Reloading the saved state")
    reloaded = RunState.load(state.run_id)
    check(reloaded.run_id == state.run_id, "run id survives the round-trip")
    check(reloaded.status == "waiting_for_human", "status survives the round-trip")
    check(len(reloaded.items) == 3, "items survive the round-trip")

    print("3. Simulating human review")
    decisions: list[HumanDecision] = []
    for item in reloaded.items:
        decisions.append(
            HumanDecision(
                checkpoint=CHECKPOINT_1,
                item_id=item.id,
                action="confirm",
                rationale="Reviewed the mock checklist.",
            )
        )

    # The founder changes one verdict, then the UI mutates the item and records
    # an edit decision.  The report must reflect the edit.
    first_item = reloaded.items[0]
    first_criterion = first_item.criteria[0]
    first_criterion.verdict = "not_met"
    first_criterion.note = "Founder correction during the smoke test."
    decisions.append(
        HumanDecision(
            checkpoint=CHECKPOINT_1,
            item_id=first_item.id,
            criterion_id=first_criterion.id,
            action="edit",
            new_value="not_met",
            rationale="The incorporation date is older than the mock limit.",
        )
    )

    print("4. Resuming after the checkpoint")
    state = submit_human_decisions(reloaded, decisions)
    check(state.status == "done", "run finished with status done")
    check(state.step is None, "no pending step remains")
    check(bool(state.output.get("markdown")), "markdown report was rendered")
    check(
        state.output.get("markdown_path", "").endswith(".md"),
        "markdown path was recorded",
    )
    check(
        Path(state.output["markdown_path"]).is_file(),
        "markdown file exists on disk",
    )
    check(
        len(state.output.get("shortlist", [])) == 3,
        "shortlist contains all included opportunities",
    )
    check(
        "Appears not to be met" in state.output["markdown"],
        "human-corrected verdict appears in the report",
    )

    print("5. Reloading the finished run")
    finished = RunState.load(state.run_id)
    check(finished.status == "done", "finished state reloads as done")
    check(len(finished.human_decisions) == 4, "human decisions were persisted")
    check(
        finished.human_decisions[-1].rationale
        == "The incorporation date is older than the mock limit.",
        "decision rationale was persisted",
    )

    print("6. Error handling")
    broken = new_run(PROFILE)
    broken.step = "does_not_exist"
    broken = run(broken)
    check(broken.status == "error", "unknown step stops with status error")
    check(bool(broken.errors), "error message was recorded")
    check(
        (TMP_RUNS / f"{broken.run_id}.json").is_file(),
        "failed run is still saved for retry",
    )

    print("")
    print(f"Walking skeleton OK. Run files: {TMP_RUNS}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
