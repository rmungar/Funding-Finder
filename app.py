"""HF Space entry point: the Funding Finder agent behind the tabbed UI.

The Search tab runs ``agent/pipeline.py`` (retrieve -> extract -> matching ->
checkpoint -> draft -> export) against the published index. The Chat and
Pipeline tabs are the previous Space features and are unchanged.

Files copied into the Space repo: ``app.py``, ``agent/``, ``src/rag/``,
``ui/__init__.py``, ``ui/agent_view.py``, ``ui/styles.py``, the modules the other
tabs use (``catalog.py``, ``i18n.py``, ``pipeline.py``, ``profile.py``,
``chat_rag.py``, ``common.py``) and ``requirements-space.txt`` renamed to
``requirements.txt``.

Secrets: ``OPENROUTER_API_KEY`` (agent and chat). Optional: ``GH_TOKEN`` and
``PIPELINE_PASSWORD`` for the Pipeline tab, ``INDEX_REPO``, ``RAG_LLM_MODEL``.
"""

from __future__ import annotations

import os
import tempfile
import threading
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).with_name(".env"))  # local runs; a Space has no .env

# Defaults the agent reads at call time. An explicit value in the Space wins.
for _name, _value in {
    "RAG_AGENT_ENABLED": "1",
    "RAG_EMBEDDING_BACKEND": "openrouter",
    "RAG_EMBEDDING_MODEL": "nvidia/nemotron-3.5-embed-1b:free",
    "RAG_LLM_MODEL": "openrouter/meta/muse-ember-1.1:free",
    "RAG_LLM_FALLBACK_MODEL": "openrouter/nvidia/nemotron-3.5-super-vl:free",
    "RAG_LLM_MAX_TOKENS": "3000",
    "FUNDING_FINDER_RUNS_DIR": str(
        Path(tempfile.gettempdir()) / "funding-finder-runs"
    ),
    "RAG_CONTENT_CACHE_DIR": str(
        Path(tempfile.gettempdir()) / "funding-finder-cache"
    ),
}.items():
    if not os.environ.get(_name):
        os.environ[_name] = _value

import chromadb  # noqa: E402
import gradio as gr  # noqa: E402
from chromadb.config import Settings  # noqa: E402
from huggingface_hub import snapshot_download  # noqa: E402
from openai import OpenAI  # noqa: E402

import pipeline  # noqa: E402
from agent import pipeline as agent  # noqa: E402
from catalog import BENEFICIARIES, COUNTRIES, SECTORS, STAGES, TYPES  # noqa: E402
from i18n import LANG, choices as dropdown  # noqa: E402
from profile import read_document, summarize  # noqa: E402
from chat_rag import ask, make_chat_prompt, retrieve  # noqa: E402
from ui import agent_view as view  # noqa: E402
from ui.styles import CSS  # noqa: E402

try:
    import spaces
except ImportError:  # local run without the ZeroGPU runtime
    class _NoGPU:
        @staticmethod
        def GPU(*args, **kwargs):
            if len(args) == 1 and callable(args[0]):
                return args[0]          # used as @spaces.GPU
            return lambda fn: fn        # used as @spaces.GPU(...)

    spaces = _NoGPU()


# The Space runs on ZeroGPU, which expects a decorated function. The work is
# remote (OpenRouter) and Chroma runs on CPU, so the slot stays empty on purpose.
@spaces.GPU
def _gpu_slot():
    """Keeps the decorator the platform expects without holding a GPU."""
    return None


INDEX_REPO = os.environ.get("INDEX_REPO", "carlosfr05/funding_finder_index")
MODEL = os.environ.get("MODEL", "openrouter/meta/muse-ember-1.1:free")

COLLECTION = None  # set in main()
CLIENT = None

_INDEX: dict[str, str] = {}
_LOCK = threading.Lock()


def index_path() -> str:
    """Point ``RAG_INDEX_DIR`` at a local index or the published one."""
    with _LOCK:
        if "path" not in _INDEX:
            local = os.environ.get("RAG_INDEX_DIR", "")
            if local and (Path(local) / "chroma.sqlite3").is_file():
                _INDEX["path"] = local
            else:
                path = snapshot_download(INDEX_REPO, repo_type="dataset")
                os.environ["RAG_INDEX_DIR"] = path
                _INDEX["path"] = path
        return _INDEX["path"]


