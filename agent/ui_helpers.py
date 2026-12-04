"""Pure helpers shared by the Gradio UI (and testable without Gradio).

The interface must never bypass the pipeline: it validates the profile, renders
the checkpoint as Markdown, turns the editable table back into
:class:`HumanDecision` records and only then applies the human changes to the
run state.

Why this module exists
----------------------
Gradio components are hard to test headlessly.  Everything that decides *what*
the human is allowed to do lives here, as plain functions over
:class:`agent.state.RunState`.  ``app.py`` is then only wiring.

Design rules
------------
* The criterion text and the evidence belong to the official call: editing them
  in the table is ignored on purpose, so traceability cannot be broken by
  accident.
* A change requires a rationale; without one the checkpoint does not advance.
* Nothing is mutated until every row has been validated (the walking skeleton
  used to mutate first and validate later, which silently lost edits from the
  audit trail).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterable, Sequence

from .pipeline import CHECKPOINT_1
from .state import HumanDecision, Opportunity, RunState

# Table layout ---------------------------------------------------------------

COLUMNS: list[str] = [
    "ID",
    "Convocatoria y criterio",
    "Veredicto",
    "Nota del revisor",
    "Incluir",
    "Racionalidad",
]

# Only these columns are read back.  ``ID`` and ``Convocatoria y criterio`` are
# context: the UI ignores any edit to them so the original text (and its
# citation) cannot be rewritten by accident.
EDITABLE_COLUMNS = {"Veredicto", "Nota del revisor", "Incluir", "Racionalidad"}
_COL_VERDICT = 2
_COL_NOTE = 3
_COL_INCLUDE = 4
_COL_RATIONALE = 5

VERDICTS = ("met", "unclear", "not_met")

VERDICT_LABELS = {
    "met": "✅ Aparece cumplido",
    "unclear": "❓ Dudoso",
    "not_met": "❌ Aparece no cumplido",
}

# Short forms for the editable table: they fit in a cell and
# ``parse_checkpoint`` already accepts them as aliases.
VERDICT_CELLS = {
    "met": "Cumple",
    "unclear": "Dudoso",
    "not_met": "No cumple",
}

# Only these spellings are accepted in the table.  Deliberately small: a typo
# must fail loudly instead of being guessed.
_VERDICT_ALIASES = {
    "met": "met",
    "cumple": "met",
    "cumplido": "met",
    "aparece cumplido": "met",
    "appears met": "met",
    "unclear": "unclear",
    "dudoso": "unclear",
    "duda": "unclear",
    "not_met": "not_met",
    "not met": "not_met",
    "no cumple": "not_met",
    "no cumplido": "not_met",
    "aparece no cumplido": "not_met",
    "no_met": "not_met",
}

_TRUE = {"true", "1", "si", "sí", "yes", "y", "x", "incluir", "incluida", "incluido"}

MAX_OPPORTUNITIES = 10


# Profile --------------------------------------------------------------------


def profile_from_form(
    description: str,
    sector: str,
    stage: str,
    location: str,
    budget: str,
) -> dict[str, Any]:
    """Build the profile dict the pipeline expects."""
    return {
        "description": (description or "").strip(),
        "sector": (sector or "").strip(),
        "stage": (stage or "").strip(),
        "location": (location or "").strip(),
        "budget": (budget or "").strip() or "no indicado",
    }


def validate_profile(profile: dict[str, Any]) -> list[str]:
    """Return a list of human-readable problems (empty means valid)."""
    errors: list[str] = []
    description = str(profile.get("description") or "").strip()
    location = str(profile.get("location") or "").strip()
    if len(description) < 20:
        errors.append(
            "Describe la startup en al menos una frase (20 caracteres): la "
            "búsqueda se construye a partir de ese texto."
        )
    if not location:
        errors.append(
            "Indica la ubicación: muchas convocatorias son territoriales."
        )
    return errors


# Checkpoint: table -> decisions ---------------------------------------------


@dataclass
class CheckpointResult:
    """Outcome of reading the editable checkpoint table."""

    decisions: list[HumanDecision] = field(default_factory=list)
    included: dict[str, bool] = field(default_factory=dict)
    verdicts: dict[str, str] = field(default_factory=dict)
    notes: dict[str, str] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)
    changed_items: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


def normalise_verdict(raw: Any) -> str | None:
    """Map a table cell to ``met`` / ``unclear`` / ``not_met`` or ``None``."""
    text = str(raw if raw is not None else "").strip().lower()
    for icon in ("✅", "❓", "❌"):
        text = text.replace(icon, "")
    text = text.strip(" .;:¡!¿?-")
    return _VERDICT_ALIASES.get(text)


def normalise_bool(raw: Any, default: bool = True) -> bool:
    """Read a checkbox-like cell from the table."""
    if isinstance(raw, bool):
        return raw
    if raw is None:
        return default
    text = str(raw).strip().lower()
    if not text:
        return default
    return text in _TRUE


def _criteria_index(state: RunState) -> dict[str, tuple[Opportunity, Any]]:
    index: dict[str, tuple[Opportunity, Any]] = {}
    for opportunity in state.items:
        for criterion in opportunity.criteria:
            index.setdefault(criterion.id, (opportunity, criterion))
    return index


def checkpoint_rows(state: RunState) -> list[list[Any]]:
    """One table row per criterion, in the pipeline's order."""
    rows: list[list[Any]] = []
    for opportunity in state.items:
        for criterion in opportunity.criteria:
            rows.append(
                [
                    criterion.id,
                    f"{opportunity.name} — {criterion.text}",
                    VERDICT_CELLS.get(criterion.verdict, criterion.verdict),
                    criterion.human_note or "",
                    opportunity.included,
                    "",
                ]
            )
    return rows


