"""Funding Finder - Streamlit interface.

The UI is a thin layer over the pipeline:

* it never calls a model directly;
* it stores the whole run in ``st.session_state``;
* it renders a different view for each ``state.status``;
* at the checkpoint it writes structured ``HumanDecision`` records and resumes
  the runner.

Real data from the canonical DuckDB is the default; a checkbox switches to the
synthetic demo set when no database is available.
"""

from __future__ import annotations

import json
from typing import Any

import streamlit as st

from agent.pipeline import (
    CHECKPOINT_1,
    data_notice,
    new_run,
    run,
    submit_human_decisions,
)
from agent.state import HumanDecision, RunState
from src.funding_finder import config

STATE_KEY = "ff_run_state"

SECTORS = ["AI / ML", "Civic tech", "Climate", "Health", "Fintech", "Other"]
STAGES = ["idea", "pre-seed", "seed", "series-a", "other"]

VERDICT_LABELS = {
    "met": "✅ Appears to be met",
    "unclear": "❓ Unclear",
    "not_met": "❌ Appears not to be met",
}

EXAMPLE_PROFILE = {
    "description": (
        "A platform that helps small municipalities publish and reuse public "
        "data, starting with waste-collection routes."
    ),
    "sector": "Civic tech",
    "stage": "pre-seed",
    "location": "Valencia, Spain",
    "budget": "EUR 150,000",
}


# Session helpers ------------------------------------------------------------


def get_state() -> RunState | None:
    return st.session_state.get(STATE_KEY)


def set_state(state: RunState) -> None:
    st.session_state[STATE_KEY] = state


def clear_state() -> None:
    st.session_state.pop(STATE_KEY, None)


def prefill_example() -> None:
    for field, value in EXAMPLE_PROFILE.items():
        st.session_state[f"ff_{field}"] = value


# Sidebar --------------------------------------------------------------------


def render_sidebar() -> None:
    with st.sidebar:
        st.title("🔎 Funding Finder")
        st.caption("Find public funding. Check the fine print. Decide yourself.")

        state = get_state()
        if state is not None:
            st.markdown(f"Run `{state.run_id}`")
            st.markdown(f"**Status:** `{state.status}`")
            st.markdown(f"**Next step:** `{state.step or 'finished'}`")
            st.download_button(
                "Download run JSON",
                data=json.dumps(state.to_dict(), indent=2, ensure_ascii=False),
                file_name=f"funding-finder-{state.run_id}.json",
                mime="application/json",
                use_container_width=True,
            )
            if st.button("Start a new run", use_container_width=True):
                clear_state()
                st.rerun()
        else:
            st.caption("No active run yet.")

        with st.expander("Load a saved run"):
            run_id = st.text_input(
                "Run id",
                key="ff_load_id",
                placeholder="e.g. 1a2b3c4d",
            )
            if st.button("Load run", use_container_width=True):
                if not run_id.strip():
                    st.warning("Enter a run id first.")
                else:
                    try:
                        loaded = RunState.load(run_id.strip())
                    except (FileNotFoundError, ValueError) as exc:
                        st.error(f"Could not load that run: {exc}")
                    else:
                        set_state(loaded)
                        st.rerun()

        st.divider()
        st.caption(
            "Real data by default: BDNS (Spain), EU grants and the French aids "
            "database. Demo mode uses synthetic opportunities and needs no "
            "database. The model wrapper is not connected yet."
        )


# View 1: profile form -------------------------------------------------------


def render_form() -> None:
    st.title("Find funding without guessing eligibility")
    st.write(
        "Describe your startup. The agent extracts eligibility criteria from "
        "public calls, compares them with your profile, and prepares a shortlist "
        "for **you** to review. It never decides whether you qualify."
    )
    st.info(
        "By default the agent reads real opportunities from the local DuckDB: "
        "BDNS (Spain), EU grants/calls and the French aids database. Enable "
        "demo mode to try the flow with synthetic data and no database."
    )
    st.caption(
        "Privacy: this run is saved locally under `data/runs/`. When the model "
        "wrapper is connected, the profile text will be sent to a free-tier model "
        "provider; no paid service is used."
    )

    st.button(
        "Load example profile",
        on_click=prefill_example,
        help="Fills the form with a demo startup so you can try the full flow.",
    )

    # Set widget defaults through session state so the "Load example profile"
    # callback can prefill them without Streamlit's default-value warning.
    st.session_state.setdefault("ff_sector", SECTORS[0])
    st.session_state.setdefault("ff_stage", STAGES[0])
    st.session_state.setdefault("ff_demo_mode", config.demo_mode_default())

    with st.form("profile_form"):
        description = st.text_area(
            "What does your startup do?",
            key="ff_description",
            height=120,
            placeholder=(
                "Product, customer, problem, traction, and anything relevant to "
                "eligibility (age of the company, team, previous funding)."
            ),
        )
        col1, col2 = st.columns(2)
        with col1:
            sector = st.selectbox("Sector", SECTORS, key="ff_sector")
            location = st.text_input(
                "Location",
                key="ff_location",
                placeholder="e.g. Valencia, Spain",
            )
        with col2:
            stage = st.selectbox("Stage", STAGES, key="ff_stage")
            budget = st.text_input(
                "How much funding do you need?",
                key="ff_budget",
                placeholder="e.g. EUR 150,000",
            )

        demo_mode = st.checkbox(
            "Use synthetic demo data (no database needed)",
            key="ff_demo_mode",
            help=(
                "Useful for a quick demo or when the ingestion has not been run. "
                "The report labels every item as demo data."
            ),
        )

        submitted = st.form_submit_button("Start analysis", type="primary")

    if not submitted:
        return

    if not description.strip():
        st.error("Please describe your startup before starting.")
        return
    if not location.strip():
        st.error("Please add a location; many eligibility rules depend on it.")
        return

    profile: dict[str, Any] = {
        "description": description.strip(),
        "sector": sector,
        "stage": stage,
        "location": location.strip(),
        "budget": budget.strip() or "not stated",
        "demo_mode": demo_mode,
    }

    state = new_run(profile)
    with st.spinner("Extracting opportunities and matching requirements..."):
        state = run(state)
    set_state(state)
    st.rerun()