def _prefetch() -> None:  # 644 MB: do not block the Space first paint
    try:
        index_path()
    except RuntimeError:  # interpreter shut down before the download finished
        pass
    except Exception as exc:  # noqa: BLE001 - the first click reports it
        print(f"Index prefetch failed: {exc}", flush=True)


threading.Thread(target=_prefetch, name="index-prefetch", daemon=True).start()


def load_index(name, embedding_function):
    """Open the same index the agent uses, with the Chat tab's embeddings."""
    collection = chromadb.PersistentClient(
        path=index_path(), settings=Settings(anonymized_telemetry=False)
    ).get_collection(name, embedding_function=embedding_function)
    print(f"Index loaded: {collection.count()} chunks")
    return collection


# Search tab: the agent ------------------------------------------------------


def analyse(lang, description, country, sector, beneficiary, funding_type,
            stage, budget, limit):
    """Run the agent until the human checkpoint and paint the results."""
    t = LANG[lang]
    busy = gr.update(value=t["analysing"], interactive=False)
    idle = gr.update(value=t["button"], interactive=True)
    hidden = gr.update(visible=False)
    yield view.loading(t["analysing"]), busy, None, {}, hidden, hidden, "", ""

    profile = view.parse_profile(
        description, country, sector, beneficiary, funding_type, stage, budget
    )
    if not profile.get("description"):
        yield (
            view.notice(t["profile_description"]),
            idle,
            None,
            {},
            hidden,
            hidden,
            "",
            "",
        )
        return
    try:
        index_path()
    except Exception as exc:  # noqa: BLE001
        yield (
            view.notice(t["index_error"].format(err=f"{type(exc).__name__}: {exc}")),
            idle,
            None,
            {},
            hidden,
            hidden,
            "",
            "",
        )
        return

    os.environ["RAG_AGENT_RESULT_LIMIT"] = str(int(limit))
    state = agent.new_run(profile, strict_rag=True)
    try:
        state = agent.run(state)
    except Exception as exc:  # noqa: BLE001 - show it instead of a blank screen
        state = agent.new_run(profile, strict_rag=True)
        state.status = "error"
        state.errors.append(f"{type(exc).__name__}: {exc}")

    labels = view.choices(state)
    yield (
        view.cards(state),
        idle,
        state,
        {},
        gr.update(choices=labels, value=labels[0] if labels else None,
                  visible=bool(labels)),
        gr.update(visible=bool(labels)),
        view.progress(state, {}),
        view.summary(state),
    )


def record_review(lang, decisions, state, opportunity, action, rationale):
    """Persist one founder decision in the session state."""
    updated = view.record(decisions, state, opportunity, action, rationale)
    return updated, view.progress(state, updated)


def confirm_human_review(lang, state, decisions):
    """Block the report until every opportunity has a decision."""
    t = LANG[lang]
    if state is None:
        return "", t["no_results"]
    pending = view.missing(state, decisions)
    if pending:
        return "", t["review_pending"] + ", ".join(pending)
    state = agent.submit_human_decisions(state, view.decisions(state, decisions))
    report = state.output.get("markdown") or view.summary(state)
    return report, view.progress(state, decisions)


# Chat tab: unchanged --------------------------------------------------------


def _normalise(history):
    """An open browser tab can still send pairs from an older deployment."""
    out = []
    for item in history or []:
        if isinstance(item, dict):
            out.append(item)
        elif isinstance(item, (list, tuple)) and len(item) == 2:
            out.append({"role": "user", "content": item[0]})
            out.append({"role": "assistant", "content": item[1]})
    return out


def _chatbot():
    try:
        return gr.Chatbot(show_label=False, type="messages", height=520)
    except TypeError:  # Gradio 6 removed `type`: messages is the only format
        return gr.Chatbot(show_label=False, height=520)


def _turn(user, assistant):
    return [{"role": "user", "content": user},
            {"role": "assistant", "content": assistant}]


