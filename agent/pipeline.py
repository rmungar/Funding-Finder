"""Pipeline runner and step functions for Funding Finder.

By default ``extract`` reads real opportunities from the canonical DuckDB mart
(BDNS, EU grants and the French aids database).  Demo mode swaps in synthetic
opportunities so the full flow (input -> matching -> human checkpoint -> report)
can be shown without a database.  Matching is still rule-based; no model is
connected yet.

Adding a step
-------------
1. Write ``def my_step(state: RunState) -> RunState``.
2. Register it in ``STEP_FUNCTIONS``.
3. Insert its name in ``STEP_ORDER``.

The runner saves the state after every step, which gives pause/resume, run logs
and demo mode almost for free.
"""

from __future__ import annotations

import html
import logging
import re
import unicodedata
from typing import Any, Callable

from src.funding_finder import config
from src.funding_finder.models import OpportunityRecord
from src.funding_finder.storage.repository import (
    OpportunityRepository,
    RepositoryError,
)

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

REAL_NOTICE = (
    "Real data from BDNS (Spain), EU Funding & Tenders (grants only) and the "
    "French aids database. Dates and texts come from the sources; always open "
    "the official call before applying. Document extraction (PDFs, bases "
    "reguladoras) is not part of this phase."
)

REAL_DATA_HELP = (
    "No hay datos canónicos disponibles. Ejecuta `python run_weekly.py` para "
    "cargar las fuentes reales o activa el modo demo en el formulario."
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


def _norm_text(value: Any) -> str:
    text = unicodedata.normalize("NFKD", str(value or ""))
    return text.encode("ascii", "ignore").decode().lower().strip()


_SPAIN_LOCATION_HINTS = (
    "spain", "espana", "valencia", "madrid", "barcelona", "sevilla", "bilbao",
    "malaga", "zaragoza", "galicia", "andalucia", "cataluna", "pais vasco",
)
_FRANCE_LOCATION_HINTS = (
    "france", "francia", "paris", "lyon", "marseille", "toulouse", "bordeaux",
    "lille", "nantes", "bretagne", "normandie", "occitanie",
)
_EU_LOCATION_HINTS = tuple(_EU_HINTS) + ("spain", "espana", "france", "francia")

# Only match phrases that actually state an EU-wide eligibility rule.  A bare
# "europe" substring used to match "définition européenne" and wrongly mark a
# French aid as met for every EU profile.
_EU_REQUIREMENT_RE = re.compile(
    r"\b(eu|ue)\b"
    r"|\beuropean union\b|\bunion europea\b|\bunion europeenne\b"
    r"|\beu member\b|\bmember state\b"
    r"|\beuropean economic area\b|\bespace economique europeen\b"
    r"|\beuropa\b"
)


def _classify(requirement: str, user_input: dict[str, Any]) -> tuple[str, str]:
    """Return ``(verdict, reason)`` for a requirement.

    The rules only use what the profile actually says.  Anything the profile
    cannot answer is marked ``unclear`` instead of guessed; Spanish and French
    source texts are supported through accent-insensitive matching.
    """
    text = _norm_text(requirement)
    location = _norm_text(user_input.get("location", ""))
    stage = _norm_text(user_input.get("stage", ""))
    sector = _norm_text(user_input.get("sector", ""))

    if "valencia" in text:
        if "valencia" in location:
            return "met", "The profile location is in the Valencia region."
        return "not_met", "The profile location is outside the Valencia region."

    if any(marker in text for marker in (
        "espana", "spain", "spanish", "espanol", "espanola",
        "territorio nacional", "territorio espanol", "ambito nacional",
    )):
        if any(hint in location for hint in _SPAIN_LOCATION_HINTS):
            return "met", "The profile says the startup is based in Spain."
        return "not_met", "The profile location is not in Spain."

    if any(marker in text for marker in (
        "francia", "france", "francais", "francaise", "territoire national",
        "territoire francais",
    )):
        if any(hint in location for hint in _FRANCE_LOCATION_HINTS):
            return "met", "The profile says the startup is based in France."
        return "not_met", "The profile location is not in France."

    if _EU_REQUIREMENT_RE.search(text):
        if any(hint in location for hint in _EU_LOCATION_HINTS):
            return "met", "The profile location is inside the EU."
        return "not_met", "The profile location does not appear to be in the EU."

    if "stage" in text or "pre-seed" in text or "seed" in text:
        if stage in {"idea", "pre-seed", "seed"}:
            return "met", f"The profile stage is '{stage}'."
        return "not_met", f"The profile stage is '{stage or 'unknown'}'."

    if text.startswith("sectores elegibles"):
        terms = [
            token for token in re.findall(r"[a-z0-9][a-z0-9-]{2,}", sector)
            if token not in {"other", "otro", "otra"}
        ]
        if any(re.search(rf"\b{re.escape(term)}\b", text) for term in terms):
            return "met", "The profile sector appears in the eligible sectors."
        return "unclear", "The profile does not confirm that its sector is eligible."

    if "beneficiarios" in text or "beneficiar" in text:
        return "unclear", "The profile does not state its legal form or size."

    if "majority stake" in text:
        return "unclear", "The profile does not describe the cap table."

    if "trl" in text:
        return "unclear", "The profile does not state a technology readiness level."

    if "consortium" in text or "partners" in text or "partenaires" in text:
        return "unclear", "The profile does not say whether the team has partners."

    if "turnover" in text or "revenue" in text or "facturacion" in text:
        return "unclear", "The profile does not include revenue or turnover."

    if "two founders" in text or "team must" in text:
        return "unclear", "The profile does not include the number of founders."

    if "public funding" in text or "financiacion publica" in text:
        return "unclear", "The profile does not list previous public funding."

    if "public-interest" in text:
        return "unclear", "The profile does not confirm the challenge category."

    if "no pueden" in text or "no sont pas eligibles" in text or "exclu" in text:
        return "unclear", "The profile does not confirm the exclusion criteria."

    return "unclear", "The profile does not provide enough information to decide."


# Real data helpers ----------------------------------------------------------


def _strip_html(value: Any) -> str:
    text = html.unescape(re.sub(r"<[^>]+>", " ", str(value or "")))
    return re.sub(r"\s+", " ", text).strip()


def _split_fragments(value: Any, max_items: int = 6) -> list[str]:
    """Split a source text into short requirement fragments."""
    text = _strip_html(value)
    if not text:
        return []
    parts = re.split(r"(?:\r?\n|;|•|\u2022)", text)
    out: list[str] = []
    for part in parts:
        part = part.strip(" -–—\t")
        if len(part) < 15:
            continue
        out.append(part)
        if len(out) >= max_items:
            break
    return out


_ELIGIBILITY_HINTS = (
    "eligib", "applicant", "who can apply", "must be", "participat",
    "beneficiar", "requisit", "condición", "condition", "éligib", "peuvent",
)


def _sentence_candidates(value: Any, max_items: int = 4) -> list[str]:
    """Pick eligibility-looking sentences from an HTML description."""
    clean = _strip_html(value)
    if not clean:
        return []
    sentences = [part.strip() for part in re.split(r"(?<=[.!?])\s+", clean)]
    picked = [
        sentence for sentence in sentences
        if any(hint in sentence.lower() for hint in _ELIGIBILITY_HINTS)
    ]
    if not picked:
        picked = [sentence for sentence in sentences if len(sentence) > 40][:2]
    return picked[:max_items]


def _criteria_for_record(record: OpportunityRecord) -> list[tuple[str, Any]]:
    """Build readable criteria from the structured source fields.

    This is deliberately conservative: phase A+B has no PDF parsing, so the
    criteria are the source's own beneficiary/sector/condition text, not an
    invented checklist.
    """
    raw = record.raw or {}
    items: list[tuple[str, Any]] = []

    if record.source == "bdns":
        if record.beneficiaries:
            items.append((
                "Beneficiarios elegibles: " + "; ".join(record.beneficiaries[:8]),
                record.beneficiaries,
            ))
        if record.sectors:
            items.append((
                "Sectores elegibles: " + "; ".join(record.sectors[:8]),
                record.sectors,
            ))
        if raw.get("finalidad"):
            items.append((
                "Finalidad: " + _strip_html(raw["finalidad"])[:400],
                raw["finalidad"],
            ))
        if raw.get("bases_reguladoras"):
            items.append((
                "Bases reguladoras: " + _strip_html(raw["bases_reguladoras"])[:400],
                raw["bases_reguladoras"],
            ))
    elif record.source == "fr":
        for label, key in (
            ("Beneficiarios", "aid_benef"),
            ("Condiciones", "aid_conditions"),
            ("Operaciones elegibles", "aid_operations_el"),
        ):
            for fragment in _split_fragments(raw.get(key), max_items=3):
                items.append((f"{label}: {fragment[:400]}", fragment))
        if record.beneficiaries:
            items.append((
                "Perfiles: " + "; ".join(record.beneficiaries[:8]),
                record.beneficiaries,
            ))
    else:  # EU
        for fragment in _sentence_candidates(record.description, max_items=4):
            items.append((f"Elegibilidad: {fragment[:500]}", fragment))
        if record.summary:
            items.append((
                "Resumen: " + _strip_html(record.summary)[:400],
                record.summary,
            ))

    if not items:
        items.append((
            "Consulta las bases oficiales para verificar los requisitos.",
            None,
        ))
    return items[:8]


def _record_to_opportunity(record: OpportunityRecord) -> Opportunity:
    criteria = [
        Criterion(
            id=f"{record.opportunity_id}-c{index}",
            text=text,
            evidence=(_strip_html(evidence)[:500] if evidence else None),
            source_url=record.url,
        )
        for index, (text, evidence) in enumerate(
            _criteria_for_record(record), start=1
        )
    ]
    if record.is_permanent:
        deadline = "Permanente (sin plazo)"
    else:
        deadline = record.deadline.isoformat() if record.deadline else None
    last_verified = (
        record.last_seen_at.date().isoformat() if record.last_seen_at else None
    )
    return Opportunity(
        id=record.opportunity_id,
        name=record.title,
        organization=record.organization,
        deadline=deadline,
        amount=record.amount_text,
        url=record.url,
        last_verified=last_verified,
        criteria=criteria,
        required_documents=list(record.documents),
        included=True,
        is_mock=False,
        source=record.source,
        country=record.country,
        status=record.status,
        is_permanent=record.is_permanent,
        last_seen_at=record.last_seen_at.isoformat() if record.last_seen_at else None,
    )


def data_notice(state: RunState) -> str:
    """Return the notice that matches the data mode of the run."""
    return MOCK_NOTICE if state.user_input.get("data_mode") == "demo" else REAL_NOTICE


# Step functions -------------------------------------------------------------


def extract_step(state: RunState) -> RunState:
    """Load real opportunities from DuckDB, or the synthetic demo set."""
    demo = bool(state.user_input.get("demo_mode", config.demo_mode_default()))
    if demo:
        state.user_input["data_mode"] = "demo"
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
                source="demo",
                country="demo",
                status="open",
            )
            for source in _mock_sources()
        ]
        logger.info("Extracted %s mock opportunities", len(state.items))
        return state

    repository = OpportunityRepository()
    if not repository.available():
        raise RepositoryError(REAL_DATA_HELP)
    records = repository.search(
        state.user_input,
        limit=config.agent_result_limit(),
    )
    if not records:
        raise RepositoryError(
            "No hay convocatorias abiertas que encajen con el perfil. "
            "Prueba a ampliar la ubicación o ejecuta de nuevo la ingesta."
        )
    state.user_input["data_mode"] = "real"
    state.items = [_record_to_opportunity(record) for record in records]
    logger.info(
        "Extracted %s real opportunities from %s",
        len(state.items),
        config.funding_db_path(),
    )
    return state


