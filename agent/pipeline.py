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
    "retrieve",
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

RAG_NOTICE = (
    "**Real data.** Opportunities were retrieved from the Funding Finder index "
    "built from the published dataset. Eligibility comes from comparing the "
    "extracted requirements with the profile; confirm every verdict in the "
    "official call before applying."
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


def retrieve_step(state: RunState) -> RunState:
    """Populate real opportunities from the RAG index when it is enabled.

    ``RAG_AGENT_ENABLED=0`` (the default) leaves the walking skeleton untouched.
    Any failure is non-fatal: the run falls back to mock data and the reason is
    kept in ``state.rag_error``.
    """
    from src.rag import config as rag_config

    if not rag_config.agent_enabled():
        state.rag_status = "disabled"
        return state

    from src.rag.service import RagService

    from .rag_bridge import answer_for_profile, build_opportunities

    try:
        limit = rag_config.agent_result_limit()
        # One service for both calls: the embedding model and the BM25 index
        # are loaded once per run instead of once per helper.
        service = RagService()
        stats = service.stats()
        warnings = list(stats.get("warnings") or [])
        state.index_warnings = warnings
        if stats.get("error") or not stats.get("chunks"):
            state.index_status = "error"
        elif stats.get("index_stale"):
            state.index_status = "stale"
        else:
            state.index_status = "ok"
        if not service.available():
            raise RuntimeError(
                "The RAG index is empty or unreadable. Run "
                "`python -m src.rag.cli ingest` or check `doctor`."
            )

        state.items = build_opportunities(
            state.user_input,
            limit=limit,
            service=service,
            llm_model=rag_config.extraction_model() or None,
            usage=state.usage,
            include_direct_awards=state.include_direct_awards,
            excluded_direct_awards=state.excluded_direct_awards,
        )
        state.relaxed_filters = (
            list(state.items[0].relaxed_filters) if state.items else []
        )
        state.data_mode = "rag"
        state.rag_status = "ok"
        state.extraction_status = _extraction_status(state.items)
        state.extraction_error = next(
            (
                item.extraction_error
                for item in state.items
                if item.extraction_error
            ),
            None,
        )
        if rag_config.agent_generate_answer():
            try:
                state.rag_answer = answer_for_profile(
                    state.user_input, limit=limit, service=service
                )
            except Exception as exc:  # noqa: BLE001 - shortlist still useful
                state.rag_error = f"answer: {exc}"
                logger.warning("RAG answer failed: %s", exc)
        else:
            # The per-opportunity checklist already carries the extracted
            # requirements; skipping the extra answer saves one chat call and
            # one query embedding per run.
            logger.info("RAG answer disabled by RAG_AGENT_GENERATE_ANSWER=0")
    except Exception as exc:  # noqa: BLE001 - fall back to the skeleton
        state.items = []
        state.data_mode = "none" if state.strict_rag else "mock"
        state.rag_status = "error"
        state.rag_error = str(exc)
        state.extraction_status = "error"
        state.extraction_error = str(exc)
        if state.strict_rag:
            state.status = "error"
            state.errors.append(
                f"strict-rag: {exc} (no se usó el fallback mock)"
            )
            logger.error("RAG retrieval failed in strict mode: %s", exc)
            return state
        logger.warning("RAG retrieval failed; using mock data: %s", exc)
    return state


def _extraction_status(items: list[Opportunity]) -> str:
    """Summarise per-opportunity extraction results for the run state."""
    statuses = {item.extraction_status for item in items}
    if "ok" in statuses:
        return "ok"
    if "fallback" in statuses:
        return "fallback"
    if "error" in statuses:
        return "error"
    return "disabled"



def extract_step(state: RunState) -> RunState:
    """Load mock opportunities and their raw requirements."""
    if state.items:
        logger.info(
            "Keeping %s opportunities loaded by the RAG step", len(state.items)
        )
        return state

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
    if state.data_mode == "rag":
        from src.rag import config as rag_config

        from .extraction import ExtractedCriterion, ExtractedRequirements
        from .matching import match_many

        try:
            requirements_by_id = {
                opportunity.id: ExtractedRequirements(
                    criteria=[
                        ExtractedCriterion(
                            id=criterion.id,
                            text=criterion.text,
                            category=criterion.category or "other",
                            required=True,
                            evidence=criterion.evidence,
                            source_url=criterion.source_url,
                        )
                        for criterion in opportunity.criteria
                    ],
                    required_documents=list(opportunity.required_documents),
                    deadline=opportunity.deadline,
                    amount=opportunity.amount,
                    source_url=opportunity.url,
                )
                for opportunity in state.items
            }
            matches_by_id = match_many(
                state.user_input,
                requirements_by_id,
                llm_model=rag_config.matching_model() or None,
                usage=state.usage,
                batch=rag_config.agent_batch_matching(),
            )
            for opportunity in state.items:
                matches = matches_by_id.get(opportunity.id, [])
                by_id = {match.criterion_id: match for match in matches}
                for criterion in opportunity.criteria:
                    match = by_id.get(criterion.id)
                    if match is None:
                        criterion.verdict = "unclear"
                        criterion.note = (
                            "No se pudo comparar el criterio con el perfil."
                        )
                        continue
                    # Never allow a "met" without textual evidence.
                    if match.verdict == "met" and not (
                        match.evidence or criterion.evidence
                    ):
                        criterion.verdict = "unclear"
                        criterion.note = (
                            "El matching sugería 'met' pero no hay evidencia "
                            "textual; a confirmar con las bases."
                        )
                        continue
                    criterion.verdict = match.verdict
                    criterion.note = match.reason
                    criterion.evidence = match.evidence or criterion.evidence
                    criterion.source_url = (
                        criterion.source_url or opportunity.url
                    )
            state.matching_status = "ok"
        except Exception as exc:  # noqa: BLE001 - keep the report usable
            state.matching_status = "error"
            state.matching_error = str(exc)
            logger.warning("RAG matching failed: %s", exc)
            for opportunity in state.items:
                for criterion in opportunity.criteria:
                    criterion.verdict = "unclear"
                    criterion.note = (
                        "El matching falló; requiere revisión humana de las "
                        "bases oficiales."
                    )
        logger.info(
            "Matched %s RAG opportunities against the profile",
            len(state.items),
        )
        return state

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
    if not state.items:
        # Nothing survived retrieval/filtering (for example, every result was a
        # direct award).  Continue so the report can explain the empty shortlist
        # instead of waiting for decisions that can never exist.
        state.status = "running"
        logger.info("Run %s has no opportunities; skipping the checkpoint", state.run_id)
        return state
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
    insufficient = [
        item for item in state.items if not item.included and item.exclusion_reason
    ]
    counts = {"met": 0, "unclear": 0, "not_met": 0}
    for item in included:
        for criterion in item.criteria:
            counts[criterion.verdict] += 1

    state.output = {
        "title": "Funding Finder - shortlist",
        "generated_at": utc_now(),
        "summary": (
            f"{len(included)} de {len(state.items)} incluidas; "
            f"{len(insufficient)} excluidas por requisitos insuficientes."
        ),
        "counts": counts,
        "shortlist": [item.model_dump(mode="json") for item in included],
        "excluded": [item.name for item in state.items if not item.included],
        "excluded_details": [
            {
                "id": item.id,
                "name": item.name,
                "reason": item.exclusion_reason,
            }
            for item in state.items
            if not item.included
        ],
        "excluded_direct_awards": list(state.excluded_direct_awards),
        "relaxed_filters": list(state.relaxed_filters),
        "low_confidence": any(item.low_confidence for item in state.items),
        "human_decisions": [
            decision.model_dump(mode="json") for decision in state.human_decisions
        ],
        "disclaimer": (
            "This report is a reading aid, not an eligibility decision. "
            "Check the official terms before applying."
        ),
    }
    state.output["data_mode"] = state.data_mode
    state.output["rag_status"] = state.rag_status
    state.output["extraction_status"] = state.extraction_status
    state.output["matching_status"] = state.matching_status
    state.output["index_status"] = state.index_status
    if state.index_warnings:
        state.output["index_warnings"] = list(state.index_warnings)
    if state.usage.calls:
        state.output["usage"] = state.usage.model_dump(mode="json")
    if state.data_mode == "rag":
        state.output["rag_answer"] = state.rag_answer
        state.output["disclaimer"] = (
            "This report was built from the public Funding Finder index. "
            "Eligibility verdicts compare extracted requirements with the "
            "profile; they are a reading aid, not an eligibility decision. "
            "Confirm them in the official call before applying."
        )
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
    if output.get("data_mode") == "rag":
        notice = f"> {RAG_NOTICE}"
    else:
        notice = (
            "> **Demo data.** This run used synthetic opportunities. The report "
            "shows the agent's reading, not an eligibility decision."
        )
    lines: list[str] = [
        "# Funding Finder - shortlist",
        "",
        f"Generated: {output.get('generated_at', '')}",
        "",
        notice,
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
    ]

    if output.get("data_mode") == "rag":
        lines.extend(
            [
                "## Data quality",
                "",
                f"- **RAG:** {output.get('rag_status', 'unknown')}",
                f"- **Extraction:** {output.get('extraction_status', 'unknown')}",
                f"- **Matching:** {output.get('matching_status', 'unknown')}",
                f"- **Index:** {output.get('index_status', 'unknown')}",
                (
                    "- **Concesiones directas excluidas:** "
                    f"{len(output.get('excluded_direct_awards', []))}"
                ),
                "",
            ]
        )
        for warning in output.get("index_warnings", []):
            lines.append(f"> Index warning: {warning}")
        if output.get("index_warnings"):
            lines.append("")
        if "sectores/beneficiarios" in output.get("relaxed_filters", []):
            lines.append(
                "> Sin coincidencias exactas de sector; se muestran las más cercanas."
            )
            lines.append("")

    if output.get("rag_answer"):
        lines.extend(["## Respuesta RAG", "", output["rag_answer"], ""])

    lines.extend(["## Opportunities", ""])

    for item in output.get("shortlist", []):
        lines.extend(
            [
                f"### {item.get('name', '')}",
                "",
                f"- **Organisation:** {item.get('organization') or 'not stated'}",
                f"- **Deadline:** {item.get('deadline') or 'not stated'}",
                f"- **Amount:** {item.get('amount') or 'not stated'}",
                f"- **Last verified:** {item.get('last_verified') or 'not stated'}",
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

    if output.get("excluded_details"):
        lines.extend(
            [
                "## Excluidas de la shortlist",
                "",
                *[
                    f"- {item.get('name')}: {item.get('reason') or 'sin motivo indicado'}"
                    for item in output["excluded_details"]
                ],
                "",
            ]
        )
    elif output.get("excluded"):
        lines.extend(
            [
                "## Excluidos por el fundador",
                "",
                *[f"- {name}" for name in output["excluded"]],
                "",
            ]
        )

    if output.get("excluded_direct_awards"):
        lines.extend(
            [
                "## Excluidas por concesión directa",
                "",
                (
                    "Estas convocatorias son subvenciones nominativas o "
                    "concesiones directas a un beneficiario concreto, no "
                    "convocatorias abiertas:"
                ),
                "",
                *[
                    f"- {item.get('title')} ({item.get('id')}): "
                    f"{item.get('reason')}"
                    for item in output["excluded_direct_awards"]
                ],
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
    "retrieve": retrieve_step,
    "extract": extract_step,
    "matching": matching_step,
    CHECKPOINT_1: checkpoint_1_step,
    "draft": draft_step,
    "export": export_step,
}


# Runner ---------------------------------------------------------------------


def new_run(
    user_input: dict[str, Any],
    *,
    strict_rag: bool = False,
    include_direct_awards: bool | None = None,
) -> RunState:
    """Create a fresh run from the founder profile."""
    return RunState(
        user_input=user_input,
        step=STEP_ORDER[0],
        status="running",
        strict_rag=strict_rag,
        include_direct_awards=include_direct_awards,
    )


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
