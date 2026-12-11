"""HF Space entry point: UI + index loading.

Files (copy all six into the Space repo):
- app.py      this file: Gradio UI, index download, GPU slot, main()
- catalog.py  dropdown values (exact strings stored in the index)
- i18n.py     EN/FR UI strings, label -> value adapter
- pipeline.py trigger the GitHub Actions that rebuild the corpus and the index
- profile.py  PDF/TXT upload -> short English search query
- rag.py      metadata filters, retrieval, prompt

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
from rag import ask, make_chat_prompt, make_prompt, retrieve

INDEX_REPO = os.environ.get("INDEX_REPO", "carlosfr05/funding_finder_index")
MODEL = os.environ.get("MODEL", "openrouter/free")

COLLECTION = None  # set in main()
CLIENT = None

# Gradio < 4.44 has no `type` argument and wants [user, assistant] pairs; newer
# versions default to the messages format.  Decided when the component is built.
_MESSAGES = False


def _normalise(history):
    """An open browser tab can still send pairs from an older deployment."""
    if not _MESSAGES:
        return list(history or [])
    out = []
    for item in history or []:
        if isinstance(item, dict):
            out.append(item)
        elif isinstance(item, (list, tuple)) and len(item) == 2:
            out.append({"role": "user", "content": item[0]})
            out.append({"role": "assistant", "content": item[1]})
    return out


def _chatbot():
    global _MESSAGES
    try:
        component = gr.Chatbot(show_label=False, type="messages")
        _MESSAGES = True
    except TypeError:  # Gradio < 4.44 rejects `type`
        component = gr.Chatbot(show_label=False)
        _MESSAGES = False
    return component


def _turn(user, assistant):
    if _MESSAGES:
        return [{"role": "user", "content": user},
                {"role": "assistant", "content": assistant}]
    return [[user, assistant]]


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


def run(lang, country, sector, beneficiary, funding_type, only_open, file=None):
    t = LANG[lang]
    text, error = file_query(lang, file)
    if error:
        return error
    try:
        pairs = retrieve(COLLECTION, country, sector, beneficiary, funding_type, only_open,
                         text=text or None)
    except Exception as exc:  # index down, bad filter, empty collection
        return t["index_error"].format(err=f"{type(exc).__name__}: {exc}")
    if not pairs:
        return t["no_results"]
    return ask(CLIENT, MODEL, lang,
               make_prompt(lang, country, sector, beneficiary, funding_type, pairs))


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
                 make_chat_prompt(lang, question, pairs)) if pairs else t["no_results"]
    return history + _turn(message or t["chat_file_message"], answer), "", None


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
    with gr.Blocks(title="Funding Finder") as demo:
        lang = gr.Radio([("English", "en"), ("Français", "fr")], value="en",
                        show_label=False, container=False)
        with gr.Tabs():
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
                search_file = gr.File(label=LANG["en"]["file_label"],
                                      file_types=[".pdf", ".txt"], type="filepath")
                note = gr.Markdown(LANG["en"]["note"])
                button = gr.Button(LANG["en"]["button"], variant="primary")
                output = gr.Markdown(label=LANG["en"]["output"])

                button.click(
                    run,
                    inputs=[lang, country, sector, beneficiary, funding_type, only_open,
                            search_file],
                    outputs=output,
                )
            with gr.Tab("Chat"):
                chat_intro = gr.Markdown(LANG["en"]["chat_intro"])
                chatbot = _chatbot()
                message = gr.Textbox(show_label=False,
                                     placeholder=LANG["en"]["chat_placeholder"])
                chat_file = gr.File(label=LANG["en"]["file_label"],
                                    file_types=[".pdf", ".txt"], type="filepath")
                send = gr.Button(LANG["en"]["chat_send"], variant="primary")

                for trigger in (send.click, message.submit):
                    trigger(
                        chat_reply,
                        inputs=[lang, message, chatbot, chat_file],
                        outputs=[chatbot, message, chat_file],
                    )
            with gr.Tab("Pipeline"):
                pipeline_intro = gr.Markdown(LANG["en"]["pipeline_intro"])
                with gr.Row():
                    pipeline_password = gr.Textbox(
                        label=LANG["en"]["pipeline_password"], type="password")
                    pipeline_limit = gr.Textbox(label=LANG["en"]["pipeline_limit"])
                with gr.Row():
                    ingest_button = gr.Button(LANG["en"]["pipeline_ingest"],
                                              variant="primary")
                    embed_button = gr.Button(LANG["en"]["pipeline_embed"],
                                             variant="primary")
                    refresh_button = gr.Button(LANG["en"]["pipeline_refresh"])
                ingest_warning = gr.Markdown(visible=False)
                confirm_button = gr.Button(LANG["en"]["pipeline_confirm"], visible=False)
                pipeline_out = gr.Markdown()

                ingest_button.click(warn_ingest, inputs=lang,
                                    outputs=[ingest_warning, confirm_button])
                confirm_button.click(run_ingest,
                                     inputs=[lang, pipeline_password, pipeline_limit],
                                     outputs=[pipeline_out, ingest_warning, confirm_button])
                embed_button.click(run_embed,
                                   inputs=[lang, pipeline_password, pipeline_limit],
                                   outputs=pipeline_out)
                refresh_button.click(pipeline_report, inputs=lang, outputs=pipeline_out)

        def translate(code):
            t = LANG[code]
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
                gr.update(label=t["output"]),
                gr.update(value=t["chat_intro"]),
                gr.update(placeholder=t["chat_placeholder"]),
                gr.update(value=t["chat_send"]),
                gr.update(label=t["file_label"]),
                gr.update(label=t["file_label"]),
                gr.update(value=t["pipeline_intro"]),
                gr.update(label=t["pipeline_password"]),
                gr.update(label=t["pipeline_limit"]),
                gr.update(value=t["pipeline_ingest"]),
                gr.update(value=t["pipeline_embed"]),
                gr.update(value=t["pipeline_refresh"]),
                gr.update(value=t["pipeline_warning"]),
                gr.update(value=t["pipeline_confirm"]),
            )

        lang.change(
            translate,
            inputs=lang,
            outputs=[title, subtitle, country, sector, beneficiary, funding_type,
                     only_open, note, button, output, chat_intro, message, send,
                     search_file, chat_file, pipeline_intro, pipeline_password,
                     pipeline_limit, ingest_button, embed_button, refresh_button,
                     ingest_warning, confirm_button],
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
