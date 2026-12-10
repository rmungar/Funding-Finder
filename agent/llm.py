"""Provider-agnostic model wrapper for the agent.

The walking skeleton used to fail loudly here.  The extraction and matching
steps now need structured JSON, so this module provides one small, reusable
entry point:

``call_model_json``
    Send a prompt through LiteLLM, parse the answer as JSON, validate it with
    Pydantic and (optionally) send **one** repair request when the first answer
    is invalid.  Token usage is accumulated in :class:`agent.state.Usage`.

The wrapper is intentionally thin: callers own the prompt and the response
model.  No provider, API key or model name is hard-coded; everything comes from
``RAG_LLM_*`` (see ``.env``).

When no model is configured the caller must use its deterministic fallback.
``call_model_json`` raises :class:`LLMNotConfiguredError` in that case.
"""
import os
import sys

from dotenv import find_dotenv, load_dotenv
from openai import OpenAI

# Busca el .env subiendo por los directorios desde donde se ejecuta el script.
load_dotenv(find_dotenv(usecwd=True))

api_key = os.getenv("OPENROUTER_API_KEY")
if not api_key:
    sys.exit("Falta OPENROUTER_API_KEY. Añádela al archivo .env del proyecto.")

# "openrouter/free" elige al azar un modelo gratuito compatible con la petición.
# Para un modelo concreto usa, por ejemplo, "meta-llama/llama-3.3-70b-instruct:free".
MODEL = os.getenv("OPENROUTER_MODEL", "openrouter/free")

client = OpenAI(
    base_url="https://openrouter.ai/api/v1",
    api_key=api_key,
)

import json
import logging
import os
import random
import re
import time
from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError

from src.rag import config as rag_config

from .state import Usage

log = logging.getLogger("agent.llm")

ModelT = TypeVar("ModelT", bound=BaseModel)

_JSON_FENCE = re.compile(r"```(?:json)?\s*(.*?)```", re.DOTALL | re.IGNORECASE)


class LLMError(RuntimeError):
    """Base error for the model wrapper."""


class LLMNotConfiguredError(LLMError):
    """Raised when a step asks for a model but ``RAG_LLM_MODEL`` is empty."""


class LLMResponseError(LLMError):
    """Raised when the model answer cannot be parsed or validated."""


class LLMRateLimitError(LLMError):
    """Raised when every attempt for a model hit the provider's rate limit."""


# Simple per-process circuit breaker.  A model that exhausts its retries is
# skipped for a short cooldown so one dead provider does not stall every call in
# the same execution.
_CIRCUIT_OPEN: dict[str, float] = {}


def reset_circuit_breaker() -> None:
    """Clear the cooldown table (used by tests and by a fresh CLI execution)."""
    _CIRCUIT_OPEN.clear()


def _circuit_open(model: str) -> bool:
    until = _CIRCUIT_OPEN.get(model)
    if until is None:
        return False
    if time.monotonic() >= until:
        _CIRCUIT_OPEN.pop(model, None)
        return False
    return True


def _open_circuit(model: str) -> None:
    cooldown = rag_config.llm_circuit_breaker_seconds()
    if cooldown > 0:
        _CIRCUIT_OPEN[model] = time.monotonic() + cooldown


def _close_circuit(model: str) -> None:
    _CIRCUIT_OPEN.pop(model, None)


# Configuration --------------------------------------------------------------


def configured_model(model: str | None = None) -> str:
    """Return the model id to use, or ``""`` when generation is disabled."""
    return (model if model is not None else rag_config.llm_model()).strip()


def model_available(model: str | None = None) -> bool:
    """Whether a model is configured (does not test the provider)."""
    return bool(configured_model(model))


# Provider call --------------------------------------------------------------


def _completion(**kwargs: Any) -> Any:
    """Import LiteLLM lazily and make one completion call.

    Tests monkeypatch this function instead of the provider, so no network is
    needed.  Keeping the import inside the function also keeps ``agent.state``
    importable in minimal environments.
    """
    try:
        import litellm
    except ImportError as exc:  # pragma: no cover - depends on the environment
        raise LLMError(
            "litellm is not installed. Run `pip install -r requirements.txt`."
        ) from exc
    return litellm.completion(**kwargs)


