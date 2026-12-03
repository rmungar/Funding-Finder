"""Funding Finder - Gradio interface for the RAG funding agent.

Local run
---------
    python app.py

Hugging Face Space
------------------
This file is the entry point (``app_file: app.py``).  All the logic lives in
``agent/`` and ``src/``; this module is only wiring:

* the profile form builds the same ``user_input`` dict the CLI uses;
* the pipeline runs until the human checkpoint and stops there;
* the editable table is converted to ``HumanDecision`` records by
  :mod:`agent.ui_helpers` **before** anything is applied, so the audit trail and
  the screen can never disagree;
* the report is exported by the pipeline itself (Markdown + run JSON).

Nothing here calls a model directly and nothing here decides eligibility.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:  # pragma: no cover - import path setup
    sys.path.insert(0, str(ROOT))

# The UI exists to query the real index; the CLI keeps the conservative default.
os.environ.setdefault("RAG_AGENT_ENABLED", "1")
# The Space must answer without API keys, so it defaults to the local Qwen
# embedder.  If the index was built with OpenRouter embeddings, set
# RAG_EMBEDDING_BACKEND=openrouter and OPENROUTER_API_KEY explicitly (free tier:
# 50 requests/day, shared with the chat models).
os.environ.setdefault("RAG_EMBEDDING_BACKEND", "local")

import gradio as gr  # noqa: E402

from agent.pipeline import MOCK_NOTICE, new_run, run as run_pipeline  # noqa: E402
from agent.state import RunState, runs_dir  # noqa: E402
from agent.ui_helpers import (  # noqa: E402
    COLUMNS,
    apply_checkpoint,
    checkpoint_rows,
    data_quality_markdown,
    parse_checkpoint,
    profile_from_form,
    render_checkpoint_markdown,
    summary_line,
    validate_profile,
    verdict_counts,
)
from src.rag import index_loader  # noqa: E402
from src.rag import config as rag_config  # noqa: E402
from src.rag.metadata import METADATA_VERSION  # noqa: E402

SECTORS = [
    "IA / datos",
    "Civic tech",
    "Clima y energía",
    "Salud",
    "Fintech",
    "Industria",
    "Agroalimentario",
    "Otro",
]
STAGES = ["idea", "pre-seed", "seed", "serie A", "otra"]

EXAMPLE_PROFILE = {
    "description": (
        "Plataforma que ayuda a pequeños municipios a publicar y reutilizar "
        "datos públicos, empezando por las rutas de recogida de residuos. "
        "Equipo de dos fundadores, constituida hace 8 meses, sin financiación "
        "pública previa."
    ),
    "sector": "Civic tech",
    "stage": "pre-seed",
    "location": "Valencia, España",
    "budget": "150.000 €",
}

CSS = """
.ff-hero {margin-bottom: 0.2rem}
.ff-small {font-size: 0.85rem; opacity: 0.8}
/* The Soft theme paints block labels as pills; keep them quiet. */
.block-label, label > span, label span {background: transparent !important}
/* The Gradio footer is fixed: keep the last button reachable. */
.gradio-container {padding-bottom: 4rem}
"""

THEME = gr.themes.Soft(primary_hue="indigo").set(
    block_title_background_fill="transparent",
    block_title_text_color="*body_text_color",
)

HEADER_MD = """
# 🔎 Funding Finder

**Encuentra financiación pública sin adivinar la elegibilidad.**
Describe tu startup: el agente busca convocatorias reales, extrae sus requisitos,
los compara con tu perfil y te deja una lista corta con la cita de cada criterio.
**Tú revisas, corriges y decides.**
"""

SIDEBAR_MD = """
### Qué hace y qué no hace

- Busca en un índice de convocatorias de **BDNS (España)**, **EU Funding &
  Tenders** y **ayudas francesas**.
- Extrae los requisitos con su **cita literal y su enlace**.
- Marca cada criterio como *aparece cumplido*, *dudoso* o *aparece no cumplido*.

