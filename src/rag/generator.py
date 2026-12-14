"""Answer generation with LiteLLM, plus a deterministic extractive fallback.

The notebook calls an OpenAI-compatible endpoint with ``temperature=0`` and a
short Spanish system prompt.  Here the model is provider-agnostic (LiteLLM) and
configured through ``.env``.  When ``RAG_LLM_MODEL`` is empty the service still
works: it returns the retrieved calls in a grounded, citable format, which
makes the index testable without API keys.
"""

from __future__ import annotations

import logging
import re
import unicodedata
from datetime import date
from typing import Any, Sequence

from . import config
from .prompts import EXTRACTIVE_HEADER, SYSTEM_PROMPT
from .schema import SearchHit

log = logging.getLogger("rag.generator")


_LANGUAGE_WORDS = {
    "es": {
        "como", "cuando", "donde", "cuanto", "cuáles", "cuales", "ayudas",
        "subvenciones", "convocatorias", "puedo", "para", "sobre", "empresa",
    },
    "fr": {
        "bonjour", "comment", "quand", "où", "combien", "quelles", "aides",
        "subventions", "appels", "entreprise", "pour", "quoi",
    },
    "en": {
        "hello", "how", "when", "where", "which", "what", "grants",
        "funding", "calls", "can", "for", "company", "about",
    },
    "de": {
        "wie", "wann", "wo", "welche", "was", "förderung", "subventionen",
        "ausschreibungen", "unternehmen", "für",
    },
    "it": {
        "come", "quando", "dove", "quale", "quali", "quante", "sovvenzioni",
        "bandi", "azienda", "per",
    },
    "pt": {
        "como", "quando", "onde", "quais", "quanto", "subsídios", "subvenções",
        "concursos", "empresa", "para",
    },
}


def detect_language(question: str) -> str:
    """Best-effort language detection for deterministic responses."""
    text = unicodedata.normalize("NFKC", question or "").casefold()
    words = set(re.findall(r"[^\W\d_]+", text, flags=re.UNICODE))
    scores = {
        code: len(words & vocabulary)
        for code, vocabulary in _LANGUAGE_WORDS.items()
    }
    best = max(scores, key=scores.get)
    if scores[best] == 0:
        if re.search(r"[а-я]", text):
            return "ru"
        if re.search(r"[一-龯]", text):
            return "zh"
        if re.search(r"[ぁ-ゖァ-ヿ]", text):
            return "ja"
        if re.search(r"[가-힣]", text):
            return "ko"
        return "en"
    return best


def _no_answer_text(language: str) -> str:
    return {
        "es": "No encuentro la respuesta en las convocatorias indexadas.",
        "fr": "Je ne trouve pas la réponse dans les appels indexés.",
        "de": "Ich finde die Antwort nicht in den indexierten Förderaufrufen.",
        "it": "Non trovo la risposta nei bandi indicizzati.",
        "pt": "Não encontro a resposta nos concursos indexados.",
    }.get(language, "I cannot find the answer in the indexed funding calls.")


def _extractive_header(language: str) -> str:
    return {
        "es": "No hay un modelo de generación configurado, así que devuelvo las convocatorias más relevantes recuperadas del índice:",
        "fr": "Aucun modèle de génération n’est configuré ; voici les appels les plus pertinents récupérés dans l’index:",
        "de": "Es ist kein Generierungsmodell konfiguriert; daher liste ich die relevantesten Aufrufe aus dem Index:",
        "it": "Non è configurato alcun modello di generazione; quindi elenco i bandi più pertinenti recuperati dall'indice:",
        "pt": "Nenhum modelo de geração está configurado; portanto, listo os concursos mais relevantes recuperados do índice:",
    }.get(language, "No generation model is configured, so I am listing the most relevant calls retrieved from the index:")


def _field_labels(language: str) -> tuple[str, str, str, str]:
    return {
        "es": ("Plazo", "Importe", "Sectores", "Extracto"),
        "fr": ("Date limite", "Montant", "Secteurs", "Extrait"),
        "de": ("Frist", "Betrag", "Bereiche", "Auszug"),
        "it": ("Scadenza", "Importo", "Settori", "Estratto"),
        "pt": ("Prazo", "Montante", "Setores", "Excerto"),
    }.get(language, ("Deadline", "Amount", "Sectors", "Excerpt"))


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
    language = detect_language(question)
    if not model:
        return _extractive_answer(hits, language=language), None, {}
    if not hits:
        return _no_answer_text(language), model, {}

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
                    hits,
                    language=language,
                    header=(
                        RATE_LIMIT_HEADER.format(model=model)
                        if language == "es"
                        else f"The configured model ({model}) was rate limited (429). The retrieved calls are shown below."
                    ),
                ),
                None,
                {},
            )
        log.warning("LLM call failed (%s): %s; using the extractive answer", model, exc)
        return (
            _extractive_answer(
                hits,
                language=language,
                header=(
                    GENERATION_ERROR_HEADER.format(model=model)
                    if language == "es"
                    else f"The configured model ({model}) did not return a usable answer. The retrieved calls are shown below."
                ),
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
                hits,
                language=language,
                header=(
                    GENERATION_ERROR_HEADER.format(model=model)
                    if language == "es"
                    else f"The configured model ({model}) did not return a usable answer. The retrieved calls are shown below."
                ),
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
    hits: Sequence[SearchHit],
    *,
    language: str = "es",
    header: str | None = None,
) -> str:
    """Grounded fallback: list the best calls with their metadata."""
    if not hits:
        return _no_answer_text(language)

    if header is None:
        header = _extractive_header(language)

    lines = [header, ""]
    deadline_label, amount_label, sectors_label, excerpt_label = _field_labels(language)
    for number, hit in enumerate(hits, start=1):
        meta = hit.metadata
        title = meta.get("title") or hit.id
        organization = meta.get("organization") or "organismo no indicado"
        lines.append(f"**{number}. {title}** — {organization}")
        if meta.get("deadline"):
            lines.append(f"- {deadline_label}: {meta['deadline']}")
        if meta.get("amount_text"):
            amount = " ".join(
                str(part)
                for part in (meta.get("amount_text"), meta.get("currency"))
                if part
            )
            lines.append(f"- {amount_label}: {amount}")
        if meta.get("sectors"):
            lines.append(f"- {sectors_label}: {meta['sectors']}")
        if meta.get("url"):
            link_label = {
                "es": "Enlace",
                "fr": "Lien",
                "de": "Link",
                "it": "Link",
                "pt": "Link",
            }.get(language, "URL")
            lines.append(f"- {link_label}: {meta['url']}")
        excerpt = " ".join(hit.text.split())
        if len(excerpt) > 400:
            excerpt = excerpt[:397].rstrip() + "..."
        lines.append(f"- {excerpt_label}: {excerpt}")
        lines.append("")
    return "\n".join(lines).strip()
