"""Retrieval-Augmented Generation layer for Funding Finder.

The package mirrors the pipeline from ``Tutorial RAG.ipynb`` (Qwen3 embeddings
or free OpenRouter embeddings, 256-token chunks, Chroma with cosine distance,
BM25 + vector hybrid search and a grounded Spanish answer) but adapts it to the
project conventions:

* configuration is read from ``.env`` through :mod:`src.rag.config`;
* the corpus is the parquet published in the Hugging Face dataset
  ``Funding-finder/Funding_Finder_Dataset``;
* every hit keeps the opportunity metadata so the answer can cite the
  official call (title, organisation, URL and deadline).

Public entry points are :class:`src.rag.service.RagService` and the CLI
``python -m src.rag.cli``.
"""

from __future__ import annotations

__all__ = ["RagService"]


def __getattr__(name: str):  # pragma: no cover - lazy re-export
    if name == "RagService":
        from .service import RagService

        return RagService
    raise AttributeError(name)
