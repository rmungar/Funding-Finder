"""Rendering and review helpers for the agent UI.

Pure functions: no Gradio, no network. ``app.py`` wires them to widgets and to
``agent.pipeline``; the tests in ``tests/test_agent_view.py`` exercise them
directly.
"""

from __future__ import annotations

import html
from typing import Any

from agent.state import HumanDecision, Opportunity, RunState

CHECKPOINT = "checkpoint_1"
ACTIONS = (("Accept", "accept"), ("Edit", "edit"), ("Reject", "reject"))

_ICON = {"met": "✅", "unclear": "❓", "not_met": "❌"}
_LABEL = {
    "met": "Appears to be met",
    "unclear": "Unclear",
    "not_met": "Appears not to be met",
}

_CARD = (
    "border:1px solid var(--border-color-primary, #c5d7f0);"
    "border-radius:16px;padding:18px 20px;margin:0 0 14px;"
    "background:var(--background-fill-secondary, #eaf2ff);"
)
_CHIP = (
    "display:inline-block;background:var(--background-fill-primary, #f4f8ff);"
    "color:var(--body-text-color-subdued, #5d7493);"
    "border:1px solid var(--border-color-primary, #c5d7f0);"
    "padding:5px 10px;font-size:.8rem;margin:0 6px 6px 0;"
)


def clean(value: Any) -> str:
    """Collapse whitespace and escape untrusted text for HTML."""
    return html.escape(" ".join(str(value or "").split()), quote=True)


def notice(text: str) -> str:
    return (
        '<div style="border:1px solid var(--border-color-primary, #c5d7f0);'
        "border-radius:14px;padding:16px 18px;"
        'background:var(--background-fill-secondary, #eaf2ff);'
        'color:var(--body-text-color-subdued, #5d7493);font-size:.95rem;">'
        f"{clean(text)}</div>"
    )


def loading(text: str) -> str:
    return (
        '<div style="border:1px solid var(--color-accent, #2563eb);'
        "border-radius:14px;padding:16px 18px;"
        'background:var(--color-accent-soft, #dbeafe);'
        'color:var(--color-accent, #1d4ed8);font-size:.95rem;">'
        f"{clean(text)}</div>"
    )


# Profile --------------------------------------------------------------------

# Dropdown keys -> the Spanish terms ``src/rag/filters.py`` turns into exact
# metadata filters.  "any" maps to nothing.
COUNTRY_TERMS = {"ES": "España", "FR": "Francia", "EU": "Unión Europea"}

SECTOR_TERMS = {
    "ia": "inteligencia artificial",
    "digital": "digitalización",
    "agricultura": "agricultura",
    "cultura": "cultura",
    "salud": "salud",
    "educacion": "educación",
    "construccion": "construcción",
    "hosteleria": "hostelería",
    "comercio": "comercio",
    "transporte": "transporte",
    "energia": "energía",
    "industria": "industria",
    "empleo": "empleo",
    "investigacion": "investigación",
    "medio_ambiente": "medio ambiente",
    "deporte": "deporte",
    "audiovisual": "audiovisual",
}

BENEFICIARY_TERMS = {
    "pyme": "pyme",
    "persona_fisica": "autónomo",
    "gran_empresa": "gran empresa",
    "asociacion": "asociación",
    "administracion_local": "administración local",
    "artesania": "artesanía",
    "economia_social": "economía social",
}

TYPE_TERMS = {
    "grant": "subvención",
    "loan": "préstamo",
    "guarantee": "garantía",
    "equity": "capital",
    "tax_relief": "incentivo fiscal",
}


def parse_profile(
    description: str,
    country: str,
    sector: str,
    beneficiary: str,
    funding_type: str,
    stage: str,
    budget: str,
) -> dict[str, str]:
    """Build the profile dict the retrieval and matching rules read."""
    values = {
        "description": description,
        "location": COUNTRY_TERMS.get(country, ""),
        "sector": SECTOR_TERMS.get(sector, ""),
        "beneficiary": BENEFICIARY_TERMS.get(beneficiary, ""),
        "type": TYPE_TERMS.get(funding_type, ""),
        "stage": "" if stage in (None, "", "any") else stage,
        "budget": budget,
    }
    return {key: str(value).strip() for key, value in values.items() if str(value or "").strip()}


# Review state ---------------------------------------------------------------


def label(opportunity: Opportunity) -> str:
    return f"{opportunity.name} [{opportunity.id}]"


def choices(state: RunState | None) -> list[str]:
    return [label(item) for item in (state.items if state else [])]


def item_id(selected: str | None, state: RunState | None) -> str | None:
    """Map a dropdown label back to its opportunity id (``name [id]``)."""
    if not selected:
        return None
    tail = str(selected).rpartition("[")[2]
    if not tail.endswith("]") or not state:
        return None
    value = tail[:-1]
    return value if any(item.id == value for item in state.items) else None


def record(
    decisions: dict[str, dict[str, str]],
    state: RunState | None,
    selected: str | None,
    action: str | None,
    rationale: str | None,
) -> dict[str, dict[str, str]]:
    """Store one founder decision without resuming the pipeline."""
    chosen = item_id(selected, state)
    if not chosen or action not in {value for _, value in ACTIONS}:
        return decisions
    updated = dict(decisions)
    updated[chosen] = {
        "action": action,
        "rationale": str(rationale or "").strip(),
    }
    return updated


def missing(state: RunState | None, decisions: dict[str, dict[str, str]]) -> list[str]:
    return [
        item.name
        for item in (state.items if state else [])
        if item.id not in decisions
    ]


