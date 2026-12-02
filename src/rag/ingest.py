"""Ingestion pipeline: parquet -> chunks -> embeddings -> Chroma.

Run it from the repository root::

    python -m src.rag.cli ingest --limit 200      # quick validation
    python -m src.rag.cli ingest --rebuild        # full index

The pipeline streams the parquet in batches, so memory stays flat for the full
21k-row dataset.  ``--dry-run`` chunks without loading the embedding model,
which is useful to inspect the text before spending CPU time.
"""

from __future__ import annotations

import json
import logging
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from . import config, dataset
from .chunking import RegexTokenizer, chunk_opportunity
from .embeddings import RemoteEmbedder, build_embedder
from .metadata import METADATA_VERSION
from .schema import TextChunk
from .store import VectorStore

log = logging.getLogger("rag.ingest")

# Local embeddings are encoded internally in `batch_size` batches; buffering a
# few of them keeps the Chroma writes efficient.  Remote calls are billed per
# request, so there it flushes one API batch at a time.
_FLUSH_CHUNKS = 256


@dataclass
class IngestStats:
    """Summary of one ingestion run (also written to the manifest)."""

    dataset: str
    parquet: str
    records: int = 0
    skipped: int = 0
    chunks: int = 0
    indexed: int = 0
    seconds: float = 0.0
    embedding_model: str = ""
    dimension: int = 0
    collection: str = ""
    index_dir: str = ""
    dry_run: bool = False
    max_tokens: int = 0
    overlap: int = 0
    metadata_version: int = METADATA_VERSION
    samples: list[dict[str, str]] = field(default_factory=list)


def ingest(
    *,
    limit: int | None = None,
    rebuild: bool = False,
    dry_run: bool = False,
    active_only: bool = False,
    dataset_id: str | None = None,
    batch_size: int | None = None,
    max_tokens: int | None = None,
    overlap: int | None = None,
    force_download: bool = False,
    index_dir: str | Path | None = None,
    collection: str | None = None,
    embedding_model: str | None = None,
) -> IngestStats:
    """Download, chunk and index the Hugging Face parquet.

    Parameters mirror the CLI flags; see ``python -m src.rag.cli ingest -h``.
    """
    started = time.perf_counter()
    repo_id = dataset_id or config.dataset_id()
    max_tokens = max_tokens or config.max_tokens()
    overlap = config.chunk_overlap() if overlap is None else overlap
    batch_size = batch_size or config.embedding_batch_size()

    path = dataset.resolve_parquet(repo_id, force_download=force_download)
    log.info("Parquet: %s", path)

    stats = IngestStats(
        dataset=repo_id,
        parquet=str(path),
        dry_run=dry_run,
        max_tokens=max_tokens,
        overlap=overlap,
        collection=collection or config.collection_name(),
        index_dir=str(Path(index_dir or config.index_dir())),
    )

    if dry_run:
        tokenizer = RegexTokenizer()
        encode, decode = tokenizer.encode, tokenizer.decode
        embedder = None
        store: VectorStore | None = None
    else:
        store = VectorStore(index_dir, stats.collection)
        embedder = build_embedder(embedding_model, batch_size=batch_size)
        stats.embedding_model = embedder.model_name
        stats.dimension = embedder.dimension
        # Reset only after the model loaded: a failed load must not wipe the
        # existing index.
        if rebuild:
            store.reset()
        encode, decode = embedder.encode_ids, embedder.decode_ids

    # The remote embedder learns the dimension from the first API response.
    flush_size = (
        batch_size if isinstance(embedder, RemoteEmbedder) else _FLUSH_CHUNKS
    )
    pending: list[TextChunk] = []

    def flush(limit: int | None = None) -> None:
        nonlocal pending
        if not pending or store is None or embedder is None:
            return
        batch = pending if limit is None else pending[:limit]
        vectors = embedder.encode_documents([chunk.text for chunk in batch])
        stats.indexed += store.upsert(batch, vectors)
        stats.dimension = embedder.dimension
        stats.embedding_model = embedder.model_name
        if limit is None:
            pending = []
        else:
            del pending[:limit]
        log.info("Indexed %s chunks from %s records", stats.indexed, stats.records)

    try:
        for record in dataset.iter_opportunities(path, limit=limit):
            stats.records += 1
            if active_only and not dataset.is_active(record):
                stats.skipped += 1
                continue

            chunks = chunk_opportunity(
                record,
                encode=encode,
                decode=decode,
                max_tokens=max_tokens,
                overlap=overlap,
                max_chunks=config.max_chunks_per_document(),
            )
            stats.chunks += len(chunks)

            if dry_run:
                if len(stats.samples) < 5:
                    stats.samples.append(
                        {
                            "id": record.opportunity_id,
                            "title": record.title,
                            "section": chunks[0].section if chunks else "",
                            "text": chunks[0].text[:600] if chunks else "",
                        }
                    )
                continue

            pending.extend(chunks)
            while len(pending) >= flush_size:
                flush(flush_size)

        flush()
    finally:
        stats.seconds = round(time.perf_counter() - started, 2)

    if store is not None:
        _write_manifest(stats, store.count())

    log.info(
        "Done: %s records, %s chunks, %s indexed in %.1fs",
        stats.records,
        stats.chunks,
        stats.indexed,
        stats.seconds,
    )
    return stats


def _write_manifest(stats: IngestStats, total_chunks: int) -> Path:
    target = Path(stats.index_dir)
    target.mkdir(parents=True, exist_ok=True)
    manifest_path = target / "manifest.json"
    payload = {
        **asdict(stats),
        "samples": [],  # keep the manifest small
        "total_chunks": total_chunks,
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    manifest_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return manifest_path