**No** decide si cumples los requisitos, no rellena solicitudes y no garantiza
financiación. Un `met` solo se marca cuando hay evidencia en la convocatoria y
apoyo en tu perfil; si falta algo, queda como `unclear`.

### Sin coste
Modelos gratuitos y respuestas deterministas: el agente funciona **sin claves
de API**. No hay servicios de pago en la ejecución.

### Privacidad
El perfil se usa para la búsqueda y se guarda en el registro de la ejecución.
No introduzcas datos personales sensibles.
"""

CHECKPOINT_HELP_MD = """
### Tu revisión

Edita **Veredicto**, **Nota del revisor**, **Incluir** y **Racionalidad** en la tabla.
Las columnas `ID` y `Convocatoria y criterio` son contexto: no se pueden cambiar
(el texto original y su cita son la prueba). La lectura del agente, con cada cita
y su enlace, está en el desplegable de abajo.

- `Veredicto`: `Cumple`, `Dudoso` o `No cumple`.
- `Nota del revisor`: tu comentario; no sustituye a la lectura del agente.
- `Incluir`: deja la convocatoria en la lista corta final.
- `Racionalidad`: **obligatoria si cambias algo**. Va al informe como registro
  de tu criterio.

Cuando confirmes, el informe se genera con tus decisiones dentro.
"""


# Index helpers --------------------------------------------------------------


def index_markdown(info: dict | None = None) -> str:
    """Render the index health badge (offline and cheap)."""
    info = info or index_loader.describe()
    if not info.get("present"):
        return (
            "**Índice:** no disponible todavía. "
            f"Se descargará de `{info.get('repo')}` al empezar una búsqueda."
        )
    chunks = info.get("chunks")
    chunks_text = f"{int(chunks):,} fragmentos".replace(",", ".") if chunks else "índice local"
    model = info.get("model") or "modelo desconocido"
    created = info.get("created_at") or "fecha desconocida"
    text = f"**Índice:** {chunks_text} · `{model}` · indexado {created}"
    index_backend = info.get("backend")
    active_backend = rag_config.embedding_backend()
    if index_backend and index_backend != active_backend:
        text += (
            f"\n\n> ⚠️ El índice se construyó con el backend `{index_backend}` "
            f"pero la app usa `{active_backend}`. Define "
            f"`RAG_EMBEDDING_BACKEND={index_backend}` o reconstruye el índice."
        )
    metadata_version = info.get("metadata_version")
    try:
        metadata_ready = (
            metadata_version is not None
            and int(metadata_version) >= METADATA_VERSION
        )
    except (TypeError, ValueError):
        metadata_ready = False
    if not metadata_ready:
        text += (
            "\n\n> ⚠️ Este índice no tiene los metadatos v2 que usan los filtros "
            "exactos (ubicación, sector, importe, plazo). La búsqueda sigue "
            "funcionando en modo semántico. Reconstruye con "
            "`python -m src.rag.cli ingest --rebuild` para activarlos."
        )
    return text


def warm_start(progress=gr.Progress()) -> str:
    """Download the index once per container, then report its health."""
    info = index_loader.ensure_index(
        progress=lambda fraction, message: progress(fraction, desc=message)
    )
    if info.get("status") in {"missing", "error"}:
        return f"**Índice:** no disponible. {info.get('detail', '')}"
    return index_markdown(index_loader.describe())


# Payload helpers ------------------------------------------------------------

VIEWS = ("form", "checkpoint", "report", "error")


def _payload(
    state: RunState | None,
    *,
    view: str,
    form_error: str = "",
    checkpoint_md: str | None = None,
    checkpoint_rows_value=None,
    checkpoint_summary: str = "",
    checkpoint_error: str = "",
    report_md: str = "",
    report_quality: str = "",
    md_file: str | None = None,
    json_file: str | None = None,
    error_md: str = "",
):
    """Build the tuple expected by every handler (see ``OUTPUTS``)."""
    return (
        state,
        form_error,
        gr.update(visible=view == "form"),
        gr.update(visible=view == "checkpoint"),
        gr.update(visible=view == "report"),
        gr.update(visible=view == "error"),
        checkpoint_md if checkpoint_md is not None else gr.update(),
        checkpoint_rows_value if checkpoint_rows_value is not None else gr.update(),
        checkpoint_summary or gr.update(),
        checkpoint_error or gr.update(),
        report_md or gr.update(),
        report_quality or gr.update(),
        md_file,
        json_file,
        error_md or gr.update(),
    )


def _checkpoint_payload(state: RunState, *, error: str = "", keep_table: bool = False):
    return _payload(
        state,
        view="checkpoint",
        checkpoint_md=render_checkpoint_markdown(state),
        checkpoint_rows_value=gr.update() if keep_table else checkpoint_rows(state),
        checkpoint_summary=summary_line(state),
        checkpoint_error=error,
    )


def _report_payload(state: RunState):
    markdown = str(state.output.get("markdown") or "_El informe no se generó._")
    markdown_path = state.output.get("markdown_path")
    json_path = (
        str(Path(markdown_path).with_suffix(".json"))
        if markdown_path
        else str(runs_dir() / f"{state.run_id}.json")
    )
    banner = ""
    if state.data_mode == "mock":
        banner = (
            "> ⚠️ **Datos sintéticos.** El índice no estaba disponible y este "
            "informe usa convocatorias de demostración.\n\n"
        )
    elif state.data_mode == "rag":
        banner = "> ✅ **Datos reales** del índice de convocatorias.\n\n"
    return _payload(
        state,
        view="report",
        report_md=banner + markdown,
        report_quality=data_quality_markdown(state),
        md_file=markdown_path,
        json_file=json_path,
    )


def _error_payload(state: RunState):
    details = "\n".join(f"- {error}" for error in state.errors) or "- Error desconocido."
    body = (
        "## La búsqueda se ha detenido\n\n"
        f"{details}\n\n"
    )
    if state.rag_error:
        body += f"**RAG:** {state.rag_error}\n\n"
    if state.extraction_error:
        body += f"**Extracción:** {state.extraction_error}\n\n"
    body += (
        "Puedes reintentar desde el mismo paso; el estado parcial está guardado. "
        "Si el índice no está disponible, marca la casilla de datos sintéticos "
        "en el formulario para ver el flujo completo con datos de demostración."
    )
    return _payload(state, view="error", error_md=body)


def _dispatch(state: RunState):
    if state.status == "waiting_for_human":
        return _checkpoint_payload(state)
    if state.status == "done":
        return _report_payload(state)
    if state.status == "error":
        return _error_payload(state)
    # Anything else means the run stopped mid-step: never lose it silently.
    return _payload(
        state,
        view="error",
        error_md=(
            f"### La ejecución quedó pendiente en el paso `{state.step}`\n\n"
            "Pulsa **Reintentar** para continuar."
        ),
    )


# Handlers -------------------------------------------------------------------


def on_start(
    description: str,
    sector: str,
    stage: str,
    location: str,
    budget: str,
    allow_mock: bool,
    progress=gr.Progress(),
):
    """Validate the profile, make sure the index exists and run the pipeline."""
    profile = profile_from_form(description, sector, stage, location, budget)
    problems = validate_profile(profile)
    if problems:
        return _payload(
            None,
            view="form",
            form_error="**Revisa el formulario:**\n\n"
            + "\n".join(f"- {problem}" for problem in problems),
        )

    progress(0.02, desc="Comprobando el índice…")
    info = index_loader.ensure_index(
        progress=lambda fraction, message: progress(0.02 + fraction * 0.13, desc=message)
    )
    if info.get("status") in {"missing", "error"} and not allow_mock:
        return _payload(
            None,
            view="form",
            form_error=(
                "**El índice de convocatorias no está disponible.**\n\n"
                f"{info.get('detail', '')}\n\n"
                "Puedes marcar *«Permitir datos sintéticos»* para ver el flujo "
                "completo con datos de demostración."
            ),
        )

    progress(0.2, desc="Buscando convocatorias para tu perfil…")
    state = new_run(profile, strict_rag=not allow_mock)
    progress(0.35, desc="Extrayendo requisitos y comparándolos con el perfil…")
    state = run_pipeline(state)
    progress(1.0, desc="Listo")
    return _dispatch(state)


def on_confirm(state: RunState | None, table, progress=gr.Progress()):
    """Read the reviewer's table, validate it, apply it and finish the run."""
    if state is None:
        return _payload(None, view="form", form_error="No hay una búsqueda activa.")

    result = parse_checkpoint(state, table)
    if not result.ok:
        # Keep the edits on screen: only the error message changes.
        return _checkpoint_payload(
            state,
            error="**Revisa estos puntos antes de confirmar:**\n\n"
            + "\n".join(f"- {error}" for error in result.errors),
            keep_table=True,
        )

    if not any(
        result.included.get(item.id, item.included) for item in state.items
    ):
        return _checkpoint_payload(
            state,
            error=(
                "- Has excluido todas las convocatorias. Deja al menos una en la "
                "lista corta para generar el informe."
            ),
            keep_table=True,
        )

    progress(0.5, desc="Aplicando tus decisiones…")
    try:
        state = apply_checkpoint(state, result)
    except Exception as exc:  # noqa: BLE001 - the UI must never die
        state.status = "error"
        state.errors.append(f"checkpoint: {exc}")
        return _error_payload(state)
    progress(1.0, desc="Informe generado")
    return _dispatch(state)


