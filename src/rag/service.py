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
from .cache import JsonFileCache, stable_key
from .embeddings import Embedder, RemoteEmbedder, build_embedder
from .filters import QueryFilters, explicit_filters, extract_filters
from .generator import generate
from .metadata import METADATA_VERSION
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
        # ``RAG_ANSWER_MODEL`` overrides ``RAG_LLM_MODEL`` for final answers;
        # extraction and matching have their own stage variables.
        self.llm_model = (
            llm_model if llm_model is not None else config.answer_model()
        )
        self._embedder: Embedder | RemoteEmbedder | None = None
        self._store: VectorStore | None = None
        self._retriever: HybridRetriever | None = None
        self._legacy_warned = False

    # Metadata schema --------------------------------------------------------

    def metadata_version(self) -> int | None:
        """Version recorded in ``manifest.json`` (``None`` for legacy/missing)."""
        try:
            payload = json.loads(
                (self.index_dir / "manifest.json").read_text(encoding="utf-8")
            )
        except (OSError, ValueError):
            return None
        try:
            return int(payload.get("metadata_version"))
        except (TypeError, ValueError):
            return None

    def metadata_ready(self) -> bool:
        """Whether the index has the slots/ranges used by the auto filters."""
        version = self.metadata_version()
        return version is not None and version >= METADATA_VERSION

    def _index_fingerprint(self) -> str:
        """Fingerprint the manifest so a rebuild invalidates cached answers."""
        path = self.index_dir / "manifest.json"
        try:
            stat = path.stat()
            content = path.read_text(encoding="utf-8")
        except OSError:
            return "no-manifest"
        return stable_key(content, stat.st_mtime_ns, self.collection)

    def _answer_cache_key(
        self,
        question: str,
        *,
        k: int | None,
        where: dict[str, Any] | None,
        active_only: bool,
        contains: dict[str, str] | None,
        contains_any: dict[str, list[str]] | None,
        auto_filter: bool | None,
        filter_fallback: bool | None,
    ) -> str:
        return stable_key(
            "answer",
            " ".join(question.strip().lower().split()),
            k,
            where,
            active_only,
            contains,
            contains_any,
            auto_filter,
            filter_fallback,
            self.embedding_model,
            self.llm_model,
            self._index_fingerprint(),
        )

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
        contains_any: dict[str, list[str]] | None = None,
        auto_filter: bool | None = None,
        filter_fallback: bool | None = None,
    ) -> list[SearchHit]:
        """Return the most relevant chunks for ``query``.

        ``auto_filter`` (default ``RAG_AUTO_FILTER``) infers exact metadata
        filters from the question.  ``filter_fallback`` (default
        ``RAG_FILTER_FALLBACK``) retries with progressively broader inferred
        filters only when the strict search returns nothing.
        """
        hits, _ = self.search_with_filters(
            query,
            k=k,
            where=where,
            active_only=active_only,
            contains=contains,
            contains_any=contains_any,
            auto_filter=auto_filter,
            filter_fallback=filter_fallback,
        )
        return hits

    def search_with_filters(
        self,
        query: str,
        *,
        k: int | None = None,
        where: dict[str, Any] | None = None,
        active_only: bool = True,
        contains: dict[str, str] | None = None,
        contains_any: dict[str, list[str]] | None = None,
        auto_filter: bool | None = None,
        filter_fallback: bool | None = None,
    ) -> tuple[list[SearchHit], QueryFilters]:
        """Like :meth:`search`, but also returns the exact filters used.

        The caller can show ``plan.to_dict()`` to explain why a result set is
        narrow, and ``plan.relaxed`` to warn that a strict filter had to be
        dropped to avoid an empty answer.
        """
        use_auto = config.auto_filter() if auto_filter is None else auto_filter
        if use_auto and not self.metadata_ready():
            # The current index predates the derived metadata (location_*,
            # amount_value, deadline_ordinal, ...).  Applying those filters
            # would match zero rows, so keep the semantic search until the
            # index is rebuilt with `ingest --rebuild`.
            use_auto = False
            if not self._legacy_warned:
                self._legacy_warned = True
                log.warning(
                    "Index metadata is legacy (version %s < %s); automatic "
                    "exact filters are disabled. Rebuild with `python -m "
                    "src.rag.cli ingest --rebuild` to enable them.",
                    self.metadata_version(),
                    METADATA_VERSION,
                )
        use_fallback = (
            config.filter_fallback()
            if filter_fallback is None
            else filter_fallback
        )
        explicit = explicit_filters(
            where=where,
            contains=contains,
            contains_any=contains_any,
        )

        if not use_auto:
            hits = self.retriever.search(
                query,
                k=k,
                where=explicit.combined_where(),
                active_only=active_only,
                contains=explicit.contains or None,
                contains_any=explicit.contains_any or None,
            )
            return hits, explicit

        inferred = extract_filters(query)
        candidates = (
            [inferred, *inferred.relaxations()]
            if use_fallback and not inferred.is_empty()
            else [inferred]
        )

        merged = explicit.merge(inferred)
        for candidate in candidates:
            merged = explicit.merge(candidate)
            effective_active = (
                active_only
                if merged.active_only is None
                else bool(merged.active_only)
            )
            hits = self.retriever.search(
                query,
                k=k,
                where=merged.combined_where(),
                active_only=effective_active,
                contains=merged.contains or None,
                contains_any=merged.contains_any or None,
            )
            if hits:
                return hits, merged
        return [], merged

    def ask(
        self,
        question: str,
        *,
        k: int | None = None,
        where: dict[str, Any] | None = None,
        active_only: bool = True,
        contains: dict[str, str] | None = None,
        contains_any: dict[str, list[str]] | None = None,
        auto_filter: bool | None = None,
        filter_fallback: bool | None = None,
        use_cache: bool | None = None,
    ) -> RagAnswer:
        """Retrieve evidence and generate a grounded, cited answer.

        With ``RAG_ANSWER_CACHE_ENABLED=1`` a repeated normalized question with
        the same filters, models and index manifest is served from disk without
        touching Chroma, BM25 or the provider.  The cache is off by default
        because stale answers are more surprising than one extra request.
        """
        enabled = (
            config.answer_cache_enabled() if use_cache is None else use_cache
        )
        cache = (
            JsonFileCache(
                "rag_answers",
                enabled=enabled,
                ttl_days=config.answer_cache_ttl_days(),
            )
            if enabled
            else None
        )
        cache_key = self._answer_cache_key(
            question,
            k=k,
            where=where,
            active_only=active_only,
            contains=contains,
            contains_any=contains_any,
            auto_filter=auto_filter,
            filter_fallback=filter_fallback,
        )
        if cache is not None:
            cached = cache.get(cache_key)
            if isinstance(cached, dict):
                try:
                    answer = RagAnswer.model_validate(cached)
                except (TypeError, ValueError) as exc:
                    log.warning("Ignoring invalid answer cache entry: %s", exc)
                else:
                    answer.usage = {**answer.usage, "cache_hit": True}
                    log.info("Answer cache hit for %r", question[:120])
                    return answer

        hits, plan = self.search_with_filters(
            question,
            k=k,
            where=where,
            active_only=active_only,
            contains=contains,
            contains_any=contains_any,
            auto_filter=auto_filter,
            filter_fallback=filter_fallback,
        )
        # Retrieval works on chunks, so the same call can appear several times.
        # The answer should mention each opportunity once, with its best chunk.
        hits = _unique_by_opportunity(hits)
        answer, model, usage = generate(question, hits, model=self.llm_model)
        result = RagAnswer(
            question=question,
            answer=answer,
            citations=_citations(hits),
            hits=hits,
            model=model,
            grounded=bool(hits),
            usage=usage,
            filters=plan.to_dict(),
        )
        # Do not cache a configured model's failed/extractive fallback: the next
        # call should retry the provider.  A deterministic answer (no model) is
        # safe to cache.
        if cache is not None and (not self.llm_model or result.model):
            cache.set(cache_key, result.model_dump(mode="json"))
        return result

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

        metadata_version: int | None = None
        raw_version = manifest.get("metadata_version")
        if raw_version is not None:
            try:
                metadata_version = int(raw_version)
            except (TypeError, ValueError):
                metadata_version = None
        if metadata_version is None or metadata_version < METADATA_VERSION:
            warnings.append(
                "The index uses the legacy metadata schema "
                f"(version {metadata_version or 'unknown'}; expected "
                f"{METADATA_VERSION}). Rebuild it with `ingest --rebuild` to "
                "enable exact location, sector, amount and deadline filters."
            )

        return {
            "index_dir": str(self.index_dir),
            "collection": self.collection,
            "chunks": count,
            "embedding_model": manifest.get("embedding_model", self.embedding_model),
            "dimension": manifest.get("dimension"),
            "metadata_version": metadata_version,
            "metadata_version_expected": METADATA_VERSION,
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
        version = stats.get("metadata_version")
        add(
            "metadata_schema",
            isinstance(version, int) and version >= METADATA_VERSION,
            f"version={version or 'legacy'} (expected {METADATA_VERSION})",
        )
        add(
            "llm",
            True,
            stats.get("llm_model")
            or "extractive fallback (no RAG_LLM_MODEL; valid)",
        )

        if probe:
            try:
                hits = self.search(
                    "subvenciones para pymes", k=1, auto_filter=False
                )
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
        llm_model if llm_model is not None else config.answer_model(),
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