def parse_checkpoint(
    state: RunState,
    rows: Sequence[Sequence[Any]] | Any,
) -> CheckpointResult:
    """Turn the editable table into decisions without touching the state.

    ``rows`` may be a list of lists or a pandas DataFrame (Gradio returns either
    depending on the installed extras).
    """
    result = CheckpointResult()
    if hasattr(rows, "values"):  # pandas DataFrame
        rows = rows.values.tolist()

    index = _criteria_index(state)
    item_by_id = {item.id: item for item in state.items}
    include_votes: dict[str, bool] = {}
    rationales: dict[str, str] = {}
    seen: set[str] = set()

    for position, row in enumerate(rows or [], start=1):
        values = list(row) if not isinstance(row, (str, bytes)) else []
        if not values or all(value in (None, "") for value in values):
            continue
        values += [None] * (len(COLUMNS) - len(values))
        criterion_id = str(values[0] or "").strip()
        if criterion_id not in index:
            # A deleted/added row is not silently applied: the UI shows the
            # original criterion again after the checkpoint.
            continue
        opportunity, criterion = index[criterion_id]
        if criterion_id in seen:
            result.errors.append(
                f"Fila {position}: el criterio {criterion_id} aparece dos veces."
            )
            continue
        seen.add(criterion_id)

        verdict = normalise_verdict(values[_COL_VERDICT])
        if verdict is None:
            result.errors.append(
                f"Fila {position} ({opportunity.name}): veredicto "
                f"{values[_COL_VERDICT]!r} no válido. Usa Cumple, Dudoso o No cumple."
            )
            continue

        include_votes.setdefault(criterion_id, False)
        include_votes[criterion_id] = include_votes[criterion_id] or normalise_bool(
            values[_COL_INCLUDE], default=opportunity.included
        )
        rationale = str(values[_COL_RATIONALE] or "").strip()
        if rationale:
            rationales.setdefault(opportunity.id, rationale)

        if verdict != criterion.verdict:
            result.verdicts[criterion_id] = verdict
        note = str(values[_COL_NOTE] or "").strip()
        if note != (criterion.human_note or ""):
            result.notes[criterion_id] = note

    # Inclusion is a per-opportunity flag; any row of the opportunity can set it.
    for opportunity in state.items:
        votes = [
            include_votes[criterion.id]
            for criterion in opportunity.criteria
            if criterion.id in include_votes
        ]
        included = any(votes) if votes else opportunity.included
        if included != opportunity.included:
            result.included[opportunity.id] = included

    # Validate rationales before anything is applied.
    changed_items: set[str] = set()
    for criterion_id in (*result.verdicts, *result.notes):
        changed_items.add(index[criterion_id][0].id)
    changed_items.update(result.included)
    for item_id in changed_items:
        if not rationales.get(item_id):
            item = item_by_id[item_id]
            result.errors.append(
                f"Añade una racionalidad para «{item.name}»: hiciste cambios y "
                "la justificación forma parte del registro de auditoría."
            )
    result.changed_items = sorted(changed_items)

    # Decisions are derived from the *original* state, so nothing is lost.
    for opportunity in state.items:
        rationale = rationales.get(opportunity.id)
        included = result.included.get(opportunity.id, opportunity.included)
        if opportunity.id in result.included:
            result.decisions.append(
                HumanDecision(
                    checkpoint=CHECKPOINT_1,
                    item_id=opportunity.id,
                    action="accept" if included else "reject",
                    new_value="incluida" if included else "excluida",
                    rationale=rationale,
                )
            )
        for criterion in opportunity.criteria:
            new_verdict = result.verdicts.get(criterion.id)
            if new_verdict and new_verdict != criterion.verdict:
                result.decisions.append(
                    HumanDecision(
                        checkpoint=CHECKPOINT_1,
                        item_id=opportunity.id,
                        criterion_id=criterion.id,
                        action="edit",
                        new_value=new_verdict,
                        rationale=rationale,
                    )
                )
            if criterion.id in result.notes:
                result.decisions.append(
                    HumanDecision(
                        checkpoint=CHECKPOINT_1,
                        item_id=opportunity.id,
                        criterion_id=criterion.id,
                        action="edit",
                        new_value=result.notes[criterion.id],
                        rationale=rationale,
                    )
                )
        if included:
            result.decisions.append(
                HumanDecision(
                    checkpoint=CHECKPOINT_1,
                    item_id=opportunity.id,
                    action="confirm",
                    rationale=rationale or "Confirmado sin cambios.",
                )
            )
    return result