# View 2: human checkpoint ---------------------------------------------------


def render_checkpoint(state: RunState) -> None:
    st.title("Human checkpoint: confirm the reading")
    st.write(
        "The agent has read the requirements and marked each one. **Check the "
        "evidence, correct anything it got wrong, and choose what to include.** "
        "A verdict is the agent's reading of the source, not an eligibility "
        "decision."
    )
    st.warning(data_notice(state))

    profile = state.user_input
    st.caption(
        f"Profile: {profile.get('sector', '')} · {profile.get('stage', '')} · "
        f"{profile.get('location', '')} · {profile.get('budget', '')}"
    )

    run_id = state.run_id
    with st.form(f"checkpoint_{run_id}"):
        for item in state.items:
            with st.container(border=True):
                st.subheader(item.name)
                st.caption(
                    f"{item.organization} · Deadline: {item.deadline or 'not stated'} "
                    f"· Amount: {item.amount or 'not stated'} · Last verified: "
                    f"{item.last_verified or 'not stated'}"
                )
                if item.is_mock:
                    st.caption("🧪 Synthetic demo opportunity (no real URL).")
                else:
                    st.caption(
                        f"Source: {item.source or 'unknown'} · "
                        f"{item.country or 'n/a'} · {item.status or 'unknown'} · "
                        f"last seen: {item.last_seen_at or item.last_verified or 'n/a'}"
                    )

                st.checkbox(
                    "Include this opportunity in the shortlist",
                    value=item.included,
                    key=f"inc_{run_id}_{item.id}",
                )

                for verdict in ("met", "unclear", "not_met"):
                    group = [c for c in item.criteria if c.verdict == verdict]
                    if not group:
                        continue
                    st.markdown(f"**{VERDICT_LABELS[verdict]} · {len(group)}**")
                    for criterion in group:
                        verdict_col, text_col = st.columns([1, 2])
                        with verdict_col:
                            st.selectbox(
                                "Reading",
                                list(VERDICT_LABELS),
                                index=list(VERDICT_LABELS).index(criterion.verdict),
                                format_func=lambda key: VERDICT_LABELS[key],
                                key=f"verdict_{run_id}_{criterion.id}",
                            )
                        with text_col:
                            st.text_input(
                                "Criterion text",
                                value=criterion.text,
                                key=f"text_{run_id}_{criterion.id}",
                            )

                        st.text_input(
                            "Your note (optional)",
                            value=criterion.note or "",
                            key=f"note_{run_id}_{criterion.id}",
                            placeholder="Why do you agree or disagree with this reading?",
                        )
                        if criterion.evidence:
                            st.caption(f"Evidence: {criterion.evidence}")

                st.text_area(
                    "Rationale for your changes (required if you change a reading)",
                    key=f"rationale_{run_id}_{item.id}",
                    height=70,
                    placeholder="One line explaining what you corrected and why.",
                )

                if item.required_documents:
                    st.caption(
                        "Required documents: " + ", ".join(item.required_documents)
                    )

        confirmed = st.form_submit_button("Confirm and continue", type="primary")

    if not confirmed:
        return

    decisions: list[HumanDecision] = []
    for item in state.items:
        included = st.session_state[f"inc_{run_id}_{item.id}"]
        rationale = st.session_state[f"rationale_{run_id}_{item.id}"].strip()
        item_changed = included != item.included

        criterion_changes: list[HumanDecision] = []
        for criterion in item.criteria:
            new_verdict = st.session_state[f"verdict_{run_id}_{criterion.id}"]
            new_text = st.session_state[f"text_{run_id}_{criterion.id}"].strip()
            new_note = st.session_state[f"note_{run_id}_{criterion.id}"].strip()

            if new_verdict != criterion.verdict:
                criterion_changes.append(
                    HumanDecision(
                        checkpoint=CHECKPOINT_1,
                        item_id=item.id,
                        criterion_id=criterion.id,
                        action="edit",
                        new_value=new_verdict,
                        rationale=rationale or "Founder corrected the verdict.",
                    )
                )
                criterion.verdict = new_verdict  # type: ignore[assignment]
            if new_text and new_text != criterion.text:
                criterion_changes.append(
                    HumanDecision(
                        checkpoint=CHECKPOINT_1,
                        item_id=item.id,
                        criterion_id=criterion.id,
                        action="edit",
                        new_value=new_text,
                        rationale=rationale or "Founder edited the criterion text.",
                    )
                )
                criterion.text = new_text
            if new_note != (criterion.note or ""):
                criterion_changes.append(
                    HumanDecision(
                        checkpoint=CHECKPOINT_1,
                        item_id=item.id,
                        criterion_id=criterion.id,
                        action="edit",
                        new_value=new_note,
                        rationale=rationale or "Founder added a review note.",
                    )
                )
                criterion.note = new_note or None

        if (item_changed or criterion_changes) and not rationale:
            st.error(
                f"Please add a one-line rationale for your changes to "
                f"'{item.name}'. The rationale is part of the audit trail."
            )
            return

        if item_changed:
            decisions.append(
                HumanDecision(
                    checkpoint=CHECKPOINT_1,
                    item_id=item.id,
                    action="accept" if included else "reject",
                    new_value="included" if included else "excluded",
                    rationale=rationale,
                )
            )
            item.included = included

        decisions.extend(criterion_changes)

        if included:
            decisions.append(
                HumanDecision(
                    checkpoint=CHECKPOINT_1,
                    item_id=item.id,
                    action="confirm",
                    rationale=rationale or "Confirmed the agent's reading.",
                )
            )

    with st.spinner("Applying your decisions and drafting the report..."):
        state = submit_human_decisions(state, decisions)
    set_state(state)
    st.rerun()


