"""Minimal headless CLI for the Funding Finder agent.

Examples
--------
    python -m agent.cli run --profile profile.json --strict-rag
    python -m agent.cli resume <run_id>
    python -m agent.cli doctor

The CLI is intentionally small: it exercises the same pause/resume pipeline as
the tests and prints the data mode, RAG status, opportunities, criteria counts
and the Markdown report path.  By default it auto-confirms the human checkpoint
so a headless run finishes; pass ``--pause`` to stop at the checkpoint and
review the saved state first.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Sequence

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from .pipeline import (  # noqa: E402
    CHECKPOINT_1,
    new_run,
    run as run_pipeline,
    submit_human_decisions,
)
from .state import HumanDecision, RunState  # noqa: E402


def _profile(path: str | None) -> dict[str, Any]:
    if path:
        data = json.loads(
            Path(path).read_text(encoding="utf-8-sig")
        )
    else:
        data = json.load(sys.stdin)
    if not isinstance(data, dict):
        raise SystemExit("The profile must be a JSON object.")
    return data


def _confirm_all(state: RunState) -> RunState:
    decisions = [
        HumanDecision(
            checkpoint=CHECKPOINT_1,
            item_id=item.id,
            action="confirm",
            rationale="Auto-confirmación del CLI headless.",
        )
        for item in state.items
    ]
    return submit_human_decisions(state, decisions)


def _summary(state: RunState) -> None:
    counts = {"met": 0, "unclear": 0, "not_met": 0}
    for item in state.items:
        for criterion in item.criteria:
            counts[criterion.verdict] = counts.get(criterion.verdict, 0) + 1
    print(f"run_id:       {state.run_id}")
    print(f"status:       {state.status}")
    print(f"data_mode:    {state.data_mode}")
    print(f"rag_status:   {state.rag_status}")
    print(f"index_status: {state.index_status}")
    print(f"extraction:   {state.extraction_status}")
    print(f"matching:     {state.matching_status}")
    print(f"opportunities:{len(state.items)}")
    included = sum(1 for item in state.items if item.included)
    excluded = len(state.items) - included
    if state.data_mode == "rag":
        print(f"included:     {included} ({excluded} excluded)")
    for award in state.excluded_direct_awards:
        print(f"direct_award: {award.get('title')} — {award.get('reason')}")
    for relaxed in state.relaxed_filters:
        print(f"relaxed:      {relaxed}")
    print(
        "criteria:     "
        f"{counts['met']} met / {counts['unclear']} unclear / "
        f"{counts['not_met']} not_met"
    )
    if state.usage.calls:
        print(f"llm_calls:    {state.usage.calls} ({state.usage.tokens} tokens)")
    if state.usage.cache_hits:
        print(f"cache_hits:   {state.usage.cache_hits} (steps served locally)")
    if state.rag_error:
        print(f"rag_error:    {state.rag_error}")
    if state.extraction_error:
        print(f"extract_err:  {state.extraction_error}")
    if state.matching_error:
        print(f"match_error:  {state.matching_error}")
    for warning in state.index_warnings:
        print(f"index_warning: {warning}")
    if state.errors:
        for error in state.errors:
            print(f"error:        {error}")
    markdown_path = state.output.get("markdown_path")
    if markdown_path:
        print(f"report:       {markdown_path}")
    elif state.status == "waiting_for_human":
        print(
            "report:       pending (run paused at checkpoint_1; "
            f"use `python -m agent.cli resume {state.run_id}`)"
        )


def _run(args: argparse.Namespace) -> int:
    profile = _profile(args.profile)
    state = run_pipeline(
        new_run(
            profile,
            strict_rag=args.strict_rag,
            include_direct_awards=(
                True if args.include_direct_awards else None
            ),
        )
    )
    if state.status == "waiting_for_human" and not args.pause:
        state = _confirm_all(state)
    _summary(state)
    return 0 if state.status in {"done", "waiting_for_human"} else 1


def _resume(args: argparse.Namespace) -> int:
    state = RunState.load(args.run_id)
    if args.strict_rag:
        state.strict_rag = True
    if args.include_direct_awards:
        state.include_direct_awards = True
    if state.status == "waiting_for_human" and not args.pause:
        state = _confirm_all(state)
    elif state.status == "error":
        state.status = "running"
        state = run_pipeline(state)
        if state.status == "waiting_for_human" and not args.pause:
            state = _confirm_all(state)
    elif state.status == "done":
        pass
    else:
        state = run_pipeline(state)
    _summary(state)
    return 0 if state.status in {"done", "waiting_for_human"} else 1


def _doctor(args: argparse.Namespace) -> int:
    from src.rag.service import RagService

    from .llm import provider_hint

    report = RagService().doctor(probe=not args.no_probe)
    print(f"Index: {report['stats']['index_dir']}")
    for check in report["checks"]:
        mark = "OK  " if check["ok"] else "FAIL"
        print(f"[{mark}] {check['name']}: {check['detail']}")
    print(f"LLM provider: {provider_hint()}")
    if report["stats"].get("warnings"):
        print("Warnings:")
        for warning in report["stats"]["warnings"]:
            print(f"  - {warning}")
    print()
    print("Doctor: " + ("OK" if report["ok"] else "issues found"))
    return 0 if report["ok"] else 1


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m agent.cli",
        description="Headless Funding Finder agent.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    run_parser = sub.add_parser("run", help="start a new run")
    run_parser.add_argument("--profile", required=True, help="profile JSON file")
    run_parser.add_argument(
        "--strict-rag",
        action="store_true",
        help="fail instead of falling back to mock data when RAG fails",
    )
    run_parser.add_argument(
        "--pause",
        action="store_true",
        help="stop at checkpoint_1 instead of auto-confirming",
    )
    run_parser.add_argument(
        "--include-direct-awards",
        action="store_true",
        help="include nominal grants/direct awards (excluded by default)",
    )

    resume = sub.add_parser("resume", help="continue a saved run")
    resume.add_argument("run_id")
    resume.add_argument("--strict-rag", action="store_true")
    resume.add_argument("--pause", action="store_true")
    resume.add_argument(
        "--include-direct-awards",
        action="store_true",
        help="include nominal grants/direct awards (excluded by default)",
    )

    doctor = sub.add_parser("doctor", help="check the RAG index and LLM config")
    doctor.add_argument("--no-probe", action="store_true")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if args.command == "run":
        return _run(args)
    if args.command == "resume":
        return _resume(args)
    return _doctor(args)


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
