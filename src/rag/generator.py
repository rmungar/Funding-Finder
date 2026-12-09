"""Answer generation with LiteLLM, plus a deterministic extractive fallback.

The notebook calls an OpenAI-compatible endpoint with ``temperature=0`` and a
short Spanish system prompt.  Here the model is provider-agnostic (LiteLLM) and
configured through ``.env``.  When ``RAG_LLM_MODEL`` is empty the service still
works: it returns the retrieved calls in a grounded, citable format, which
makes the index testable without API keys.
"""

from __future__ import annotations

import logging
from datetime import date
from typing import Any, Sequence

from . import config
from .prompts import EXTRACTIVE_HEADER, SYSTEM_PROMPT
from .schema import SearchHit

log = logging.getLogger("rag.generator")


class GenerationError(RuntimeError):
    """Raised when the LLM call fails."""


RATE_LIMIT_HEADER = (
    "El modelo configurado ({model}) no respondió por límite de peticiones "
    "(429). Se muestran las convocatorias recuperadas sin redacción."
)
GENERATION_ERROR_HEADER = (
    "El modelo configurado ({model}) no devolvió una respuesta utilizable; "
    "se muestran las convocatorias recuperadas sin redacción."
)


def _is_rate_limit(exc: BaseException) -> bool:
    if "ratelimit" in type(exc).__name__.lower():
        return True
    status = getattr(exc, "status_code", None)
    if status == 429:
        return True
    return "429" in str(exc)


def build_context(hits: Sequence[SearchHit]) -> str:
    """Render the retrieved chunks with the metadata needed for citations."""
    blocks: list[str] = []
    for number, hit in enumerate(hits, start=1):
        meta = hit.metadata
        title = meta.get("title") or hit.id
        organization = meta.get("organization") or "organismo no indicado"
        details: list[str] = []
        if meta.get("deadline"):
            details.append(f"plazo: {meta['deadline']}")
        if meta.get("amount_text"):
            amount = " ".join(
                str(part)
                for part in (meta.get("amount_text"), meta.get("currency"))
                if part
            )
            details.append(f"importe: {amount}")
        if meta.get("url"):
            details.append(str(meta["url"]))
        header = f"[{number}] {title} — {organization}"
        if details:
            header += "\n" + " | ".join(details)
        blocks.append(f"{header}\nTexto: {hit.text}")
    return "\n\n".join(blocks)


def generate(
    question: str,
    hits: Sequence[SearchHit],
    *,
    model: str | None = None,
) -> tuple[str, str | None, dict[str, Any]]:
    """Return ``(answer, model, usage)`` for the question and its evidence."""
    # ``RAG_ANSWER_MODEL`` is the stage-specific override; it falls back to
    # ``RAG_LLM_MODEL`` and an explicit empty value disables generation.
    model = model if model is not None else config.answer_model()
    if not model:
        return _extractive_answer(hits), None, {}
    if not hits:
        return "No encuentro la respuesta en las convocatorias indexadas.", model, {}

    context = build_context(hits)
    today = date.today().isoformat()
    user_prompt = (
        f"Fecha de hoy: {today}\n\n"
        f"FRAGMENTOS:\n{context}\n\n"
        f"PREGUNTA: {question}"
    )

    try:
        import litellm
    except ImportError as exc:  # pragma: no cover - depends on the env
        raise GenerationError(
            "litellm is not installed. Run `pip install -r requirements.txt`."
        ) from exc

    kwargs: dict[str, Any] = {
        "model": model,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": config.llm_temperature(),
        "max_tokens": config.llm_max_tokens(),
        "timeout": config.llm_timeout(),
    }
    if config.llm_api_base():
        kwargs["api_base"] = config.llm_api_base()
    if config.llm_api_key():
        kwargs["api_key"] = config.llm_api_key()

    try:
        response = litellm.completion(**kwargs)
    except Exception as exc:  # noqa: BLE001 - free models rate-limit often
        # Free OpenRouter models answer 429/empty fairly often; a grounded
        # extractive answer beats failing the whole question.
        if _is_rate_limit(exc):
            log.warning(
                "LLM call rate limited (%s): %s; using the extractive answer",
                model,
                exc,
            )
            return (
                _extractive_answer(
                    hits, header=RATE_LIMIT_HEADER.format(model=model)
                ),
                None,
                {},
            )
        log.warning("LLM call failed (%s): %s; using the extractive answer", model, exc)
        return (
            _extractive_answer(
                hits, header=GENERATION_ERROR_HEADER.format(model=model)
            ),
            None,
            {},
        )

    try:
        answer = (response.choices[0].message.content or "").strip()
    except (AttributeError, IndexError) as exc:
        raise GenerationError(f"Unexpected LLM response: {response!r}") from exc
    if not answer:
        log.warning("LLM %s returned an empty answer; using the extractive answer", model)
        return (
            _extractive_answer(
                hits, header=GENERATION_ERROR_HEADER.format(model=model)
            ),
            None,
            {},
        )

    usage: dict[str, Any] = {}
    raw_usage = getattr(response, "usage", None)
    if raw_usage is not None:
        if hasattr(raw_usage, "model_dump"):
            usage = raw_usage.model_dump()
        elif isinstance(raw_usage, dict):
            usage = dict(raw_usage)
    return answer, model, usage


def _extractive_answer(
    hits: Sequence[SearchHit], *, header: str = EXTRACTIVE_HEADER
) -> str:
    """Grounded fallback: list the best calls with their metadata."""
    if not hits:
        return "No encuentro la respuesta en las convocatorias indexadas."

    lines = [header, ""]
    for number, hit in enumerate(hits, start=1):
        meta = hit.metadata
        title = meta.get("title") or hit.id
        organization = meta.get("organization") or "organismo no indicado"
        lines.append(f"**{number}. {title}** — {organization}")
        if meta.get("deadline"):
            lines.append(f"- Plazo: {meta['deadline']}")
        if meta.get("amount_text"):
            amount = " ".join(
                str(part)
                for part in (meta.get("amount_text"), meta.get("currency"))
                if part
            )
            lines.append(f"- Importe: {amount}")
        if meta.get("sectors"):
            lines.append(f"- Sectores: {meta['sectors']}")
        if meta.get("url"):
            lines.append(f"- Enlace: {meta['url']}")
        excerpt = " ".join(hit.text.split())
        if len(excerpt) > 400:
            excerpt = excerpt[:397].rstrip() + "..."
        lines.append(f"- Extracto: {excerpt}")
        lines.append("")
    return "\n".join(lines).strip()
