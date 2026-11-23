"""Pipeline runner and step functions for Funding Finder.

This is the walking skeleton: every step returns hard-coded or rule-based mock
data so the full flow (input -> matching -> human checkpoint -> report) can be
tested before any model is connected.

Adding a step
-------------
1. Write ``def my_step(state: RunState) -> RunState``.
2. Register it in ``STEP_FUNCTIONS``.
3. Insert its name in ``STEP_ORDER``.

The runner saves the state after every step, which gives pause/resume, run logs
and demo mode almost for free.
"""

from __future__ import annotations

import logging
from typing import Any, Callable

from .state import (
    Criterion,
    HumanDecision,
    Opportunity,
    RunState,
    utc_now,
)

logger = logging.getLogger(__name__)

# Pipeline definition --------------------------------------------------------

CHECKPOINT_1 = "checkpoint_1"

STEP_ORDER: list[str] = [
    "extract",
    "matching",
    CHECKPOINT_1,
    "draft",
    "export",
]

MAX_STEPS_PER_RUN = 50

MOCK_NOTICE = (
    "Demo data: these opportunities and requirements are synthetic examples "
    "created for the walking skeleton. They are not real calls and must not be "
    "used to decide whether to apply."
)


# Mock data ------------------------------------------------------------------


def _mock_sources() -> list[dict[str, Any]]:
    """Synthetic opportunities used to exercise the flow end to end."""
    return [
        {
            "id": "aurora",
            "name": "Aurora Pre-Seed Grant",
            "organization": "Aurora Innovation Agency",
            "deadline": "2027-03-31",
            "amount": "EUR 75,000 grant",
            "url": None,
            "last_verified": "2026-11-18 (mock)",
            "requirements": [
                "The company must be a Spanish SME registered in the last 24 months.",
                "The startup must be at pre-seed or seed stage.",
                "At least one founder must hold a majority stake.",
            ],
            "required_documents": [
                "Business plan (max. 10 pages)",
                "Founder CVs",
                "Proof of incorporation",
            ],
        },
        {
            "id": "blueprint",
            "name": "Blueprint SME Accelerator",
            "organization": "Blueprint Foundation",
            "deadline": "2027-01-15",
            "amount": "EUR 50,000 + mentoring",
            "url": None,
            "last_verified": "2026-11-18 (mock)",
            "requirements": [
                "The applicant must be an SME established in an EU Member State.",
                "The innovation must be at TRL 6 or above.",
                "The project must be submitted by a consortium of at least three partners.",
                "Annual turnover must be below EUR 10 million.",
            ],
            "required_documents": [
                "Technical annex",
                "Consortium agreement",
                "Budget spreadsheet",
            ],
        },
        {
            "id": "civic",
            "name": "Civic Tech Challenge",
            "organization": "City of Valencia",
            "deadline": "2026-12-20",
            "amount": "EUR 20,000 prize",
            "url": None,
            "last_verified": "2026-11-18 (mock)",
            "requirements": [
                "The project must be based in the Valencia region.",
                "The team must include at least two founders.",
                "The solution must address a public-interest challenge.",
                "The project must not have received public funding before.",
            ],
            "required_documents": [
                "Project summary",
                "Team description",
                "Demo or prototype link",
            ],
        },
    ]


_EU_HINTS = (
    "spain",
    "espana",
    "españa",
    "france",
    "germany",
    "italy",
    "portugal",
    "netherlands",
    "belgium",
    "ireland",
    "poland",
    "sweden",
    "denmark",
    "finland",
    "austria",
    "greece",
    "czech",
    "romania",
    "hungary",
    "bulgaria",
    "croatia",
    "slovakia",
    "slovenia",
    "estonia",
    "latvia",
    "lithuania",
    "luxembourg",
    "malta",
    "cyprus",
    "eu",
    "europe",
)


def _classify(requirement: str, user_input: dict[str, Any]) -> tuple[str, str]:
    """Return ``(verdict, reason)`` for a requirement using simple demo rules.

    The rules only look at the profile fields the form collects.  Anything the
    profile cannot answer is marked ``unclear`` instead of guessed.
    """
    text = requirement.lower()
    location = str(user_input.get("location", "")).lower()
    stage = str(user_input.get("stage", "")).lower()

    if "valencia" in text:
        if "valencia" in location:
            return "met", "The profile location is in the Valencia region."
        return "not_met", "The profile location is outside the Valencia region."

    if "spain" in text or "spanish" in text:
        if any(hint in location for hint in ("spain", "espana", "españa")):
            return "met", "The profile says the startup is based in Spain."
        return "not_met", "The profile location is not in Spain."

    if "eu member state" in text or "european union" in text:
        if any(hint in location for hint in _EU_HINTS):
            return "met", "The profile location is inside the EU."
        return "not_met", "The profile location does not appear to be in the EU."

    if "stage" in text or "pre-seed" in text or "seed" in text:
        if stage in {"idea", "pre-seed", "seed"}:
            return "met", f"The profile stage is '{stage}'."
        return "not_met", f"The profile stage is '{stage or 'unknown'}'."

    if "majority stake" in text:
        return "unclear", "The profile does not describe the cap table."

    if "trl" in text:
        return "unclear", "The profile does not state a technology readiness level."

    if "consortium" in text or "partners" in text:
        return "unclear", "The profile does not say whether the team has partners."

    if "turnover" in text or "revenue" in text:
        return "unclear", "The profile does not include revenue or turnover."

    if "two founders" in text or "team must" in text:
        return "unclear", "The profile does not include the number of founders."

    if "public funding" in text:
        return "unclear", "The profile does not list previous public funding."

    if "public-interest" in text:
        return "unclear", "The profile does not confirm the challenge category."

    return "unclear", "The profile does not provide enough information to decide."


