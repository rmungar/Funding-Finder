"""Human review state and report generation for Search results."""

from __future__ import annotations


def opportunity_label(meta: dict) -> str:
    title = str(meta.get("title") or "Untitled call")
    opportunity_id = str(meta.get("opportunity_id") or "")
    return f"{title} [{opportunity_id}]"


def new_review_state(pairs: list[tuple[str, dict]]) -> dict:
    return {
        "pairs": [
            {"document": document, "metadata": dict(meta)}
            for document, meta in pairs
        ],
        "decisions": {},
    }


def choices(state: dict) -> list[str]:
    return [
        opportunity_label(item["metadata"])
        for item in state.get("pairs", [])
    ]


def record_decision(
    state: dict,
    opportunity: str,
    action: str,
    rationale: str,
) -> dict:
    if not opportunity:
        return state
    state = dict(state)
    state["decisions"] = dict(state.get("decisions", {}))
    state["decisions"][opportunity] = {
        "action": action,
        "rationale": (rationale or "").strip(),
    }
    return state


def status(state: dict, lang: str) -> str:
    pairs = state.get("pairs", [])
    decisions = state.get("decisions", {})
    reviewed = sum(
        1 for item in pairs
        if opportunity_label(item["metadata"]) in decisions
    )
    if lang == "fr":
        return f"{reviewed}/{len(pairs)} opportunités examinées."
    return f"{reviewed}/{len(pairs)} opportunities reviewed."


def confirm(state: dict, lang: str) -> tuple[str | None, str]:
    pairs = state.get("pairs", [])
    decisions = state.get("decisions", {})
    missing = [
        opportunity_label(item["metadata"])
        for item in pairs
        if opportunity_label(item["metadata"]) not in decisions
    ]
    if missing:
        message = (
            "Examinez toutes les opportunités avant de confirmer : "
            + "; ".join(missing)
            if lang == "fr"
            else "Review every opportunity before confirming: "
            + "; ".join(missing)
        )
        return None, message

    title = "Funding Finder - human review"
    if lang == "fr":
        title = "Funding Finder - revue humaine"
    lines = [f"# {title}", "", "## Decisions", ""]
    for item in pairs:
        label = opportunity_label(item["metadata"])
        meta = item["metadata"]
        decision = decisions[label]
        lines.extend([
            f"### {meta.get('title') or label}",
            f"- **Action:** {decision['action']}",
            f"- **Rationale:** {decision['rationale'] or 'not provided'}",
            f"- **Source:** {meta.get('url') or 'not provided'}",
            "",
        ])
    lines.extend([
        "---",
        "",
        "This shortlist is a reading aid, not an eligibility decision.",
    ])
    return "\n".join(lines), (
        "Human review confirmed. Report ready."
        if lang != "fr"
        else "Revue humaine confirmée. Rapport prêt."
    )