def matching_step(state: RunState) -> RunState:
    """Classify each requirement against the founder profile."""
    for opportunity in state.items:
        for criterion in opportunity.criteria:
            verdict, reason = _classify(criterion.text, state.user_input)
            criterion.verdict = verdict  # type: ignore[assignment]
            criterion.note = reason
            criterion.evidence = criterion.evidence or f'Source text: "{criterion.text}"'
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

    data_mode = state.user_input.get("data_mode", "demo")
    state.output = {
        "title": "Funding Finder - shortlist",
        "generated_at": utc_now(),
        "data_mode": data_mode,
        "data_notice": data_notice(state),
        "summary": (
            f"{len(included)} of {len(state.items)} opportunities included "
            f"after human review ({data_mode} data)."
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
        f"> **Data notice.** {output.get('data_notice', REAL_NOTICE)}",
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
                f"- **Deadline:** {item.get('deadline') or 'not stated'}",
                f"- **Amount:** {item.get('amount') or 'not stated'}",
                f"- **Last verified:** {item.get('last_verified') or 'not stated'}",
                (
                    f"- **Data source:** {item.get('source', 'unknown')} · "
                    f"{item.get('country', '')} · {item.get('status', '')}"
                ),
                f"- **Source:** {item.get('url') or 'no URL in the source'}",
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
        documents = item.get("required_documents", [])
        if documents:
            for document in documents:
                lines.append(f"- [ ] {document}")
        else:
            lines.append(
                "- Not extracted yet: phase C will parse the PDFs and bases "
                "reguladoras. Check the official call for the document list."
            )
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
