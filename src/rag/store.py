"""Chroma persistence layer (cosine HNSW), as in the notebook.

The collection stores the chunk text, the embedding and the opportunity
metadata.  Cosine distance is converted to ``similarity = 1 - distance`` for
display, exactly like ``busqueda_vectorial`` in the tutorial.
"""

from __future__ import annotations

import logging
from typing import Any, Iterable, Sequence

from . import config
from .schema import TextChunk

log = logging.getLogger("rag.store")


class StoreError(RuntimeError):
    """Raised when the vector store cannot be opened or queried."""


class VectorStore:
    """Thin, typed wrapper around a persistent Chroma collection."""

    def __init__(
        self,
        path: str | None = None,
        collection: str | None = None,
    ) -> None:
        try:
            import chromadb
            from chromadb.config import Settings
        except ImportError as exc:  # pragma: no cover - depends on the env
            raise StoreError(
                "chromadb is not installed. Run `pip install -r requirements.txt`."
            ) from exc

        logging.getLogger("chromadb").setLevel(logging.WARNING)
        self.path = str(path or config.index_dir())
        self.collection_name = collection or config.collection_name()
        self._client = chromadb.PersistentClient(
            path=self.path, settings=Settings(anonymized_telemetry=False)
        )
        self._collection = self._open()

    def _open(self):
        """Open the collection, creating it with cosine distance if needed."""
        try:
            return self._client.get_or_create_collection(
                name=self.collection_name,
                configuration={"hnsw": {"space": "cosine"}},
                embedding_function=None,
            )
        except Exception as exc:  # noqa: BLE001 - existing collection/config
            log.debug("get_or_create_collection failed (%s); opening as-is", exc)
            try:
                return self._client.get_collection(
                    name=self.collection_name, embedding_function=None
                )
            except Exception as inner:  # noqa: BLE001
                raise StoreError(
                    f"Could not open Chroma collection {self.collection_name!r} "
                    f"at {self.path}: {inner}"
                ) from inner

    # Maintenance ------------------------------------------------------------

    def count(self) -> int:
        return int(self._collection.count())

    def reset(self) -> None:
        """Delete and recreate the collection (used by ``ingest --rebuild``)."""
        try:
            self._client.delete_collection(self.collection_name)
        except Exception:  # noqa: BLE001 - it may not exist yet
            pass
        self._collection = self._open()
        log.info("Collection %s recreated empty", self.collection_name)

    def upsert(
        self,
        chunks: Sequence[TextChunk],
        embeddings: Sequence[Sequence[float]],
        *,
        batch_size: int = 256,
    ) -> int:
        """Insert or update chunks; returns the number of rows written."""
        if len(chunks) != len(embeddings):
            raise ValueError("chunks and embeddings must have the same length")
        written = 0
        for start in range(0, len(chunks), batch_size):
            batch = chunks[start : start + batch_size]
            vectors = embeddings[start : start + batch_size]
            self._collection.upsert(
                ids=[chunk.id for chunk in batch],
                documents=[chunk.text for chunk in batch],
                # Chroma rejects numpy scalars: force plain Python floats.
                embeddings=[[float(value) for value in vector] for vector in vectors],
                metadatas=[chunk.metadata for chunk in batch],
            )
            written += len(batch)
        return written

    # Queries ----------------------------------------------------------------

    def query(
        self,
        embedding: Sequence[float],
        *,
        n_results: int = 20,
        where: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        """Return raw vector hits sorted by cosine similarity (best first)."""
        total = self.count()
        if total == 0:
            return []
        n_results = max(1, min(n_results, total))
        kwargs: dict[str, Any] = {
            "query_embeddings": [[float(value) for value in embedding]],
            "n_results": n_results,
            "include": ["documents", "metadatas", "distances"],
        }
        if where:
            kwargs["where"] = where
        try:
            result = self._collection.query(**kwargs)
        except Exception as exc:  # noqa: BLE001 - invalid filter, empty db...
            raise StoreError(f"Chroma query failed: {exc}") from exc

        hits: list[dict[str, Any]] = []
        for chunk_id, text, meta, distance in zip(
            result["ids"][0],
            result["documents"][0],
            result["metadatas"][0],
            result["distances"][0],
        ):
            hits.append(
                {
                    "id": chunk_id,
                    "text": text or "",
                    "metadata": dict(meta or {}),
                    "similarity": 1.0 - float(distance),
                }
            )
        return hits

    def all_documents(self) -> dict[str, list[Any]]:
        """Load the whole corpus (used to build the BM25 index).

        Chroma builds one SQL statement per ``get`` call, so fetching a large
        collection in a single request fails with ``too many SQL variables``.
        Read it in pages instead and verify that every row was seen.
        """
        page_size = 1000
        ids: list[str] = []
        documents: list[str] = []
        metadatas: list[dict[str, Any]] = []
        offset = 0
        while True:
            try:
                data = self._collection.get(
                    include=["documents", "metadatas"],
                    limit=page_size,
                    offset=offset,
                )
            except Exception as exc:  # noqa: BLE001
                raise StoreError(f"Could not read the collection: {exc}") from exc
            page_ids = list(data.get("ids") or [])
            if not page_ids:
                break
            ids.extend(page_ids)
            documents.extend(text or "" for text in (data.get("documents") or []))
            metadatas.extend(dict(meta or {}) for meta in (data.get("metadatas") or []))
            offset += len(page_ids)
            if len(page_ids) < page_size:
                break

        total = self.count()
        if len(ids) != total:
            raise StoreError(
                f"Read {len(ids)} chunks but the collection has {total}; "
                "the paginated read was inconsistent."
            )
        if len(set(ids)) != len(ids):
            raise StoreError(
                "The paginated read returned duplicated chunks; rebuild the "
                "BM25 index."
            )
        return {"ids": ids, "documents": documents, "metadatas": metadatas}

    def get_by_ids(self, ids: Iterable[str]) -> dict[str, list[Any]]:
        return self._collection.get(ids=list(ids), include=["documents", "metadatas"])
