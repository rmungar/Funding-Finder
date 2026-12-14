"""Embedding model wrappers.

``Embedder`` loads ``Qwen/Qwen3-Embedding-0.6B`` locally with
``sentence-transformers``.  ``RemoteEmbedder`` sends the same texts to an
OpenAI-compatible ``/embeddings`` endpoint (OpenRouter by default), so ingest and
search work on a machine without a GPU.  ``build_embedder`` picks one from
``RAG_EMBEDDING_BACKEND``.

Both classes expose ``encode_query``, ``encode_documents``, ``encode_ids`` and
``decode_ids``.  The remote one tokenizes with the regex tokenizer, so chunking
works without downloading the Qwen tokenizer.
"""

from __future__ import annotations

import logging
import time
from typing import Sequence

import requests

from . import config
from .chunking import RegexTokenizer

log = logging.getLogger("rag.embeddings")

_RETRY_STATUS = {408, 409, 429, 500, 502, 503, 504}


class EmbeddingError(RuntimeError):
    """Raised when the embedding model cannot be loaded or used."""


class EmbeddingRejectedError(EmbeddingError):
    """The provider refused the input itself (HTTP 422), e.g. content screening."""


class Embedder:
    """Lazy wrapper around a ``SentenceTransformer`` model."""

    def __init__(
        self,
        model_name: str | None = None,
        *,
        device: str | None = None,
        batch_size: int | None = None,
    ) -> None:
        self.model_name = model_name or config.embedding_model()
        self.batch_size = batch_size or config.embedding_batch_size()
        self.device = device or config.embedding_device()

        try:
            from sentence_transformers import SentenceTransformer
        except ImportError as exc:  # pragma: no cover - depends on the env
            raise EmbeddingError(
                "sentence-transformers is not installed. Run "
                "`pip install -r requirements.txt` (the RAG extra)."
            ) from exc

        log.info("Loading embedding model %s", self.model_name)
        kwargs: dict[str, object] = {}
        if self.device and self.device != "auto":
            kwargs["device"] = self.device
        try:
            self._model = SentenceTransformer(self.model_name, **kwargs)
        except Exception as exc:  # noqa: BLE001 - surface a clear message
            raise EmbeddingError(
                f"Could not load embedding model {self.model_name!r}: {exc}"
            ) from exc

        # sentence-transformers 5.7 renamed this method; support both.
        get_dimension = getattr(
            self._model, "get_embedding_dimension", None
        ) or self._model.get_embedding_dimension
        self.dimension: int = int(get_dimension())

    # Encoding ---------------------------------------------------------------

    def encode_documents(
        self,
        texts: Sequence[str],
        *,
        batch_size: int | None = None,
        show_progress_bar: bool = False,
    ):
        """Return L2-normalized document embeddings as a 2-D ``numpy`` array."""
        if not texts:
            import numpy as np

            return np.zeros((0, self.dimension), dtype="float32")
        return self._encode(
            list(texts),
            batch_size=batch_size,
            show_progress_bar=show_progress_bar,
            query=False,
        )

    def encode_query(self, text: str):
        """Return the L2-normalized embedding of one query."""
        instruction = config.query_instruction()
        prepared = f"{instruction}\n{text}" if instruction else text
        return self._encode([prepared], batch_size=1, show_progress_bar=False, query=True)[0]

    def _encode(
        self,
        texts: list[str],
        *,
        batch_size: int | None,
        show_progress_bar: bool,
        query: bool,
    ):
        method_name = "encode_query" if query else "encode_document"
        method = getattr(self._model, method_name, None)
        try:
            if method is not None:
                return method(
                    texts,
                    batch_size=batch_size or self.batch_size,
                    show_progress_bar=show_progress_bar,
                    normalize_embeddings=True,
                )
            return self._model.encode(
                texts,
                batch_size=batch_size or self.batch_size,
                show_progress_bar=show_progress_bar,
                normalize_embeddings=True,
            )
        except Exception as exc:  # noqa: BLE001 - wrap provider errors
            raise EmbeddingError(f"Embedding failed: {exc}") from exc

    # Tokenizer --------------------------------------------------------------

    def encode_ids(self, text: str) -> list[int]:
        """Token ids without special tokens (used by the chunker)."""
        tokenizer = self._model.tokenizer
        return list(tokenizer(text, add_special_tokens=False)["input_ids"])

    def decode_ids(self, ids: Sequence[int]) -> str:
        return str(self._model.tokenizer.decode(list(ids), skip_special_tokens=True))