def apply_checkpoint(state: RunState, result: CheckpointResult) -> RunState:
    """Apply a validated result and resume the pipeline.

    Call this only when ``result.ok`` is true; otherwise the state would change
    without a matching audit record.
    """
    if not result.ok:
        raise ValueError("parse_checkpoint reported errors; refusing to apply.")
    for opportunity in state.items:
        if opportunity.id in result.included:
            opportunity.included = result.included[opportunity.id]
        for criterion in opportunity.criteria:
            if criterion.id in result.verdicts:
                criterion.verdict = result.verdicts[criterion.id]  # type: ignore[assignment]
            if criterion.id in result.notes:
                criterion.human_note = result.notes[criterion.id] or None
    from .pipeline import submit_human_decisions

    return submit_human_decisions(state, result.decisions)


# Checkpoint: Markdown rendering ---------------------------------------------


def _escape(value: Any) -> str:
    text = str(value if value is not None else "").strip()
    return text.replace("|", "\\|")


def _badges(state: RunState) -> str:
    parts: list[str] = []
    if state.data_mode == "rag":
        parts.append("**Datos reales** del índice de convocatorias")
    elif state.data_mode == "mock":
        parts.append("🧪 **Datos sintéticos de demostración**")
    status_map = {
        "ok": "ok",
        "stale": "desactualizado",
        "error": "error",
        "fallback": "determinista",
        "disabled": "desactivado",
        "unknown": "desconocido",
    }
    parts.append(f"Índice: `{status_map.get(state.index_status, state.index_status)}`")
    parts.append(
        f"Extracción: `{status_map.get(state.extraction_status, state.extraction_status)}`"
    )
    parts.append(
        f"Matching: `{status_map.get(state.matching_status, state.matching_status)}`"
    )
    return " · ".join(parts)


