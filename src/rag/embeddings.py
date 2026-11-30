"""Embedding model wrapper (``Qwen/Qwen3-Embedding-0.6B``).

The notebook loads the model with ``sentence-transformers`` and uses
``encode_query`` / ``encode_document``.  This wrapper keeps that behaviour,
normalizes the vectors (cosine distance) and exposes the tokenizer so the
chunker uses the same token boundaries as the model.
"""

from __future__ import annotations

import logging
from typing import Sequence

from . import config

log = logging.getLogger("rag.embeddings")


class EmbeddingError(RuntimeError):
    """Raised when the embedding model cannot be loaded or used."""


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
        ) or self._model.get_sentence_embedding_dimension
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