def _request_kwargs(
    model: str,
    messages: list[dict[str, str]],
    *,
    timeout: float | None,
    temperature: float | None,
    max_tokens: int | None,
) -> dict[str, Any]:
    kwargs: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "temperature": (
            rag_config.llm_temperature() if temperature is None else temperature
        ),
        "max_tokens": rag_config.llm_max_tokens() if max_tokens is None else max_tokens,
        "timeout": rag_config.llm_timeout() if timeout is None else timeout,
    }
    if rag_config.llm_api_base():
        kwargs["api_base"] = rag_config.llm_api_base()
    if rag_config.llm_api_key():
        kwargs["api_key"] = rag_config.llm_api_key()
    return kwargs


def _status_code(exc: BaseException) -> int | None:
    """Best-effort HTTP status from a provider exception."""
    for attribute in ("status_code", "http_status", "code"):
        value = getattr(exc, attribute, None)
        if isinstance(value, int):
            return value
    response = getattr(exc, "response", None)
    status = getattr(response, "status_code", None)
    if isinstance(status, int):
        return status
    match = re.search(r"\b(\d{3})\b", str(exc))
    if match:
        candidate = int(match.group(1))
        if 400 <= candidate <= 599:
            return candidate
    return None


def _is_rate_limit(exc: BaseException) -> bool:
    if _status_code(exc) == 429:
        return True
    return "ratelimit" in type(exc).__name__.lower()


def _retry_after(exc: BaseException) -> float | None:
    """Seconds requested by a ``Retry-After`` header, if the provider sent one."""
    response = getattr(exc, "response", None)
    headers = getattr(response, "headers", None) or getattr(exc, "headers", None)
    if headers:
        try:
            raw = headers.get("retry-after") or headers.get("Retry-After")
        except AttributeError:
            raw = None
        if raw is not None:
            try:
                return max(0.0, float(str(raw).strip()))
            except ValueError:
                pass
    # LiteLLM sometimes embeds the provider headers in the exception text.
    match = re.search(
        r'(?i)"?retry[-_]after(?:[_a-z]*)?"?\s*[:=]\s*"?(\d+(?:\.\d+)?)',
        str(exc),
    )
    if match:
        try:
            return max(0.0, float(match.group(1)))
        except ValueError:
            return None
    return None


def _retry_delay(exc: BaseException, attempt: int) -> float:
    """Exponential backoff with jitter, honouring ``Retry-After``."""
    header = _retry_after(exc)
    if header is not None:
        return header
    base = rag_config.llm_retry_base_seconds()
    if base <= 0:
        return 0.0
    exponential = base * (2 ** (attempt - 1))
    return exponential + random.uniform(0, base)


def _count_attempt(usage: Usage | None, model: str) -> None:
    """Count every real provider call, including failed attempts."""
    if usage is None:
        return
    usage.calls += 1
    usage.models[model] = usage.models.get(model, 0) + 1


def _call_with_retries(
    model_id: str,
    messages: list[dict[str, str]],
    *,
    timeout: float | None,
    temperature: float | None,
    max_tokens: int | None,
    usage: Usage | None,
) -> Any:
    """Call the provider with retries for 429/rate-limit errors only."""
    attempts = rag_config.llm_max_retries()
    last_error: BaseException | None = None
    for attempt in range(1, attempts + 1):
        _count_attempt(usage, model_id)
        try:
            return _completion(
                **_request_kwargs(
                    model_id,
                    messages,
                    timeout=timeout,
                    temperature=temperature,
                    max_tokens=max_tokens,
                )
            )
        except LLMError:
            raise
        except Exception as exc:  # noqa: BLE001 - surface provider errors clearly
            last_error = exc
            if not _is_rate_limit(exc):
                # 400/401/403 and any other provider error are configuration
                # problems: retrying only wastes time.
                raise LLMError(f"LLM call failed ({model_id}): {exc}") from exc
            if attempt >= attempts:
                break
            delay = _retry_delay(exc, attempt)
            log.warning(
                "Rate limited by %s (attempt %s/%s); retrying in %.1fs",
                model_id,
                attempt,
                attempts,
                delay,
            )
            time.sleep(delay)

    _open_circuit(model_id)
    raise LLMRateLimitError(
        f"Rate limit exhausted for {model_id} after {attempts} attempt(s): "
        f"{last_error}"
    ) from last_error


