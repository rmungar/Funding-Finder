"""Hybrid retrieval: dense vectors + BM25.

The notebook concatenated the vector results and the BM25 results, removing
duplicates.  In production that order is brittle, so the default is Reciprocal
Rank Fusion (``RAG_USE_RRF=false`` restores the notebook behaviour).  Both
searches honour the same metadata filter, so a filter such as
``{"source": "bdns"}`` cannot leak keyword-only results from another source.
"""

from __future__ import annotations

import logging
import re
import unicodedata
from collections import OrderedDict
from datetime import date
from typing import Any, Sequence

from . import config
from .embeddings import Embedder, RemoteEmbedder
from .schema import SearchHit
from .store import VectorStore
from .text import any_phrase, contains_phrase

log = logging.getLogger("rag.retriever")

# Same token pattern as the notebook, plus accent folding so "subvención" and
# "subvencion" match in BM25.
_TOKEN = re.compile(r"\d+(?:[.,]\d+)+|\w+", re.UNICODE)


def tokenize(text: str) -> list[str]:
    """Lowercase, accent-folded tokens for BM25."""
    normalized = unicodedata.normalize("NFKD", text.lower())
    ascii_text = "".join(char for char in normalized if not unicodedata.combining(char))
    return _TOKEN.findall(ascii_text)


def _compare(value: Any, operator: str, target: Any) -> bool:
    try:
        if operator == "$eq":
            return value == target
        if operator == "$ne":
            return value != target
        if operator == "$in":
            return value in target
        if operator == "$nin":
            return value not in target
        if operator == "$gt":
            return value is not None and value > target
        if operator == "$gte":
            return value is not None and value >= target
        if operator == "$lt":
            return value is not None and value < target
        if operator == "$lte":
            return value is not None and value <= target
    except TypeError:
        return False
    return False


def matches(metadata: dict[str, Any], where: dict[str, Any] | None) -> bool:
    """Evaluate a Chroma-style ``where`` clause against one metadata dict.

    Supports ``$and``, ``$or`` and the comparison operators Chroma accepts.  It
    is used to apply the *same* filter to the BM25 corpus.
    """
    if not where:
        return True
    for key, condition in where.items():
        if key == "$and":
            if not all(matches(metadata, part) for part in condition):
                return False
        elif key == "$or":
            if not any(matches(metadata, part) for part in condition):
                return False
        elif isinstance(condition, dict):
            if not all(
                _compare(metadata.get(key), operator, target)
                for operator, target in condition.items()
            ):
                return False
        elif metadata.get(key) != condition:
            return False
    return True


def _is_expired(metadata: dict[str, Any], today: date) -> bool:
    deadline = metadata.get("deadline")
    return bool(deadline) and str(deadline) < today.isoformat()


def _combine_where(
    base: dict[str, Any] | None,
    extra: dict[str, Any] | None,
) -> dict[str, Any] | None:
    """Combine two Chroma ``where`` clauses with ``$and``.

    Chroma accepts a single operator key at the top level, so
    ``{"source": "bdns", "is_active": True}`` must become
    ``{"$and": [{"source": "bdns"}, {"is_active": True}]}``.
    """
    if not base:
        return extra or None
    if not extra:
        return base
    return {"$and": [base, extra]}


