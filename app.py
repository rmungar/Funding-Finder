"""HF Space entry point: UI + index loading.

Files copied into the Space repo:
- app.py      this file: Gradio UI, index download, GPU slot, main()
- catalog.py  dropdown values (exact strings stored in the index)
- i18n.py     EN/FR UI strings, label -> value adapter
- pipeline.py trigger the GitHub Actions that rebuild the corpus and the index
- profile.py  PDF/TXT upload -> short English search query
- rag.py      metadata filters, retrieval, prompt
- ui/         Gradio styles and result rendering

``common.py`` (embedding function + COLLECTION_NAME) is unchanged.

The Space runs on ZeroGPU but nothing here needs the GPU: embeddings and the
LLM are remote APIs, and Chroma searches on CPU.  Two reasons to keep the index
query out of ``@spaces.GPU``:

- ZeroGPU runs the decorated function in a worker process.  Forking a process
  that already holds an open Chroma/SQLite client crashes the task
  (``ZeroGPUTaskAborted``).
- The GPU is held for the whole function, so a slow query would queue every
  other visitor and eat the daily quota.

``_gpu_slot`` keeps the decorator the platform asks for without using a GPU.
If ``common.py`` ever loads a local embedding model, then the query really does
need the GPU: open the collection *inside* ``_gpu_slot`` from a path string
(never a live client) and raise ``duration`` accordingly.
"""

import os
from datetime import datetime, timezone

import chromadb
import gradio as gr
from huggingface_hub import snapshot_download
from openai import OpenAI

try:
    import spaces
except ImportError:  # local run without the ZeroGPU runtime
    class _NoGPU:
        @staticmethod
        def GPU(*args, **kwargs):
            return lambda fn: fn

    spaces = _NoGPU()

import pipeline
from catalog import BENEFICIARIES, COUNTRIES, SECTORS, TYPES
from i18n import LANG, choices
from profile import read_document, summarize
from rag import ask, make_chat_prompt, retrieve
from ui.results import _loading, _notice, render_results
from ui.review import (
    choices as review_choices,
    confirm as confirm_review,
    new_review_state,
    record_decision,
    status as review_status,
)
from ui.styles import CSS

INDEX_REPO = os.environ.get("INDEX_REPO", "carlosfr05/funding_finder_index")
MODEL = os.environ.get("MODEL", "openrouter/free")

COLLECTION = None  # set in main()
CLIENT = None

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





def load_index(name, embedding_function):
    path = snapshot_download(
        INDEX_REPO,
        repo_type="dataset",
        token=os.environ["HF_TOKEN"],
        local_dir="/tmp/chroma",  # writable copy, not the HF cache
    )
    collection = chromadb.PersistentClient(path=path).get_collection(
        name, embedding_function=embedding_function
    )
    print(f"Index loaded: {collection.count()} chunks")
    return collection


@spaces.GPU
def _gpu_slot():
    """Keeps the ZeroGPU decorator the platform expects; no GPU work happens."""
    return None


def file_query(lang, file):
    """(short English query or "", error message or None)."""
    t = LANG[lang]
    if not file:
        return "", None
    try:
        query = summarize(CLIENT, MODEL, read_document(file))
    except ValueError as exc:  # size / empty file, key is an i18n key
        return "", t[exc.args[0]]
    except Exception as exc:  # unreadable file, missing pypdf, model down
        return "", t["file_error"].format(err=type(exc).__name__)
    return (query, None) if query else ("", t["empty"])


def run(lang, country, sector, beneficiary, funding_type, only_open):
    """Generator so the first yield paints a loading state before retrieval."""
    t = LANG[lang]
    busy = gr.update(value=t["searching"], interactive=False)
    idle = gr.update(value=t["button"], interactive=True)
    hidden = gr.update(visible=False)
    yield _loading(t), busy, {"pairs": [], "decisions": {}}, hidden, hidden, hidden
    try:
        pairs = retrieve(COLLECTION, country, sector, beneficiary, funding_type, only_open)
    except Exception as exc:  # index down, bad filter, empty collection
        yield (
            _notice(t["index_error"].format(err=f"{type(exc).__name__}: {exc}")),
            idle,
            {"pairs": [], "decisions": {}},
            hidden,
            hidden,
            hidden,
        )
        return
    if not pairs:
        yield _notice(t["no_results"]), idle, {"pairs": [], "decisions": {}}, hidden, hidden, hidden
        return
    state = new_review_state(pairs)
    labels = review_choices(state)
    yield (
        render_results(pairs, lang),
        idle,
        state,
        gr.update(choices=labels, value=labels[0] if labels else None, visible=True),
        gr.update(visible=True),
        gr.update(value=review_status(state, lang), visible=True),
    )


def record_review(lang, state, opportunity, action, rationale):
    """Persist one human decision in the Gradio session state."""
    updated = record_decision(state, opportunity, action, rationale)
    return updated, review_status(updated, lang)


def confirm_human_review(lang, state):
    """Block the report until every retrieved opportunity has been reviewed."""
    report, message = confirm_review(state, lang)
    if report is None:
        return "", message
    return report, message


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
    # GitHub creates the run a couple of seconds after the dispatch, so the
    # newest run may still be the previous one: only link it when it is fresh.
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