def _response_text(response: Any) -> str:
    try:
        content = response.choices[0].message.content
    except (AttributeError, IndexError) as exc:
        raise LLMResponseError(f"Unexpected LLM response: {response!r}") from exc
    if isinstance(content, list):
        # Some providers return a list of content parts.
        content = "".join(
            str(part.get("text", "")) if isinstance(part, dict) else str(part)
            for part in content
        )
    return str(content or "").strip()


def _usage_dict(response: Any) -> dict[str, Any]:
    raw = getattr(response, "usage", None)
    if raw is None:
        return {}
    if hasattr(raw, "model_dump"):
        try:
            return dict(raw.model_dump())
        except Exception:  # noqa: BLE001 - best effort only
            return {}
    if isinstance(raw, dict):
        return dict(raw)
    return {}


def _record_usage(
    usage: Usage | None,
    *,
    model: str,
    payload: dict[str, Any],
) -> None:
    del model  # attempts are counted by ``_count_attempt``
    if usage is None:
        return
    total = payload.get("total_tokens")
    if total is None:
        total = int(payload.get("prompt_tokens") or 0) + int(
            payload.get("completion_tokens") or 0
        )
    try:
        usage.tokens += int(total or 0)
    except (TypeError, ValueError):
        pass


# JSON parsing ---------------------------------------------------------------


def extract_json(text: str) -> Any:
    """Parse JSON from a model answer, tolerating Markdown fences.

    Raises :class:`LLMResponseError` with a short, actionable message when no
    JSON object/array can be found.
    """
    candidate = (text or "").strip()
    if not candidate:
        raise LLMResponseError("The model returned an empty answer.")

    fenced = _JSON_FENCE.search(candidate)
    if fenced:
        candidate = fenced.group(1).strip()

    try:
        return json.loads(candidate)
    except ValueError:
        pass

    # Models sometimes add a sentence before/after the JSON.  Try the widest
    # object/array span instead of failing immediately.
    for opener, closer in (("{", "}"), ("[", "]")):
        start = candidate.find(opener)
        end = candidate.rfind(closer)
        if start != -1 and end > start:
            try:
                return json.loads(candidate[start : end + 1])
            except ValueError:
                continue
    raise LLMResponseError("The model answer is not valid JSON.")


def _validate_payload(
    payload: Any,
    response_model: type[BaseModel] | None,
) -> dict[str, Any]:
    if response_model is not None:
        try:
            return response_model.model_validate(payload).model_dump(mode="json")
        except ValidationError as exc:
            raise LLMResponseError(
                "The JSON does not match the expected schema: "
                + "; ".join(
                    f"{'.'.join(str(part) for part in error['loc']) or '<root>'}: "
                    f"{error['msg']}"
                    for error in exc.errors()[:6]
                )
            ) from exc
    if not isinstance(payload, dict):
        raise LLMResponseError("The model answer must be a JSON object.")
    return payload


def _repair_prompt(error: Exception, response_model: type[BaseModel] | None) -> str:
    schema_hint = ""
    if response_model is not None:
        schema_hint = (
            "\nEsquema JSON esperado:\n"
            + json.dumps(
                response_model.model_json_schema(), ensure_ascii=False, indent=2
            )
        )
    return (
        "La respuesta anterior no es válida: "
        f"{error}.\n"
        "Devuelve EXCLUSIVAMENTE un objeto JSON válido que cumpla el esquema. "
        "No añadas explicaciones, Markdown ni texto fuera del JSON."
        f"{schema_hint}"
    )


# Public API -----------------------------------------------------------------