def render_checkpoint_markdown(state: RunState) -> str:
    """Read-only, evidence-first view of everything the agent extracted."""
    lines: list[str] = [
        f"### Revisión de la lectura del agente  ·  `run {state.run_id}`",
        "",
        _badges(state),
        "",
    ]
    if state.rag_answer:
        answer = state.rag_answer.strip()
        if len(answer) > 1200:
            answer = answer[:1200].rstrip() + "…"
        lines.extend(["> **Respuesta del agente (RAG)**", ">", *[
            f"> {line}" for line in answer.splitlines() if line.strip()
        ], ""])
    if state.data_mode == "mock":
        lines.extend(
            [
                "> 🧪 **Demostración con datos sintéticos.** No hay índice de "
                "convocatorias disponible, así que estas oportunidades son "
                "inventadas para enseñar el flujo completo. Los veredictos, las "
                "citas y los enlaces no son reales.",
                "",
            ]
        )
    else:
        if state.rag_error:
            lines.extend([f"> ⚠️ Aviso de recuperación: {state.rag_error}", ""])
        if state.index_warnings:
            lines.extend(["> ⚠️ " + warning for warning in state.index_warnings])
            lines.append("")

    lines.extend(
        [
            "Cada criterio lleva su cita y su enlace. **Ningún veredicto es una "
            "decisión de elegibilidad**: es la lectura del agente sobre el texto "
            "oficial.",
            "",
        ]
    )

    total_met = sum(
        1
        for item in state.items
        for criterion in item.criteria
        if criterion.verdict == "met"
    )
    total_unclear = sum(
        1
        for item in state.items
        for criterion in item.criteria
        if criterion.verdict == "unclear"
    )
    total_not_met = sum(
        1
        for item in state.items
        for criterion in item.criteria
        if criterion.verdict == "not_met"
    )
    lines.append(
        f"**{len(state.items)} convocatorias · "
        f"{len({c.id for i in state.items for c in i.criteria})} criterios** · "
        f"✅ {total_met} · ❓ {total_unclear} · ❌ {total_not_met}"
    )
    lines.append("")

    for number, item in enumerate(state.items, start=1):
        source = f"[fuente oficial]({item.url})" if item.url else "_sin enlace_"
        meta = [
            f"**{_escape(item.organization) or 'organismo no indicado'}**",
            f"Plazo: `{_escape(item.deadline) or 'no indicado'}`",
            f"Importe: `{_escape(item.amount) or 'no indicado'}`",
            source,
            f"Verificado: `{_escape(item.last_verified) or 'no indicado'}`",
        ]
        lines.extend(
            [
                f"---",
                "",
                f"#### {number}. {_escape(item.name)}",
                "",
                " · ".join(meta),
                "",
            ]
        )
        if not item.criteria:
            lines.extend(
                [
                    "_El agente no encontró requisitos de elegibilidad en el "
                    "texto indexado de esta convocatoria._",
                    "",
                ]
            )
        for verdict in VERDICTS:
            group = [c for c in item.criteria if c.verdict == verdict]
            if not group:
                continue
            lines.extend(["", f"**{VERDICT_LABELS[verdict]} · {len(group)}**", ""])
            for criterion in group:
                lines.append(f"- {_escape(criterion.text)}")
                if criterion.evidence:
                    lines.append(f"  - _Cita:_ “{_escape(criterion.evidence)}”")
                if criterion.category:
                    lines.append(f"  - _Categoría:_ `{_escape(criterion.category)}`")
                if criterion.note:
                    lines.append(f"  - _Lectura del agente:_ {_escape(criterion.note)}")
                if criterion.human_note:
                    lines.append(f"  - _Nota del revisor:_ {_escape(criterion.human_note)}")
                if criterion.source_url:
                    lines.append(f"  - [Ver en la convocatoria]({criterion.source_url})")
        if item.required_documents:
            lines.extend(["", "**Documentos requeridos**", ""])
            lines.extend(f"- [ ] {_escape(doc)}" for doc in item.required_documents)
        lines.append("")

    lines.extend(
        [
            "---",
            "",
            "**Qué haces tú ahora:** corrige los veredictos en la tabla, "
            "excluye lo que no encaje, justifica cada cambio y confirma. El "
            "informe se genera con tus decisiones dentro.",
        ]
    )
    return "\n".join(lines)


def data_quality_markdown(state: RunState) -> str:
    """Small status strip for the report view."""
    rows = [
        f"- **Modo de datos:** `{state.data_mode}`",
        f"- **RAG:** `{state.rag_status}` · **Índice:** `{state.index_status}`",
        f"- **Extracción:** `{state.extraction_status}` · "
        f"**Matching:** `{state.matching_status}`",
        f"- **Llamadas al modelo:** {state.usage.calls} "
        f"({state.usage.tokens} tokens) · "
        f"**aciertos de caché:** {state.usage.cache_hits}",
    ]
    if state.rag_error:
        rows.append(f"- **Aviso RAG:** {state.rag_error}")
    if state.extraction_error:
        rows.append(f"- **Aviso extracción:** {state.extraction_error}")
    for warning in state.index_warnings:
        rows.append(f"- **Aviso de índice:** {warning}")
    return "\n".join(rows)


def verdict_counts(state: RunState) -> dict[str, int]:
    counts = {verdict: 0 for verdict in VERDICTS}
    for item in state.items:
        if not item.included:
            continue
        for criterion in item.criteria:
            counts[criterion.verdict] = counts.get(criterion.verdict, 0) + 1
    return counts


def summary_line(state: RunState) -> str:
    """One-line status used in the checkpoint header."""
    counts = verdict_counts(state)
    text = (
        f"{len([i for i in state.items if i.included])} de {len(state.items)} "
        f"convocatorias incluidas · ✅ {counts['met']} · ❓ {counts['unclear']} · "
        f"❌ {counts['not_met']}"
    )
    if state.data_mode == "mock":
        text += " · 🧪 datos sintéticos"
    return text


def iter_criteria(items: Iterable[Opportunity]):
    for item in items:
        for criterion in item.criteria:
            yield item, criterion