def file_query(lang, file):
    """(short English query or "", error message or None)."""
    t = LANG[lang]
    if not file:
        return "", None
    try:
        query = summarize(CLIENT, MODEL, read_document(file))
    except ValueError as exc:
        return "", t[exc.args[0]]
    except Exception as exc:  # unreadable file, missing pypdf, model down
        return "", t["file_error"].format(err=type(exc).__name__)
    return (query, None) if query else ("", t["empty"])


def chat_reply(lang, message, history, file=None):
    """One question, one answer: the model never sees earlier turns."""
    t = LANG[lang]
    history = _normalise(history)
    message = (message or "").strip()
    summary, error = file_query(lang, file)
    if error:
        return history + _turn(message or t["chat_file_message"], error), "", None
    if not message and not summary:
        return history, "", None
    question = f"{message}\n\nProfile summary: {summary}".strip() if summary else message
    try:
        # no filters on purpose: the chat searches the whole corpus
        pairs = retrieve(COLLECTION, "any", "any", "any", "any", False, text=question)
    except Exception as exc:
        answer = t["index_error"].format(err=f"{type(exc).__name__}: {exc}")
        return history + _turn(message or t["chat_file_message"], answer), "", None
    answer = ask(CLIENT, MODEL, lang,
                 make_chat_prompt(lang, question, pairs)) if pairs else t["chat_no_results"]
    return history + _turn(message or t["chat_file_message"], answer), "", None


def clear_chat():
    """Empty the conversation and detach the current document."""
    return [], "", None


def _file_status(t, file):
    """Status line and remove button update for the attached document."""
    if not file:
        return t["chat_no_file"], gr.update(value=t["chat_remove"], visible=False)
    return (t["chat_selected_file"],
            gr.update(value=t["chat_remove"], visible=True))


def file_status(lang, file):
    return _file_status(LANG[lang], file)


def clear_file(lang):
    """Detach the document without touching the conversation."""
    return (None, *_file_status(LANG[lang], None))


# Pipeline tab: unchanged ----------------------------------------------------

from datetime import datetime, timezone  # noqa: E402


def _start(lang, password, limit, workflow):
    t = LANG[lang]
    if not pipeline.available():
        return t["pipeline_off"]
    if password != pipeline.password():
        return t["pipeline_denied"]
    inputs = {}
    limit = (limit or "").strip()
    if limit.isdigit() and int(limit) > 0:
        inputs["max_items" if workflow == pipeline.INGEST else "limit"] = limit
    try:
        pipeline.dispatch(workflow, inputs)
        run = pipeline.last_run(workflow)
    except Exception as exc:
        return t["pipeline_error"].format(err=f"{type(exc).__name__}: {exc}")
    if run and _fresh(run.get("created_at")):
        return f"{t['pipeline_started']} [{run['status']}]({run['html_url']})"
    return t["pipeline_started"]


def _fresh(stamp, seconds=120):
    try:
        created = datetime.fromisoformat((stamp or "").replace("Z", "+00:00"))
    except ValueError:
        return False
    return (datetime.now(timezone.utc) - created).total_seconds() < seconds


def warn_ingest(lang):
    """First click: show the cost, start nothing."""
    return LANG[lang]["pipeline_warning"], gr.update(visible=True)


def run_ingest(lang, password, limit):
    message = _start(lang, password, limit, pipeline.INGEST)
    return message, "", gr.update(visible=False)


def run_embed(lang, password, limit):
    return _start(lang, password, limit, pipeline.EMBED)


def pipeline_report(lang):
    t = LANG[lang]
    if not pipeline.available():
        return t["pipeline_off"]
    lines = []
    for workflow, label in ((pipeline.INGEST, t["pipeline_ingest"]),
                            (pipeline.EMBED, t["pipeline_embed"])):
        try:
            run = pipeline.last_run(workflow)
        except Exception as exc:
            lines.append(f"**{label}**: {t['pipeline_error'].format(err=type(exc).__name__)}")
            continue
        if not run:
            lines.append(f"**{label}**: {t['pipeline_never']}")
        else:
            lines.append(f"**{label}**: {run['status']} / {run.get('conclusion') or '-'} · "
                         f"[#{run['run_number']}]({run['html_url']})")
    return "\n\n".join(lines)