def build_ui():
    with gr.Blocks(title="Funding Finder", css=CSS) as demo:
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
            with gr.Tab("Search · Búsqueda"):
                title = gr.Markdown(LANG["en"]["title"])
                subtitle = gr.Markdown(LANG["en"]["subtitle"])
                with gr.Row():
                    country = gr.Dropdown(choices(COUNTRIES, "en"), value="any",
                                          label=LANG["en"]["country"])
                    sector = gr.Dropdown(choices(SECTORS, "en"), value="any",
                                         label=LANG["en"]["sector"])
                    beneficiary = gr.Dropdown(choices(BENEFICIARIES, "en"), value="any",
                                              label=LANG["en"]["beneficiary"])
                    funding_type = gr.Dropdown(choices(TYPES, "en"), value="any",
                                               label=LANG["en"]["type"])
                only_open = gr.Checkbox(value=True, label=LANG["en"]["open"])
                note = gr.Markdown(LANG["en"]["note"])
                button = gr.Button(LANG["en"]["button"], variant="primary")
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

                review_state = gr.State({"pairs": [], "decisions": {}})

                button.click(
                    run,
                    inputs=[lang, country, sector, beneficiary, funding_type, only_open],
                    outputs=[
                        results,
                        button,
                        review_state,
                        review_opportunity,
                        review_panel,
                        review_status_text,
                    ],
                    show_progress=False,
                )
                review_record_button.click(
                    record_review,
                    inputs=[
                        lang,
                        review_state,
                        review_opportunity,
                        review_action,
                        review_rationale,
                    ],
                    outputs=[review_state, review_status_text],
                )
                review_confirm_button.click(
                    confirm_human_review,
                    inputs=[lang, review_state],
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
            with gr.Tab("Pipeline", visible=False):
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

        def translate(code, file=None, theme="dark"):
            t = LANG[code]
            status, remove = _file_status(t, file)
            return (
                gr.update(value=t["title"]),
                gr.update(value=t["subtitle"]),
                gr.update(label=t["country"], choices=choices(COUNTRIES, code)),
                gr.update(label=t["sector"], choices=choices(SECTORS, code)),
                gr.update(label=t["beneficiary"], choices=choices(BENEFICIARIES, code)),
                gr.update(label=t["type"], choices=choices(TYPES, code)),
                gr.update(label=t["open"]),
                gr.update(value=t["note"]),
                gr.update(value=t["button"]),
                gr.update(value=t["chat_title"]),
                gr.update(value=t["chat_clear"]),
                gr.update(value=t["chat_doc_title"]),
                gr.update(value=t["chat_doc_subtitle"]),
                gr.update(value=t["chat_doc_help"]),
                gr.update(value=t["chat_intro"]),
                gr.update(placeholder=t["chat_placeholder"]),
                gr.update(value=t["chat_send"]),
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
                gr.update(value=t["pipeline_title"]),
                gr.update(value=t["pipeline_intro"]),
                gr.update(value=t["pipeline_settings_title"]),
                gr.update(value=t["pipeline_settings_info"]),
                gr.update(label=t["pipeline_password"]),
                gr.update(label=t["pipeline_limit"]),
                gr.update(value=t["pipeline_ingest_title"]),
                gr.update(value=t["pipeline_ingest_description"]),
                gr.update(value=t["pipeline_ingest"]),
                gr.update(value=t["pipeline_embed_title"]),
                gr.update(value=t["pipeline_embed_description"]),
                gr.update(value=t["pipeline_embed"]),
                gr.update(value=t["pipeline_status_title"]),
                gr.update(value=t["pipeline_status_description"]),
                gr.update(value=t["pipeline_refresh"]),
                gr.update(value=t["pipeline_warning"]),
                gr.update(value=t["pipeline_confirm"]),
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
            )

        lang.change(
            translate,
            inputs=[lang, chat_file, theme_mode],
            outputs=[title, subtitle, country, sector, beneficiary, funding_type,
                     only_open, note, button, chat_title, chat_clear, chat_doc_title,
                     chat_doc_subtitle, chat_doc_help, chat_intro, message, send,
                     chat_file, chat_file_status, chat_file_remove, theme_mode,
                     pipeline_title, pipeline_intro, pipeline_settings_title,
                     pipeline_settings_info, pipeline_password, pipeline_limit,
                     pipeline_ingest_title,
                     pipeline_ingest_description, ingest_button, pipeline_embed_title,
                     pipeline_embed_description, embed_button, pipeline_status_title,
                     pipeline_status_description, refresh_button, ingest_warning,
                     confirm_button, review_title, review_intro, review_opportunity,
                     review_action, review_rationale, review_record_button,
                     review_confirm_button],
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


def main():
    global COLLECTION, CLIENT
    from common import COLLECTION_NAME, embedding_function  # only exists in the Space repo

    CLIENT = OpenAI(
        base_url="https://openrouter.ai/api/v1",
        api_key=os.environ["OPENROUTER_API_KEY"],
        timeout=60,
    )
    COLLECTION = load_index(os.environ.get("COLLECTION", COLLECTION_NAME), embedding_function)
    build_ui().launch()


if __name__ == "__main__":
    main()