def on_retry(state: RunState | None, progress=gr.Progress()):
    """Resume from the failed step instead of starting over."""
    if state is None:
        return _payload(None, view="form")
    state.status = "running"
    progress(0.1, desc=f"Reintentando {state.step}…")
    state = run_pipeline(state)
    progress(1.0, desc="Listo")
    return _dispatch(state)


def on_new():
    return _payload(None, view="form")


def on_load_example():
    return (
        EXAMPLE_PROFILE["description"],
        EXAMPLE_PROFILE["sector"],
        EXAMPLE_PROFILE["stage"],
        EXAMPLE_PROFILE["location"],
        EXAMPLE_PROFILE["budget"],
    )


def metrics_markdown(state: RunState | None) -> str:
    if state is None:
        return ""
    counts = verdict_counts(state)
    included = len([item for item in state.items if item.included])
    return (
        f"### Informe · `run {state.run_id}`\n\n"
        f"| Convocatorias incluidas | ✅ Aparece cumplido | ❓ Dudoso | ❌ No cumplido |\n"
        f"|---|---|---|---|\n"
        f"| {included} de {len(state.items)} | {counts['met']} | "
        f"{counts['unclear']} | {counts['not_met']} |"
    )


# Layout ---------------------------------------------------------------------

with gr.Blocks(title="Funding Finder", theme=THEME, css=CSS) as demo:
    state: gr.State = gr.State(None)

    gr.Markdown(HEADER_MD, elem_classes="ff-hero")
    index_status = gr.Markdown("_Comprobando el índice…_", elem_classes="ff-small")

    with gr.Sidebar(label="Cómo funciona", open=False):
        gr.Markdown(SIDEBAR_MD)

    # 1. Profile ------------------------------------------------------------
    with gr.Column(visible=True) as view_form:
        with gr.Row():
            with gr.Column(scale=2):
                description = gr.Textbox(
                    label="¿Qué hace tu startup?",
                    placeholder=(
                        "Producto, cliente, problema, tracción y lo que afecte a la "
                        "elegibilidad: antigüedad de la empresa, equipo, "
                        "financiación previa…"
                    ),
                    lines=5,
                )
            with gr.Column(scale=1):
                sector = gr.Dropdown(SECTORS, value=SECTORS[0], label="Sector")
                stage = gr.Dropdown(STAGES, value=STAGES[1], label="Etapa")
                location = gr.Textbox(
                    label="Ubicación",
                    placeholder="Valencia, España",
                )
                budget = gr.Textbox(
                    label="¿Cuánta financiación necesitas?",
                    placeholder="150.000 €",
                )
        with gr.Row():
            allow_mock = gr.Checkbox(
                label="Permitir datos sintéticos si el índice no está disponible",
                value=False,
                info=(
                    "Si lo dejas desmarcado, una caída del índice detiene la "
                    "búsqueda en vez de mostrar convocatorias inventadas."
                ),
            )
        form_error = gr.Markdown("")
        with gr.Row():
            start_btn = gr.Button("Buscar financiación", variant="primary", scale=3)
            example_btn = gr.Button("Cargar ejemplo", scale=1)

    # 2. Human checkpoint ---------------------------------------------------
    with gr.Column(visible=False) as view_checkpoint:
        checkpoint_summary = gr.Markdown("")
        checkpoint_error = gr.Markdown("")
        gr.Markdown(CHECKPOINT_HELP_MD)
        checkpoint_df = gr.Dataframe(
            headers=COLUMNS,
            datatype=["str", "str", "str", "str", "bool", "str"],
            type="array",
            interactive=True,
            wrap=True,
            label="Revisa cada criterio",
            column_widths=["125px", "34%", "115px", "18%", "115px", "17%"],
        )
        with gr.Row():
            confirm_btn = gr.Button(
                "Confirmar y generar el informe", variant="primary", scale=3
            )
            cancel_btn = gr.Button("Empezar de nuevo", scale=1)
        with gr.Accordion(
            "Lectura del agente: evidencias y fuentes (solo lectura)", open=False
        ):
            checkpoint_md = gr.Markdown("")

    # 3. Report -------------------------------------------------------------
    with gr.Column(visible=False) as view_report:
        report_metrics = gr.Markdown("")
        report_md = gr.Markdown("")
        with gr.Accordion("Calidad de los datos de esta ejecución", open=False):
            report_quality = gr.Markdown("")
        with gr.Row():
            md_file = gr.File(label="Informe (Markdown)", interactive=False)
            json_file = gr.File(label="Registro de auditoría (JSON)", interactive=False)
        new_btn = gr.Button("Nueva búsqueda")

    # 4. Error --------------------------------------------------------------
    with gr.Column(visible=False) as view_error:
        error_md = gr.Markdown("")
        with gr.Row():
            retry_btn = gr.Button("Reintentar", variant="primary")
            error_new_btn = gr.Button("Empezar de nuevo")

    # Wiring ----------------------------------------------------------------
    OUTPUTS = [
        state,
        form_error,
        view_form,
        view_checkpoint,
        view_report,
        view_error,
        checkpoint_md,
        checkpoint_df,
        checkpoint_summary,
        checkpoint_error,
        report_md,
        report_quality,
        md_file,
        json_file,
        error_md,
    ]

    demo.load(warm_start, inputs=None, outputs=[index_status], show_progress="minimal")
    start_btn.click(
        on_start,
        inputs=[description, sector, stage, location, budget, allow_mock],
        outputs=OUTPUTS,
        show_progress="full",
    )
    confirm_btn.click(
        on_confirm,
        inputs=[state, checkpoint_df],
        outputs=OUTPUTS,
        show_progress="full",
    )
    retry_btn.click(on_retry, inputs=[state], outputs=OUTPUTS)
    new_btn.click(on_new, inputs=None, outputs=OUTPUTS)
    cancel_btn.click(on_new, inputs=None, outputs=OUTPUTS)
    error_new_btn.click(on_new, inputs=None, outputs=OUTPUTS)
    example_btn.click(
        on_load_example,
        inputs=None,
        outputs=[description, sector, stage, location, budget],
    )

    # The metrics line lives outside OUTPUTS (it is decorative): refresh it when
    # the report is shown.
    state.change(metrics_markdown, inputs=[state], outputs=[report_metrics])


if __name__ == "__main__":  # pragma: no cover - exercised by Gradio
    demo.queue(default_concurrency_limit=1)
    demo.launch(
        server_name=os.getenv("GRADIO_SERVER_NAME", "0.0.0.0"),
        server_port=int(os.getenv("GRADIO_SERVER_PORT", os.getenv("PORT", "7860"))),
        show_error=True,
    )