class HybridRetriever:
    """Vector + BM25 retriever over the indexed opportunities."""

    def __init__(
        self,
        store: VectorStore,
        embedder: Embedder | RemoteEmbedder,
        *,
        use_rrf: bool | None = None,
        rrf_k: int | None = None,
        candidate_k: int | None = None,
    ) -> None:
        self.store = store
        self.embedder = embedder
        self.use_rrf = config.use_rrf() if use_rrf is None else use_rrf
        self.rrf_k = rrf_k or config.rrf_k()
        self.candidate_k = candidate_k or config.candidate_k()
        self._bm25 = None
        self._corpus_ids: list[str] = []
        self._corpus_texts: list[str] = []
        self._corpus_meta: list[dict[str, Any]] = []
        # Query embeddings are reused across filter relaxations and repeated
        # searches.  With a remote backend this avoids one HTTP request per
        # attempt; with the local model it skips a redundant forward pass.
        self._query_cache: OrderedDict[str, Any] = OrderedDict()
        self._query_cache_size = config.query_embedding_cache_size()
        self.query_cache_hits = 0

    # Index ------------------------------------------------------------------

    def _ensure_bm25(self) -> None:
        if self._bm25 is not None:
            return
        try:
            from rank_bm25 import BM25Okapi
        except ImportError as exc:  # pragma: no cover - depends on the env
            raise RuntimeError(
                "rank-bm25 is not installed. Run `pip install -r requirements.txt`."
            ) from exc

        corpus = self.store.all_documents()
        self._corpus_ids = corpus["ids"]
        self._corpus_texts = corpus["documents"]
        self._corpus_meta = corpus["metadatas"]
        self._bm25 = BM25Okapi([tokenize(text) for text in self._corpus_texts])
        log.debug("BM25 index ready with %s chunks", len(self._corpus_ids))

    def invalidate(self) -> None:
        """Drop the in-memory BM25 index (call after re-ingesting)."""
        self._bm25 = None
        self._corpus_ids = []
        self._corpus_texts = []
        self._corpus_meta = []

    def clear_query_cache(self) -> None:
        """Forget cached query embeddings (for example after a model swap)."""
        self._query_cache.clear()
        self.query_cache_hits = 0

    # Search -----------------------------------------------------------------

    def search(
        self,
        query: str,
        *,
        k: int | None = None,
        where: dict[str, Any] | None = None,
        active_only: bool = True,
        contains: dict[str, str] | None = None,
        contains_any: dict[str, Sequence[str]] | None = None,
    ) -> list[SearchHit]:
        """Return the best ``k`` chunks for ``query``.

        Parameters
        ----------
        where:
            Chroma metadata filter, e.g. ``{"source": "bdns"}``.
        active_only:
            Drop calls that were already closed when the index was built and
            calls whose deadline has passed since then.
        contains:
            Case-insensitive substring filters applied to the candidate pool;
            every field must match (AND across fields).
        contains_any:
            Case-insensitive substring filters where at least one value per
            field must match (OR inside a field, AND across fields).  Used by
            the automatic sector/beneficiary extraction, which works with
            synonyms such as "IA" or "pyme".
        """
        query = (query or "").strip()
        if not query:
            raise ValueError("query must not be empty")

        k = k or config.top_k()
        candidate_k = max(k, self.candidate_k)
        if contains or contains_any:
            # Exact post-filters can discard most of the initial pool, so ask
            # the vector and BM25 stages for a wider candidate set.
            expanded = k * config.filter_candidate_multiplier()
            candidate_k = max(
                candidate_k,
                min(config.filter_candidate_max(), expanded),
            )
        effective_where = _combine_where(
            where, {"is_active": True} if active_only else None
        )

        vector_hits = self._vector_search(query, candidate_k, effective_where)
        keyword_hits = self._keyword_search(query, candidate_k, effective_where)

        vector_hits = self._post_filter(
            vector_hits, contains, contains_any, active_only
        )
        keyword_hits = self._post_filter(
            keyword_hits, contains, contains_any, active_only
        )

        hits = self._fuse(vector_hits, keyword_hits)
        return hits[:k]

    def _query_embedding(self, query: str) -> Any:
        """Return a cached query embedding, computing it at most once.

        The cache key includes the optional Qwen instruction so changing
        ``RAG_QUERY_INSTRUCTION`` cannot reuse vectors built with another
        prefix.  It is an in-memory LRU: no vectors are persisted.
        """
        key = f"{config.query_instruction()}\x00{query}"
        cached = self._query_cache.get(key)
        if cached is not None:
            self.query_cache_hits += 1
            self._query_cache.move_to_end(key)
            return cached

        embedding = self.embedder.encode_query(query)
        self._query_cache[key] = embedding
        if len(self._query_cache) > self._query_cache_size:
            self._query_cache.popitem(last=False)
        return embedding

    def _vector_search(
        self,
        query: str,
        candidate_k: int,
        where: dict[str, Any],
    ) -> list[dict[str, Any]]:
        embedding = self._query_embedding(query)
        return self.store.query(
            embedding, n_results=candidate_k, where=where or None
        )

    def _keyword_search(
        self,
        query: str,
        candidate_k: int,
        where: dict[str, Any],
    ) -> list[dict[str, Any]]:
        self._ensure_bm25()
        assert self._bm25 is not None
        scores = self._bm25.get_scores(tokenize(query))
        ranked = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)

        hits: list[dict[str, Any]] = []
        for index in ranked:
            if len(hits) >= candidate_k:
                break
            if scores[index] <= 0:
                break
            metadata = self._corpus_meta[index]
            if not matches(metadata, where or None):
                continue
            hits.append(
                {
                    "id": self._corpus_ids[index],
                    "text": self._corpus_texts[index],
                    "metadata": metadata,
                    "similarity": None,
                    "bm25": float(scores[index]),
                }
            )
        return hits

    @staticmethod
    def _post_filter(
        hits: list[dict[str, Any]],
        contains: dict[str, str] | None,
        contains_any: dict[str, Sequence[str]] | None,
        active_only: bool,
    ) -> list[dict[str, Any]]:
        today = date.today()
        filtered: list[dict[str, Any]] = []
        for hit in hits:
            metadata = hit.get("metadata") or {}
            if active_only and _is_expired(metadata, today):
                continue
            if contains and not all(
                contains_phrase(str(metadata.get(field, "")), needle)
                for field, needle in contains.items()
            ):
                continue
            if contains_any and not all(
                any_phrase(str(metadata.get(field, "")), needles)
                for field, needles in contains_any.items()
            ):
                continue
            filtered.append(hit)
        return filtered

    def _fuse(
        self,
        vector_hits: list[dict[str, Any]],
        keyword_hits: list[dict[str, Any]],
    ) -> list[SearchHit]:
        merged: dict[str, SearchHit] = {}

        if self.use_rrf:
            for rank, hit in enumerate(vector_hits, start=1):
                entry = merged.setdefault(
                    hit["id"],
                    SearchHit(
                        id=hit["id"],
                        text=hit["text"],
                        metadata=hit["metadata"],
                    ),
                )
                entry.vector_rank = rank
                entry.similarity = hit.get("similarity")
                entry.score += 1.0 / (self.rrf_k + rank)
            for rank, hit in enumerate(keyword_hits, start=1):
                entry = merged.setdefault(
                    hit["id"],
                    SearchHit(
                        id=hit["id"],
                        text=hit["text"],
                        metadata=hit["metadata"],
                    ),
                )
                entry.keyword_rank = rank
                entry.score += 1.0 / (self.rrf_k + rank)
        else:
            # Notebook behaviour: vector results first, then keyword results.
            for rank, hit in enumerate(vector_hits, start=1):
                merged[hit["id"]] = SearchHit(
                    id=hit["id"],
                    text=hit["text"],
                    metadata=hit["metadata"],
                    similarity=hit.get("similarity"),
                    vector_rank=rank,
                    score=float(hit.get("similarity") or 0.0),
                )
            for rank, hit in enumerate(keyword_hits, start=1):
                if hit["id"] in merged:
                    merged[hit["id"]].keyword_rank = rank
                    continue
                merged[hit["id"]] = SearchHit(
                    id=hit["id"],
                    text=hit["text"],
                    metadata=hit["metadata"],
                    keyword_rank=rank,
                    score=0.0,
                )

        return sorted(merged.values(), key=lambda hit: hit.score, reverse=True)
