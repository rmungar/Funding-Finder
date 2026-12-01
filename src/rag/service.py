"""High-level RAG service used by the CLI and the agent pipeline.

Example
-------
>>> from src.rag import RagService
>>> service = RagService()
>>> answer = service.ask("¿Hay ayudas para una startup de IA en Valencia?")
>>> print(answer.answer)
"""

from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import config
from .embeddings import Embedder, RemoteEmbedder, build_embedder
from .generator import generate
from .retriever import HybridRetriever
from .schema import Citation, RagAnswer, SearchHit
from .store import VectorStore

log = logging.getLogger("rag.service")


class RagService:
    """Search and answer questions over the indexed funding opportunities.

    The embedder, the Chroma store and the BM25 index are created lazily so
    importing the module (for example from the Streamlit app) stays cheap.
    """

    def __init__(
        self,
        *,
        index_dir: str | Path | None = None,
        collection: str | None = None,
        embedding_model: str | None = None,
        llm_model: str | None = None,
    ) -> None:
        self.index_dir = Path(index_dir or config.index_dir())
        self.collection = collection or config.collection_name()
        self.embedding_model = embedding_model or config.embedding_model()
        self.llm_model = llm_model if llm_model is not None else config.llm_model()
        self._embedder: Embedder | RemoteEmbedder | None = None
        self._store: VectorStore | None = None
        self._retriever: HybridRetriever | None = None

    # Lazy components --------------------------------------------------------

    @property
    def embedder(self) -> Embedder | RemoteEmbedder:
        if self._embedder is None:
            self._embedder = build_embedder(self.embedding_model)
        return self._embedder

    @property
    def store(self) -> VectorStore:
        if self._store is None:
            self._store = VectorStore(self.index_dir, self.collection)
        return self._store

    @property
    def retriever(self) -> HybridRetriever:
        if self._retriever is None:
            self._retriever = HybridRetriever(self.store, self.embedder)
        return self._retriever

    # API --------------------------------------------------------------------

    def search(
        self,
        query: str,
        *,
        k: int | None = None,
        where: dict[str, Any] | None = None,
        active_only: bool = True,
        contains: dict[str, str] | None = None,
    ) -> list[SearchHit]:
        """Return the most relevant chunks for ``query``."""
        return self.retriever.search(
            query,
            k=k,
            where=where,
            active_only=active_only,
            contains=contains,
        )

    def ask(
        self,
        question: str,
        *,
        k: int | None = None,
        where: dict[str, Any] | None = None,
        active_only: bool = True,
        contains: dict[str, str] | None = None,
    ) -> RagAnswer:
        """Retrieve evidence and generate a grounded, cited answer."""
        hits = self.search(
            question,
            k=k,
            where=where,
            active_only=active_only,
            contains=contains,
        )
        # Retrieval works on chunks, so the same call can appear several times.
        # The answer should mention each opportunity once, with its best chunk.
        hits = _unique_by_opportunity(hits)
        answer, model, usage = generate(question, hits, model=self.llm_model)
        return RagAnswer(
            question=question,
            answer=answer,
            citations=_citations(hits),
            hits=hits,
            model=model,
            grounded=bool(hits),
            usage=usage,
        )

    def stats(self) -> dict[str, Any]:
        """Return index health information (used by the CLI and the UI)."""
        manifest_path = self.index_dir / "manifest.json"
        manifest: dict[str, Any] = {}
        warnings: list[str] = []
        if manifest_path.is_file():
            try:
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            except ValueError:
                log.warning("Ignoring malformed manifest at %s", manifest_path)
                warnings.append(
                    "manifest.json is malformed; index age and model cannot be verified."
                )
        else:
            warnings.append(
                "manifest.json is missing; rebuild the index with `ingest --rebuild`."
            )

        count = 0
        error: str | None = None
        try:
            count = self.store.count()
        except Exception as exc:  # noqa: BLE001 - stats must never crash the UI
            error = str(exc)
            warnings.append(f"The vector store could not be read: {exc}")

        created_at = manifest.get("created_at")
        age_days: float | None = None
        if created_at:
            try:
                created = datetime.fromisoformat(str(created_at))
                if created.tzinfo is None:
                    created = created.replace(tzinfo=timezone.utc)
                age_days = round(
                    (datetime.now(timezone.utc) - created).total_seconds()
                    / 86400,
                    2,
                )
            except ValueError:
                warnings.append(
                    f"manifest.created_at is not a valid ISO date: {created_at!r}."
                )

        max_age = config.index_max_age_days()
        index_stale = age_days is None or age_days > max_age
        if age_days is None:
            warnings.append(
                "The index age is unknown; freshness cannot be confirmed."
            )
        elif index_stale:
            warnings.append(
                f"The index is {age_days:.1f} days old (limit: {max_age} days). "
                "Reindex after the weekly ingestion."
            )

        if count == 0 and not error:
            warnings.append(
                "The index has no chunks. Run `python -m src.rag.cli ingest`."
            )
        if manifest:
            total = manifest.get("total_chunks")
            if total is not None and int(total) != count:
                warnings.append(
                    f"manifest.total_chunks={total} but the store has {count}; "
                    "the index may be partially written."
                )
            recorded_model = manifest.get("embedding_model")
            if recorded_model and recorded_model != self.embedding_model:
                warnings.append(
                    f"manifest model {recorded_model!r} differs from the "
                    f"configured model {self.embedding_model!r}."
                )
            recorded_dimension = manifest.get("dimension")
            if recorded_dimension is None:
                warnings.append("manifest.dimension is missing.")

        return {
            "index_dir": str(self.index_dir),
            "collection": self.collection,
            "chunks": count,
            "embedding_model": manifest.get("embedding_model", self.embedding_model),
            "dimension": manifest.get("dimension"),
            "llm_model": self.llm_model or None,
            "manifest": manifest or None,
            "created_at": created_at,
            "index_age_days": age_days,
            "index_max_age_days": max_age,
            "index_stale": index_stale,
            "warnings": warnings,
            "error": error,
        }

    def doctor(self, *, probe: bool = True) -> dict[str, Any]:
        """Run the health checks used by ``python -m src.rag.cli doctor``.

        ``probe`` runs a tiny search, which loads the embedding model.  Set it
        to ``False`` for a cheap manifest/store check (used by tests).
        """
        stats = self.stats()
        checks: list[dict[str, Any]] = []

        def add(name: str, ok: bool, detail: str) -> None:
            checks.append({"name": name, "ok": ok, "detail": detail})

        add(
            "index_exists",
            bool(stats.get("chunks")),
            f"{stats.get('chunks')} chunks at {stats.get('index_dir')}",
        )
        add(
            "manifest",
            bool(stats.get("manifest")),
            "manifest.json present" if stats.get("manifest") else "manifest.json missing",
        )
        add(
            "dimension",
            bool(stats.get("dimension")),
            f"dimension={stats.get('dimension') or 'unknown'} "
            f"({stats.get('embedding_model')})",
        )
        add(
            "freshness",
            not stats.get("index_stale"),
            (
                f"age={stats.get('index_age_days')} days "
                f"(limit {stats.get('index_max_age_days')})"
            ),
        )
        add(
            "llm",
            True,
            stats.get("llm_model")
            or "extractive fallback (no RAG_LLM_MODEL; valid)",
        )

        if probe:
            try:
                hits = self.search("subvenciones para pymes", k=1)
                add(
                    "probe_search",
                    bool(hits),
                    f"{len(hits)} hit(s)"
                    + (f": {hits[0].title}" if hits else ""),
                )
            except Exception as exc:  # noqa: BLE001 - doctor reports, never crashes
                add("probe_search", False, str(exc))

        return {
            "ok": all(check["ok"] for check in checks if check["name"] != "llm"),
            "stats": stats,
            "checks": checks,
        }

    def available(self) -> bool:
        """Whether the index exists and has at least one chunk."""
        try:
            return self.store.count() > 0
        except Exception:  # noqa: BLE001
            return False