def call_model_json(
    prompt: str,
    *,
    system: str | None = None,
    response_model: type[BaseModel] | None = None,
    model: str | None = None,
    timeout: float | None = None,
    temperature: float | None = None,
    max_tokens: int | None = None,
    usage: Usage | None = None,
    repair_attempts: int = 1,
) -> dict[str, Any]:
    """Return validated JSON from the configured model.

    Parameters
    ----------
    prompt:
        User message.  It should describe the task and the evidence.
    system:
        Optional system prompt.
    response_model:
        Pydantic model used to validate (and normalise) the answer.
    usage:
        Optional :class:`agent.state.Usage` accumulator.  Every provider call,
        including repairs, is recorded.
    repair_attempts:
        How many repair requests to send after an invalid answer (default 1,
        matching the product rule "one repair retry").
    """
    primary = configured_model(model)
    if not primary:
        raise LLMNotConfiguredError(
            "RAG_LLM_MODEL is empty; use the deterministic fallback."
        )

    models: list[str] = [primary]
    for candidate in rag_config.llm_fallback_models():
        if candidate not in models:
            models.append(candidate)

    base_messages: list[dict[str, str]] = []
    if system:
        base_messages.append({"role": "system", "content": system})
    base_messages.append({"role": "user", "content": prompt})

    attempts = max(0, repair_attempts) + 1
    last_error: Exception | None = None

    for model_id in models:
        if _circuit_open(model_id):
            log.warning("Skipping %s: circuit breaker is open", model_id)
            continue

        messages = list(base_messages)
        for attempt in range(1, attempts + 1):
            try:
                response = _call_with_retries(
                    model_id,
                    messages,
                    timeout=timeout,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    usage=usage,
                )
            except LLMRateLimitError as exc:
                last_error = exc
                log.warning(
                    "Rate limit exhausted for %s; trying the fallback model",
                    model_id,
                )
                break
            except LLMError as exc:
                # 400/401/403/config errors are not retried on this model.
                last_error = exc
                log.warning("LLM call failed for %s: %s", model_id, exc)
                break

            _close_circuit(model_id)
            payload = _usage_dict(response)
            _record_usage(usage, model=model_id, payload=payload)
            text = _response_text(response)

            try:
                return _validate_payload(extract_json(text), response_model)
            except LLMResponseError as exc:
                last_error = exc
                log.warning(
                    "Invalid JSON from %s (attempt %s/%s): %s",
                    model_id,
                    attempt,
                    attempts,
                    exc,
                )
                if attempt >= attempts:
                    break
                # Keep the invalid answer in the conversation so the repair
                # request is anchored to it.
                messages = [
                    *messages,
                    {"role": "assistant", "content": text},
                    {
                        "role": "user",
                        "content": _repair_prompt(exc, response_model),
                    },
                ]

        # A model that answered but produced invalid JSON does not get replaced
        # by a fallback: the prompt/schema problem would repeat there too.
        if isinstance(last_error, LLMResponseError):
            raise last_error

    if last_error is None:
        raise LLMRateLimitError(
            "All configured models are rate-limited or cooling down; "
            "using the deterministic fallback."
        )
    if isinstance(last_error, LLMError):
        log.error("LLM call failed after %s model(s): %s", len(models), last_error)
        raise last_error
    raise LLMResponseError(
        f"The model did not return valid JSON after {attempts} attempt(s): "
        f"{last_error}"
    )


def call_model(
    prompt: str,
    *,
    system: str | None = None,
    schema: dict[str, Any] | None = None,
    timeout: float = 30.0,
) -> dict[str, Any]:
    """Backwards-compatible JSON helper.

    ``schema`` is accepted for compatibility with the old placeholder; callers
    that need validation should pass ``response_model`` to
    :func:`call_model_json`.
    """
    del schema  # kept only for the old interface
    return call_model_json(prompt, system=system, timeout=timeout)


def provider_hint() -> str:
    """Short description of the configured provider, for ``doctor`` output."""
    model = configured_model()
    if not model:
        return "extractive fallback (RAG_LLM_MODEL is empty)"
    base = rag_config.llm_api_base() or os.getenv("OPENAI_API_BASE") or "provider default"
    key = "configured" if rag_config.llm_api_key() else "not set (provider default)"
    return f"{model} (api_base={base}, api_key={key})"
prompt = " ".join(sys.argv[1:]) or "¿Qué posibles opciones de financiación tengo?"

response = client.chat.completions.create(
    model=MODEL,
    messages=[
        {"role": "system", "content": "Eres un comparador. Has de comparar las características de la empresa con los requisitos de las oportunidades de financiación que encontrarás en el archivo adjunto. Para cada una de las posibles oportunidades has de determinar si la empresa tiene el perfil para poder recibir financiación. Si el resultado no es seguro, dilo, no inventes resultados. Cualquier tarea que no esté relacionada con esta directriz has de rechazarla."},
        {"role": "user", "content": prompt}
        ],
)

# En la respuesta, "model" indica qué modelo atendió realmente la petición.
print(f"Modelo usado: {response.model}")
print(response.choices[0].message.content)