# Step functions -------------------------------------------------------------


def extract_step(state: RunState) -> RunState:
    """Load mock opportunities and their raw requirements."""
    state.items = [
        Opportunity(
            id=source["id"],
            name=source["name"],
            organization=source["organization"],
            deadline=source["deadline"],
            amount=source["amount"],
            url=source["url"],
            last_verified=source["last_verified"],
            criteria=[
                Criterion(id=f"{source['id']}-c{index}", text=requirement)
                for index, requirement in enumerate(source["requirements"], start=1)
            ],
            required_documents=list(source["required_documents"]),
            included=True,
            is_mock=True,
        )
        for source in _mock_sources()
    ]
    logger.info("Extracted %s mock opportunities", len(state.items))
    return state


def matching_step(state: RunState) -> RunState:
    """Classify each requirement against the founder profile."""
    for opportunity in state.items:
        for criterion in opportunity.criteria:
            verdict, reason = _classify(criterion.text, state.user_input)
            criterion.verdict = verdict  # type: ignore[assignment]
            criterion.note = reason
            criterion.evidence = f'Mock source text: "{criterion.text}"'
            criterion.source_url = opportunity.url
    logger.info("Matched %s opportunities against the profile", len(state.items))
    return state


def checkpoint_1_step(state: RunState) -> RunState:
    """Stop for human review until decisions exist for this checkpoint."""
    if not state.decisions_for(CHECKPOINT_1):
        state.status = "waiting_for_human"
        logger.info("Run %s paused at %s", state.run_id, CHECKPOINT_1)
        return state

    state.status = "running"
    logger.info(
        "Run %s resumed with %s decision(s)",
        state.run_id,
        len(state.decisions_for(CHECKPOINT_1)),
    )
    return state


def draft_step(state: RunState) -> RunState:
    """Build the shortlist and its checklists from the reviewed items."""
    included = [item for item in state.items if item.included]
    counts = {"met": 0, "unclear": 0, "not_met": 0}
    for item in included:
        for criterion in item.criteria:
            counts[criterion.verdict] += 1

    state.output = {
        "title": "Funding Finder - shortlist",
        "generated_at": utc_now(),
        "summary": (
            f"{len(included)} of {len(state.items)} opportunities included "
            "after human review."
        ),
        "counts": counts,
        "shortlist": [item.model_dump(mode="json") for item in included],
        "excluded": [item.name for item in state.items if not item.included],
        "human_decisions": [
            decision.model_dump(mode="json") for decision in state.human_decisions
        ],
        "disclaimer": (
            "This report is a reading aid, not an eligibility decision. "
            "Check the official terms before applying."
        ),
    }
    logger.info("Drafted shortlist with %s opportunities", len(included))
    return state


_VERDICT_ICON = {"met": "✅", "unclear": "❓", "not_met": "❌"}
_VERDICT_LABEL = {
    "met": "Appears to be met",
    "unclear": "Unclear",
    "not_met": "Appears not to be met",
}