# View 3: final report -------------------------------------------------------


def render_report(state: RunState) -> None:
    st.success(f"Run {state.run_id} complete. Review the report before applying.")
    st.caption(f"Data mode: `{state.user_input.get('data_mode', 'demo')}`")
    output = state.output
    counts = output.get("counts", {})

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Included", len(output.get("shortlist", [])))
    col2.metric("Appears met", counts.get("met", 0))
    col3.metric("Unclear", counts.get("unclear", 0))
    col4.metric("Appears not met", counts.get("not_met", 0))

    st.markdown(output.get("markdown", "_No report was generated._"))

    st.divider()
    markdown = output.get("markdown", "")
    json_payload = json.dumps(state.to_dict(), indent=2, ensure_ascii=False)
    col_a, col_b = st.columns(2)
    with col_a:
        st.download_button(
            "Download Markdown report",
            data=markdown,
            file_name=f"funding-finder-{state.run_id}.md",
            mime="text/markdown",
            use_container_width=True,
            type="primary",
        )
    with col_b:
        st.download_button(
            "Download run JSON (audit trail)",
            data=json_payload,
            file_name=f"funding-finder-{state.run_id}.json",
            mime="application/json",
            use_container_width=True,
        )

    if output.get("markdown_path"):
        st.caption(f"Saved on disk: {output['markdown_path']}")
    st.caption(
        "The export includes the human decisions and their rationales, so the "
        "review step is auditable."
    )

    if st.button("Start a new run"):
        clear_state()
        st.rerun()


# Error and pending views ----------------------------------------------------


def render_error(state: RunState) -> None:
    st.title("The run stopped")
    st.error("The agent could not finish this step. Your profile and partial results are saved.")
    for error in state.errors:
        st.code(error, language=None)
    st.caption(
        "If the canonical database is missing, run `python run_weekly.py` first, "
        "or start a new run with demo mode enabled."
    )

    col1, col2 = st.columns(2)
    with col1:
        if st.button("Retry from this step", type="primary"):
            state.status = "running"
            with st.spinner(f"Retrying {state.step}..."):
                state = run(state)
            set_state(state)
            st.rerun()
    with col2:
        st.download_button(
            "Download run JSON",
            data=json.dumps(state.to_dict(), indent=2, ensure_ascii=False),
            file_name=f"funding-finder-{state.run_id}.json",
            mime="application/json",
            use_container_width=True,
        )

    if st.button("Start a new run"):
        clear_state()
        st.rerun()


def render_pending(state: RunState) -> None:
    st.title("Run in progress")
    st.info(f"Next step: `{state.step}`. The run was saved and can continue.")
    if st.button("Continue run", type="primary"):
        with st.spinner(f"Running {state.step}..."):
            state = run(state)
        set_state(state)
        st.rerun()


# Entry point ----------------------------------------------------------------


def main() -> None:
    st.set_page_config(
        page_title="Funding Finder",
        page_icon="🔎",
        layout="wide",
    )
    render_sidebar()

    state = get_state()
    if state is None:
        render_form()
    elif state.status == "waiting_for_human":
        render_checkpoint(state)
    elif state.status == "done":
        render_report(state)
    elif state.status == "error":
        render_error(state)
    elif state.step == "extract":
        render_form()
    else:
        render_pending(state)


if __name__ == "__main__":
    main()
