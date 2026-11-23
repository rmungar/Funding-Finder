"""Model wrapper placeholder.

The walking skeleton deliberately makes **no model calls**: every pipeline
step uses mock data.  This module only fixes the interface that the real
implementation will satisfy, so the pipeline never depends on a provider.

Next iteration (Part 3 of the build guide):

* call ``litellm.completion()`` through a single ``call_model()`` function;
* keep a fallback chain of free-tier providers plus Ollama;
* retry rate limits with backoff and enforce a hard timeout;
* validate structured output with Pydantic and send one repair request;
* update ``RunState.usage`` and cache responses in ``data/cache/``.

Until then, :func:`call_model` fails loudly instead of silently returning fake
AI output that could be mistaken for a real result.
"""

from __future__ import annotations

from typing import Any


class LLMNotConfiguredError(RuntimeError):
    """Raised when a step asks for a model before the wrapper is implemented."""


def call_model(
    prompt: str,
    *,
    system: str | None = None,
    schema: dict[str, Any] | None = None,
    timeout: float = 30.0,
) -> dict[str, Any]:
    """Send a prompt to the configured model chain and return validated JSON.

    Parameters are intentionally provider-agnostic.  The real implementation
    must add the call and token counts to the active run state.
    """
    raise LLMNotConfiguredError(
        "The LLM wrapper is not connected yet. The walking skeleton runs on "
        "mock data; implement agent/llm.py in the next iteration."
    )