# Interface ------------------------------------------------------------------


def build_ui():
    with gr.Blocks(title="Funding Finder") as demo:
        gr.HTML(f"<style>{CSS}</style>")
        with gr.Row(elem_classes=["ff-top-controls"]):
            lang = gr.Radio([("English", "en"), ("Français", "fr")], value="en",
                            show_label=False, container=False,
                            elem_classes=["ff-language-toggle"])
            theme_mode = gr.Radio(
                choices=[
                    (LANG["en"]["theme_light"], "light"),
                    (LANG["en"]["theme_dark"], "dark"),
                ],
                value="dark",
                label=LANG["en"]["theme_label"],
                show_label=False,
                container=False,
                elem_classes=["ff-theme-toggle"],
            )
        with gr.Tabs(elem_classes=["ff-main-tabs"]):
            with gr.Tab("Search"):
                title = gr.Markdown(LANG["en"]["title"])
                subtitle = gr.Markdown(LANG["en"]["subtitle"])
                with gr.Row():
                    description = gr.Textbox(
                        label=LANG["en"]["profile_description"],
                        placeholder=LANG["en"]["profile_description_placeholder"],
                        lines=3,
                        scale=3,
                    )
                with gr.Row():
                    country = gr.Dropdown(
                        label=LANG["en"]["country"],
                        choices=dropdown(COUNTRIES, "en"),
                        value="any",
                    )
                    sector = gr.Dropdown(
                        label=LANG["en"]["sector"],
                        choices=dropdown(SECTORS, "en"),
                        value="any",
                    )
                    beneficiary = gr.Dropdown(
                        label=LANG["en"]["beneficiary"],
                        choices=dropdown(BENEFICIARIES, "en"),
                        value="any",
                    )
                    funding_type = gr.Dropdown(
                        label=LANG["en"]["type"],
                        choices=dropdown(TYPES, "en"),
                        value="any",
                    )
                with gr.Row():
                    stage = gr.Dropdown(
                        label=LANG["en"]["profile_stage"],
                        choices=dropdown(STAGES, "en"),
                        value="any",
                        scale=2,
                    )
                    budget = gr.Textbox(label=LANG["en"]["profile_budget"],
                                        placeholder="EUR 120,000", scale=2)
                    limit = gr.Slider(1, 20, value=6, step=1, scale=3,
                                      label=LANG["en"]["profile_limit"])
                note = gr.Markdown(LANG["en"]["note"])
                button = gr.Button(LANG["en"]["button"], variant="primary")
                data_status = gr.Markdown()
                results = gr.HTML()
                with gr.Group(
                    visible=False,
                    elem_classes=["ff-review-panel"],
                ) as review_panel:
                    with gr.Row(elem_classes=["ff-review-heading"]):
                        with gr.Column(scale=4):
                            review_title = gr.Markdown(
                                LANG["en"]["review_title"],
                                elem_classes=["ff-review-title"],
                            )
                            review_intro = gr.Markdown(
                                LANG["en"]["review_intro"],
                                elem_classes=["ff-review-intro"],
                            )
                        review_status_text = gr.Markdown(
                            elem_classes=["ff-review-progress"],
                        )
                    review_opportunity = gr.Dropdown(
                        choices=[],
                        label=LANG["en"]["review_opportunity"],
                        interactive=True,
                        visible=True,
                        elem_classes=["ff-review-opportunity"],
                    )
                    review_action = gr.Radio(
                        choices=[
                            (LANG["en"]["review_accept"], "accept"),
                            (LANG["en"]["review_edit"], "edit"),
                            (LANG["en"]["review_reject"], "reject"),
                        ],
                        value="accept",
                        label=LANG["en"]["review_action"],
                        elem_classes=["ff-review-actions"],
                    )
                    review_rationale = gr.Textbox(
                        label=LANG["en"]["review_rationale"],
                        placeholder=LANG["en"]["review_rationale_placeholder"],
                        lines=2,
                        max_lines=4,
                        elem_classes=["ff-review-rationale"],
                    )
                    with gr.Row(elem_classes=["ff-review-buttons"]):
                        review_record_button = gr.Button(
                            LANG["en"]["review_record"],
                            variant="secondary",
                        )
                        review_confirm_button = gr.Button(
                            LANG["en"]["review_confirm"],
                            variant="primary",
                        )
                    review_report = gr.Markdown(
                        elem_classes=["ff-review-report"],
                    )

                review_state = gr.State(None)
                decisions = gr.State({})

                button.click(
                    analyse,
                    inputs=[lang, description, country, sector, beneficiary,
                            funding_type, stage, budget, limit],
                    outputs=[
                        results,
                        button,
                        review_state,
                        decisions,
                        review_opportunity,
                        review_panel,
                        review_status_text,
                        data_status,
                    ],
                    show_progress=False,
                )
                review_record_button.click(
                    record_review,
                    inputs=[
                        lang,
                        decisions,
                        review_state,
                        review_opportunity,
                        review_action,
                        review_rationale,
                    ],
                    outputs=[decisions, review_status_text],
                )
                review_confirm_button.click(
                    confirm_human_review,
                    inputs=[lang, review_state, decisions],
                    outputs=[review_report, review_status_text],
                )
            with gr.Tab("Chat"):
                with gr.Row():
                    with gr.Column(scale=4):
                        chat_title = gr.Markdown(LANG["en"]["chat_title"])
                        chat_intro = gr.Markdown(LANG["en"]["chat_intro"])
                        chatbot = _chatbot()
                        with gr.Row():
                            message = gr.Textbox(
                                show_label=False,
                                placeholder=LANG["en"]["chat_placeholder"],
                                container=False,
                                scale=8,
                            )
                            send = gr.Button(LANG["en"]["chat_send"],
                                             variant="primary", scale=1,
                                             min_width=110)
                        chat_clear = gr.Button(LANG["en"]["chat_clear"],
                                               size="sm", variant="secondary")
                    with gr.Column(scale=1, min_width=320):
                        with gr.Group(elem_classes=["ff-doc-card"]):
                            chat_doc_title = gr.Markdown(
                                LANG["en"]["chat_doc_title"],
                                elem_classes=["ff-doc-title"],
                            )
                            chat_doc_subtitle = gr.Markdown(
                                LANG["en"]["chat_doc_subtitle"],
                                elem_classes=["ff-doc-subtitle"],
                            )
                            chat_file = gr.File(
                                label=LANG["en"]["chat_upload"],
                                show_label=False,
                                file_types=[".pdf", ".txt"],
                                file_count="single",
                                type="filepath",
                                elem_classes=["ff-doc-upload"],
                            )
                            with gr.Row(elem_classes=["ff-doc-file-row"]):
                                chat_file_status = gr.Markdown(
                                    LANG["en"]["chat_no_file"],
                                    elem_classes=["ff-doc-status"],
                                    scale=5,
                                )
                                chat_file_remove = gr.Button(
                                    LANG["en"]["chat_remove"],
                                    size="sm",
                                    variant="secondary",
                                    visible=False,
                                    scale=1,
                                    min_width=92,
                                    elem_classes=["ff-doc-remove"],
                                )
                            chat_doc_help = gr.Markdown(
                                LANG["en"]["chat_doc_help"],
                                elem_classes=["ff-doc-help"],
                            )

                for trigger in (send.click, message.submit):
                    trigger(
                        chat_reply,
                        inputs=[lang, message, chatbot, chat_file],
                        outputs=[chatbot, message, chat_file],
                    ).then(
                        file_status,
                        inputs=[lang, chat_file],
                        outputs=[chat_file_status, chat_file_remove],
                    )
                chat_file.upload(
                    file_status,
                    inputs=[lang, chat_file],
                    outputs=[chat_file_status, chat_file_remove],
                )
                chat_file_remove.click(
                    clear_file,
                    inputs=lang,
                    outputs=[chat_file, chat_file_status, chat_file_remove],
                )
                chat_clear.click(
                    clear_chat,
                    inputs=None,
                    outputs=[chatbot, message, chat_file],
                ).then(
                    file_status,
                    inputs=[lang, chat_file],
                    outputs=[chat_file_status, chat_file_remove],
                )
            with gr.Tab("Pipeline"):
                pipeline_title = gr.Markdown(
                    LANG["en"]["pipeline_title"],
                    elem_classes=["ff-pipeline-title"],
                )
                pipeline_intro = gr.Markdown(
                    LANG["en"]["pipeline_intro"],
                    elem_classes=["ff-pipeline-intro"],
                )
                with gr.Group(elem_classes=["ff-pipeline-card"]):
                    pipeline_settings_title = gr.Markdown(
                        LANG["en"]["pipeline_settings_title"],
                        elem_classes=["ff-pipeline-card-title"],
                    )
                    pipeline_settings_info = gr.Markdown(
                        LANG["en"]["pipeline_settings_info"],
                        elem_classes=["ff-pipeline-settings-info"],
                    )
                    with gr.Row(elem_classes=["ff-pipeline-settings-fields"]):
                        pipeline_password = gr.Textbox(
                            label=LANG["en"]["pipeline_password"], type="password")
                        pipeline_limit = gr.Textbox(
                            label=LANG["en"]["pipeline_limit"])

                with gr.Column(elem_classes=["ff-pipeline-actions"]):
                    with gr.Group(elem_classes=["ff-pipeline-card"]):
                        pipeline_ingest_title = gr.Markdown(
                            LANG["en"]["pipeline_ingest_title"],
                            elem_classes=["ff-pipeline-card-title"],
                        )
                        pipeline_ingest_description = gr.Markdown(
                            LANG["en"]["pipeline_ingest_description"],
                            elem_classes=["ff-pipeline-card-description"],
                        )
                        ingest_button = gr.Button(
                            LANG["en"]["pipeline_ingest"],
                            variant="primary",
                            elem_classes=["ff-pipeline-action-button"],
                        )
                        ingest_warning = gr.Markdown(
                            visible=False,
                            elem_classes=["ff-pipeline-warning"],
                        )
                        confirm_button = gr.Button(
                            LANG["en"]["pipeline_confirm"],
                            variant="primary",
                            visible=False,
                            elem_classes=["ff-pipeline-confirm"],
                        )

                    with gr.Group(elem_classes=["ff-pipeline-card"]):
                        pipeline_embed_title = gr.Markdown(
                            LANG["en"]["pipeline_embed_title"],
                            elem_classes=["ff-pipeline-card-title"],
                        )
                        pipeline_embed_description = gr.Markdown(
                            LANG["en"]["pipeline_embed_description"],
                            elem_classes=["ff-pipeline-card-description"],
                        )
                        embed_button = gr.Button(
                            LANG["en"]["pipeline_embed"],
                            variant="secondary",
                            elem_classes=["ff-pipeline-action-button"],
                        )

                with gr.Group(elem_classes=["ff-pipeline-card"]):
                    with gr.Row(elem_classes=["ff-pipeline-status-row"]):
                        pipeline_status_title = gr.Markdown(
                            LANG["en"]["pipeline_status_title"],
                            elem_classes=["ff-pipeline-card-title"],
                            scale=4,
                        )
                        refresh_button = gr.Button(
                            LANG["en"]["pipeline_refresh"],
                            variant="secondary",
                            scale=1,
                            min_width=140,
                        )
                    pipeline_status_description = gr.Markdown(
                        LANG["en"]["pipeline_status_description"],
                        elem_classes=["ff-pipeline-status-description"],
                    )
                    pipeline_out = gr.Markdown(elem_classes=["ff-pipeline-output"])

                ingest_button.click(warn_ingest, inputs=lang,
                                    outputs=[ingest_warning, confirm_button])
                confirm_button.click(run_ingest,
                                     inputs=[lang, pipeline_password, pipeline_limit],
                                     outputs=[pipeline_out, ingest_warning, confirm_button])
                embed_button.click(run_embed,
                                   inputs=[lang, pipeline_password, pipeline_limit],
                                   outputs=pipeline_out)
                refresh_button.click(pipeline_report, inputs=lang, outputs=pipeline_out)

        footer = gr.Markdown(LANG["en"]["footer"], elem_classes=["ff-footer"])

        def translate(code, file=None, theme="dark"):
            t = LANG[code]
            status, remove = _file_status(t, file)
            return (
                gr.update(value=t["title"]),
                gr.update(value=t["subtitle"]),
                gr.update(
                    label=t["profile_description"],
                    placeholder=t["profile_description_placeholder"],
                ),
                gr.update(label=t["country"], choices=dropdown(COUNTRIES, code)),
                gr.update(label=t["sector"], choices=dropdown(SECTORS, code)),
                gr.update(label=t["beneficiary"], choices=dropdown(BENEFICIARIES, code)),
                gr.update(label=t["type"], choices=dropdown(TYPES, code)),
                gr.update(label=t["profile_stage"], choices=dropdown(STAGES, code)),
                gr.update(label=t["profile_budget"]),
                gr.update(label=t["profile_limit"]),
                gr.update(value=t["note"]),
                gr.update(value=t["button"]),
                gr.update(value=t["chat_title"]),
                gr.update(value=t["chat_intro"]),
                gr.update(placeholder=t["chat_placeholder"]),
                gr.update(value=t["chat_send"]),
                gr.update(value=t["chat_clear"]),
                gr.update(value=t["chat_doc_title"]),
                gr.update(value=t["chat_doc_subtitle"]),
                gr.update(value=t["chat_doc_help"]),
                gr.update(label=t["chat_upload"]),
                gr.update(value=status),
                remove,
                gr.update(
                    label=t["theme_label"],
                    choices=[
                        (t["theme_light"], "light"),
                        (t["theme_dark"], "dark"),
                    ],
                    value=theme,
                ),
                gr.update(value=t["review_title"]),
                gr.update(value=t["review_intro"]),
                gr.update(label=t["review_opportunity"]),
                gr.update(
                    label=t["review_action"],
                    choices=[
                        (t["review_accept"], "accept"),
                        (t["review_edit"], "edit"),
                        (t["review_reject"], "reject"),
                    ],
                ),
                gr.update(
                    label=t["review_rationale"],
                    placeholder=t["review_rationale_placeholder"],
                ),
                gr.update(value=t["review_record"]),
                gr.update(value=t["review_confirm"]),
                gr.update(value=t["footer"]),
            )

        lang.change(
            translate,
            inputs=[lang, chat_file, theme_mode],
            outputs=[title, subtitle, description, country, sector, beneficiary,
                     funding_type, stage, budget, limit, note, button, chat_title,
                     chat_intro, message, send, chat_clear, chat_doc_title,
                     chat_doc_subtitle, chat_doc_help, chat_file, chat_file_status,
                     chat_file_remove, theme_mode, review_title, review_intro,
                     review_opportunity, review_action, review_rationale,
                     review_record_button, review_confirm_button, footer],
        )
        theme_mode.change(
            fn=None,
            inputs=theme_mode,
            outputs=None,
            js=(
                "(mode) => {"
                "const dark = mode === 'dark';"
                "document.body.classList.toggle('dark', dark);"
                "document.body.classList.toggle('ff-theme-dark', dark);"
                "document.body.classList.toggle('ff-theme-light', !dark);"
                "return [];"
                "}"
            ),
        )
        demo.load(
            fn=None,
            inputs=None,
            outputs=None,
            js=(
                "() => {"
                "document.body.classList.remove('ff-theme-light');"
                "document.body.classList.add('dark', 'ff-theme-dark');"
                "return [];"
                "}"
            ),
        )
    return demo


demo = build_ui()  # module-level name the Space hot-reloader looks for


def main():
    global COLLECTION, CLIENT
    from common import COLLECTION_NAME, embedding_function  # Space repo only

    CLIENT = OpenAI(
        base_url="https://openrouter.ai/api/v1",
        api_key=os.environ["OPENROUTER_API_KEY"],
        timeout=60,
    )
    COLLECTION = load_index(os.environ.get("COLLECTION", COLLECTION_NAME),
                            embedding_function)
    demo.launch()


if __name__ == "__main__":
    main()