def _render_markdown(state: RunState) -> str:
    """Render the final report as Markdown."""
    output = state.output
    profile = state.user_input
    lines: list[str] = [
        "# Funding Finder - shortlist",
        "",
        f"Generated: {output.get('generated_at', '')}",
        "",
        "> **Demo data.** This run used synthetic opportunities. The report "
        "shows the agent's reading, not an eligibility decision.",
        "",
        "## Startup profile",
        "",
        f"- **Description:** {profile.get('description', '')}",
        f"- **Sector:** {profile.get('sector', '')}",
        f"- **Stage:** {profile.get('stage', '')}",
        f"- **Location:** {profile.get('location', '')}",
        f"- **Budget:** {profile.get('budget', '')}",
        "",
        f"## Summary",
        "",
        f"{output.get('summary', '')}",
        "",
        (
            f"Criteria: {output.get('counts', {}).get('met', 0)} appear met, "
            f"{output.get('counts', {}).get('unclear', 0)} unclear, "
            f"{output.get('counts', {}).get('not_met', 0)} appear not met."
        ),
        "",
        "## Opportunities",
        "",
    ]

    for item in output.get("shortlist", []):
        lines.extend(
            [
                f"### {item.get('name', '')}",
                "",
                f"- **Organisation:** {item.get('organization', '')}",
                f"- **Deadline:** {item.get('deadline', 'not stated')}",
                f"- **Amount:** {item.get('amount', 'not stated')}",
                f"- **Last verified:** {item.get('last_verified', 'not stated')}",
                f"- **Source:** {item.get('url') or 'mock source (no URL)'}",
                "",
                "**Criteria**",
                "",
            ]
        )
        for criterion in item.get("criteria", []):
            icon = _VERDICT_ICON.get(criterion.get("verdict", "unclear"), "❓")
            label = _VERDICT_LABEL.get(criterion.get("verdict", "unclear"), "Unclear")
            lines.append(f"- {icon} **{label}:** {criterion.get('text', '')}")
            if criterion.get("evidence"):
                lines.append(f"  - Evidence: {criterion['evidence']}")
            if criterion.get("note"):
                lines.append(f"  - Reading: {criterion['note']}")
        lines.extend(["", "**Required documents**", ""])
        for document in item.get("required_documents", []):
            lines.append(f"- [ ] {document}")
        lines.append("")

    if output.get("excluded"):
        lines.extend(
            [
                "## Excluded by the founder",
                "",
                *[f"- {name}" for name in output["excluded"]],
                "",
            ]
        )

    decisions = output.get("human_decisions", [])
    if decisions:
        lines.extend(["## Human decisions", "", "| Action | Item | Rationale |", "|---|---|---|"])
        for decision in decisions:
            lines.append(
                f"| {decision.get('action', '')} | "
                f"{decision.get('item_id') or decision.get('criterion_id') or '-'} | "
                f"{decision.get('rationale') or '-'} |"
            )
        lines.append("")

    lines.extend(["---", "", output.get("disclaimer", ""), ""])
    return "\n".join(lines)


def export_step(state: RunState) -> RunState:
    """Render Markdown and write it next to the run-state JSON."""
    markdown = _render_markdown(state)
    state.output["markdown"] = markdown

    json_path = state.save()
    markdown_path = json_path.with_suffix(".md")
    markdown_path.write_text(markdown, encoding="utf-8")
    state.output["markdown_path"] = str(markdown_path)
    state.save()
    logger.info("Exported report to %s", markdown_path)
    return state


STEP_FUNCTIONS: dict[str, Callable[[RunState], RunState]] = {
    "extract": extract_step,
    "matching": matching_step,
    CHECKPOINT_1: checkpoint_1_step,
    "draft": draft_step,
    "export": export_step,
}


# Runner ---------------------------------------------------------------------


def new_run(user_input: dict[str, Any]) -> RunState:
    """Create a fresh run from the founder profile."""
    return RunState(user_input=user_input, step=STEP_ORDER[0], status="running")


def next_step(step: str) -> str | None:
    """Return the step after ``step``, or ``None`` at the end of the pipeline."""
    index = STEP_ORDER.index(step)
    return STEP_ORDER[index + 1] if index + 1 < len(STEP_ORDER) else None


def run(state: RunState) -> RunState:
    """Execute steps until the pipeline pauses, finishes or fails.

    The state is written to ``data/runs/<run_id>.json`` after every step.  On an
    exception the run stops with ``status = "error"`` and the message is kept in
    ``state.errors``; the UI can set ``status = "running"`` again to retry from
    the same step.
    """
    if state.status != "running":
        return state

    iterations = 0
    while state.status == "running":
        iterations += 1
        if iterations > MAX_STEPS_PER_RUN:
            state.status = "error"
            state.errors.append(
                f"Stopped after {MAX_STEPS_PER_RUN} steps: possible loop in pipeline."
            )
            state.save()
            break

        step = state.step
        if step is None:
            state.status = "done"
            state.save()
            break
        if step not in STEP_FUNCTIONS:
            state.status = "error"
            state.errors.append(f"Unknown step: {step!r}")
            state.save()
            break

        try:
            state = STEP_FUNCTIONS[step](state)
        except Exception as exc:  # noqa: BLE001 - the UI needs the message
            logger.exception("Step %s failed", step)
            state.status = "error"
            state.errors.append(f"{step}: {exc}")
            state.save()
            break

        if state.status == "running":
            state.step = next_step(step)
            if state.step is None:
                state.status = "done"
        state.save()

    return state


def submit_human_decisions(
    state: RunState, decisions: list[HumanDecision]
) -> RunState:
    """Attach the founder's decisions and continue the run."""
    state.add_decisions(decisions)
    state.status = "running"
    return run(state)