# Shared instances -----------------------------------------------------------

_SHARED: dict[tuple[Any, ...], RagService] = {}


def service_cache_enabled() -> bool:
    """Allow disabling the cache (tests or re-ingest without a restart)."""
    raw = os.getenv("RAG_SERVICE_CACHE", "1").strip().lower()
    return raw not in {"0", "false", "no", "off"}


def get_service(
    *,
    index_dir: str | Path | None = None,
    collection: str | None = None,
    embedding_model: str | None = None,
    llm_model: str | None = None,
) -> RagService:
    """Return a process-wide :class:`RagService`.

    Loading the embedding model and building the BM25 corpus costs seconds and
    hundreds of megabytes, so a web UI must not do it once per request.  The
    cache key includes ``id(RagService)``: when a test monkeypatches the class,
    the fake never reuses a real (or previous) instance.
    """
    if not service_cache_enabled():
        return RagService(
            index_dir=index_dir,
            collection=collection,
            embedding_model=embedding_model,
            llm_model=llm_model,
        )
    key = (
        id(RagService),
        str(Path(index_dir) if index_dir is not None else config.index_dir()),
        collection or config.collection_name(),
        config.embedding_backend(),
        embedding_model or config.embedding_model(),
        llm_model if llm_model is not None else config.llm_model(),
    )
    service = _SHARED.get(key)
    if service is None:
        service = RagService(
            index_dir=index_dir,
            collection=collection,
            embedding_model=embedding_model,
            llm_model=llm_model,
        )
        _SHARED[key] = service
        log.info("Created shared RagService for %s", key[1])
    return service


def clear_service_cache() -> None:
    """Drop the shared services (after a re-ingest or a config change)."""
    _SHARED.clear()


def _unique_by_opportunity(hits: list[SearchHit]) -> list[SearchHit]:
    """Keep the best chunk of each opportunity, preserving retrieval order."""
    seen: set[str] = set()
    unique: list[SearchHit] = []
    for hit in hits:
        opportunity_id = str(hit.metadata.get("opportunity_id") or hit.id)
        if opportunity_id in seen:
            continue
        seen.add(opportunity_id)
        unique.append(hit)
    return unique


def _citations(hits: list[SearchHit], limit: int = 8) -> list[Citation]:
    """One citation per opportunity, in retrieval order."""
    seen: set[str] = set()
    citations: list[Citation] = []
    for hit in hits:
        opportunity_id = str(hit.metadata.get("opportunity_id") or hit.id)
        if opportunity_id in seen:
            continue
        seen.add(opportunity_id)
        citations.append(
            Citation(
                opportunity_id=opportunity_id,
                title=hit.title or opportunity_id,
                url=hit.url,
                deadline=hit.deadline,
            )
        )
        if len(citations) >= limit:
            break
    return citations