def progress(state: RunState | None, decisions: dict[str, dict[str, str]]) -> str:
    if state is None:
        return "No run yet."
    if state.status == "error":
        detail = "; ".join(state.errors) or state.rag_error or "unknown error"
        return f"**Run failed:** {detail}"
    total = len(state.items)
    reviewed = sum(1 for item in state.items if item.id in decisions)
    text = f"**{reviewed}/{total}** opportunities reviewed."
    if state.status == "done":
        text += " Report generated."
    return text


def decisions(
    state: RunState, decisions: dict[str, dict[str, str]]
) -> list[HumanDecision]:
    """Turn the review dict into the records ``agent.pipeline`` expects."""
    out: list[HumanDecision] = []
    for item in state.items:
        chosen = decisions.get(item.id)
        if not chosen:
            continue
        out.append(
            HumanDecision(
                checkpoint=CHECKPOINT,
                item_id=item.id,
                action=chosen["action"],
                rationale=chosen.get("rationale") or None,
            )
        )
    return out


# Rendering ------------------------------------------------------------------


def _chip(text: str) -> str:
    return f'<span style="{_CHIP}">{text}</span>'


def _card(item: Opportunity) -> str:
    chips = []
    if item.organization:
        chips.append(_chip(f"Organisation: {clean(item.organization)}"))
    if item.deadline:
        chips.append(_chip(f"Deadline: {clean(item.deadline)}"))
    if item.amount:
        chips.append(_chip(f"Amount: {clean(item.amount)}"))

    if not item.included:
        status = (
            '<span style="background:var(--color-error-soft, #fee2e2);'
            'color:var(--color-error, #991b1b);border-radius:999px;padding:4px 10px;'
            'font-size:.75rem;font-weight:600;">Excluded</span>'
        )
    else:
        status = ""

    source = ""
    if (item.url or "").startswith(("http://", "https://")):
        source = (
            f'<a href="{html.escape(item.url, quote=True)}" target="_blank" '
            'rel="noopener noreferrer">Official call</a>'
        )

    rows = []
    for criterion in item.criteria:
        evidence = (
            f'<div style="color:var(--body-text-color-subdued, #5d7493);'
            f'font-size:.85rem;">Evidence: {clean(criterion.evidence)}</div>'
            if criterion.evidence
            else ""
        )
        note = (
            f'<div style="color:var(--body-text-color-subdued, #5d7493);'
            f'font-size:.85rem;">Reading: {clean(criterion.note)}</div>'
            if criterion.note
            else ""
        )
        rows.append(
            '<li style="margin:0 0 8px;">'
            f'<strong>{_ICON.get(criterion.verdict, "❓")} '
            f'{_LABEL.get(criterion.verdict, "Unclear")}:</strong> '
            f"{clean(criterion.text)}{evidence}{note}</li>"
        )

    documents = "".join(
        f'<li style="list-style:none;">☐ {clean(document)}</li>'
        for document in item.required_documents
    )

    excluded = (
        f'<p style="margin:6px 0;color:var(--color-error, #991b1b);font-size:.9rem;">'
        f"{clean(item.exclusion_reason)}</p>"
        if item.exclusion_reason
        else ""
    )
    documents_block = (
        f'<div style="font-size:.9rem;margin-top:12px;"><strong>Documents</strong>'
        f"<ul style=\"margin:6px 0;padding:0;\">{documents}</ul></div>"
        if documents
        else ""
    )

    return (
        f'<div style="{_CARD}">'
        '<div style="display:flex;justify-content:space-between;gap:12px;'
        'align-items:flex-start;">'
        '<div style="font-size:1.05rem;font-weight:700;line-height:1.35;'
        f'color:var(--body-text-color, #173354);">{clean(item.name)}</div>'
        f"{status}</div>"
        f'<div style="margin:12px 0 4px;">{"".join(chips)}</div>'
        f"{excluded}"
        f'<ul style="margin:10px 0;padding-left:18px;">{"".join(rows)}</ul>'
        f"{documents_block}"
        f'<div style="margin-top:10px;">{source}</div>'
        "</div>"
    )


def cards(state: RunState | None) -> str:
    """HTML for the reviewed shortlist, with one card per opportunity."""
    if state is None:
        return notice("Describe your startup and run the agent to see opportunities.")
    if not state.items:
        return notice("No opportunities were returned for this profile.")
    header = (
        '<div style="font-size:.9rem;font-weight:600;'
        'color:var(--body-text-color-subdued, #5d7493);margin:0 0 12px;">'
        f"{len(state.items)} opportunities. Review each one before generating the report."
        "</div>"
    )
    return f"<div>{header}{''.join(_card(item) for item in state.items)}</div>"


def summary(state: RunState | None) -> str:
    """Markdown block with data quality, verdict counts and warnings."""
    if state is None:
        return ""
    counts = {"met": 0, "unclear": 0, "not_met": 0}
    for item in state.items:
        for criterion in item.criteria:
            counts[criterion.verdict] += 1
    included = sum(1 for item in state.items if item.included)

    lines = [
        f"**RAG:** {state.rag_status} · **Extraction:** {state.extraction_status} · "
        f"**Matching:** {state.matching_status} · **Index:** {state.index_status}",
        "",
        f"**{included} of {len(state.items)}** opportunities included. "
        f"Criteria: {counts['met']} appear met, {counts['unclear']} unclear, "
        f"{counts['not_met']} appear not met.",
    ]
    if state.usage.calls:
        lines.append(
            f"**Model calls:** {state.usage.calls} · **Tokens:** {state.usage.tokens:,} "
            f"· **Cache hits:** {state.usage.cache_hits}"
        )
    for warning in state.index_warnings:
        lines.append(f"> Index warning: {warning}")
    for error in state.errors:
        lines.append(f"> **Error:** {error}")
    return "\n\n".join(lines)