class RemoteEmbedder:
    """OpenRouter (or any OpenAI-compatible) ``/embeddings`` client."""

    def __init__(
        self,
        model_name: str | None = None,
        *,
        api_base: str | None = None,
        api_key: str | None = None,
        batch_size: int | None = None,
        timeout: float = 120.0,
        max_retries: int = 3,
    ) -> None:
        self.model_name = model_name or config.embedding_model()
        self.api_base = (api_base or config.embedding_api_base()).rstrip("/")
        self.api_key = api_key if api_key is not None else config.embedding_api_key()
        if not self.api_key:
            raise EmbeddingError(
                "No embedding API key: set OPENROUTER_API_KEY (or "
                "RAG_EMBEDDING_API_KEY) in .env, or RAG_EMBEDDING_BACKEND=local."
            )
        self.batch_size = max(1, batch_size or config.embedding_batch_size())
        self.timeout = timeout
        self.max_retries = max(1, max_retries)
        self.dimension = 0
        self.rejected: list[str] = []  # texts the provider refused (HTTP 422)
        tokenizer = RegexTokenizer()
        self._encode, self._decode = tokenizer.encode, tokenizer.decode

    # Encoding ---------------------------------------------------------------

    def encode_documents(
        self,
        texts: Sequence[str],
        *,
        batch_size: int | None = None,
    ):
        """Return L2-normalized document embeddings as a 2-D ``numpy`` array."""
        return self._embed(
            list(texts),
            "document",
            batch_size=batch_size or self.batch_size,
        )

    def encode_query(self, text: str):
        """Return the L2-normalized embedding of one query."""
        return self._embed([text], "query", batch_size=1)[0]

    # Tokenizer --------------------------------------------------------------

    def encode_ids(self, text: str) -> list[str]:
        return self._encode(text)

    def decode_ids(self, ids: Sequence[str]) -> str:
        return self._decode(ids)

    # HTTP -------------------------------------------------------------------

    def _embed(
        self,
        texts: list[str],
        input_type: str,
        *,
        batch_size: int,
    ):
        import numpy as np

        if not texts:
            return np.zeros((0, self.dimension), dtype="float32")
        vectors: list[list[float] | None] = []
        for start in range(0, len(texts), batch_size):
            batch = texts[start : start + batch_size]
            if input_type == "document":
                vectors.extend(self._request_isolating(batch, input_type))
            else:
                # Queries must never be silently skipped.
                vectors.extend(self._request(batch, input_type))

        dim = next((len(v) for v in vectors if v is not None), self.dimension)
        if dim == 0:
            raise EmbeddingError(
                f"{self.model_name} rejected every input in this call."
            )
        # Rejected chunks become zero vectors so rows stay aligned with the
        # chunk metadata; they score 0 and are never retrieved.
        vectors = [v if v is not None else [0.0] * dim for v in vectors]

        array = np.asarray(vectors, dtype="float32")
        norms = np.linalg.norm(array, axis=1, keepdims=True)
        array /= np.maximum(norms, 1e-12)
        self.dimension = int(array.shape[1])
        return array

    def _request_isolating(self, texts: list[str], input_type: str):
        """Like ``_request``, but on a 422 bisect the batch to find bad inputs.

        Returns one entry per input; rejected inputs come back as ``None``.
        """
        try:
            return self._request(texts, input_type)
        except EmbeddingRejectedError as exc:
            if len(texts) == 1:
                log.warning(
                    "Skipping chunk rejected by the provider (%s): %r",
                    exc,
                    texts[0][:200],
                )
                self.rejected.append(texts[0])
                return [None]
            mid = len(texts) // 2
            return self._request_isolating(
                texts[:mid], input_type
            ) + self._request_isolating(texts[mid:], input_type)

    def _request(self, texts: list[str], input_type: str) -> list[list[float]]:
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        payload = {"model": self.model_name, "input": texts, "input_type": input_type}
        error = ""
        for attempt in range(1, self.max_retries + 1):
            response = None
            try:
                response = requests.post(
                    f"{self.api_base}/embeddings",
                    json=payload,
                    headers=headers,
                    timeout=self.timeout,
                )
            except requests.RequestException as exc:
                error = str(exc)
            else:
                if response.ok:
                    data = response.json().get("data") or []
                    if len(data) != len(texts):
                        raise EmbeddingError(
                            f"{self.model_name} returned {len(data)} vectors for "
                            f"{len(texts)} inputs."
                        )
                    # The API may answer out of order; `index` is authoritative.
                    ordered = sorted(data, key=lambda item: item.get("index", 0))
                    return [item["embedding"] for item in ordered]
                error = _response_error(response)
                if (
                    response.status_code == 429
                    and "free-models-per-day" in error.lower()
                ):
                    raise EmbeddingError(
                        f"Daily free-model quota exhausted for "
                        f"{self.model_name}: {error}"
                    )
                if response.status_code not in _RETRY_STATUS:
                    exc_type = (
                        EmbeddingRejectedError
                        if response.status_code == 422
                        else EmbeddingError
                    )
                    raise exc_type(
                        f"Embedding request failed for {self.model_name}: {error}"
                    )
            if attempt < self.max_retries:
                delay = _retry_delay(response, attempt)
                log.warning(
                    "Embedding attempt %s/%s failed (%s); retrying in %.1fs",
                    attempt,
                    self.max_retries,
                    error,
                    delay,
                )
                time.sleep(delay)
        raise EmbeddingError(
            f"Embedding request failed after {self.max_retries} attempts "
            f"({self.model_name}): {error}"
        )


def build_embedder(
    model_name: str | None = None,
    *,
    batch_size: int | None = None,
) -> Embedder | RemoteEmbedder:
    """Return the embedder selected by ``RAG_EMBEDDING_BACKEND``."""
    backend = config.embedding_backend()
    if backend == "local":
        return Embedder(model_name, batch_size=batch_size)
    if backend == "openrouter":
        return RemoteEmbedder(model_name, batch_size=batch_size)
    raise EmbeddingError(
        f"Unknown RAG_EMBEDDING_BACKEND={backend!r}; use 'openrouter' or 'local'."
    )


def _response_error(response) -> str:
    try:
        payload = response.json()
    except ValueError:
        return f"{response.status_code}: {response.text[:200]}"
    error = payload.get("error")
    message = error.get("message") if isinstance(error, dict) else error
    return f"{response.status_code}: {message or payload}"


def _retry_delay(response, attempt: int) -> float:
    if response is not None:
        retry_after = response.headers.get("Retry-After")
        if retry_after:
            try:
                return max(0.0, float(retry_after))
            except ValueError:
                pass
    return float(2 ** (attempt - 1))