"""Structure-aware chunking, equivalent to the notebook's HybridChunker.

The notebook chunks a PDF by headings and then *contextualizes* each chunk with
its section path.  Funding opportunities are already structured records, so the
equivalent is: keep the whole record in one chunk when it fits in
``max_tokens`` (the common case), otherwise split section by section and
prepend the record header to every window so each chunk is self-contained.

The tokenizer is injected as two callables so the module stays testable without
loading a model.
"""

from __future__ import annotations

import re
from typing import Callable, Iterator, Sequence

from . import dataset
from .schema import FundingOpportunity, TextChunk

Tokenizer = Callable[[str], Sequence[int]]
Detokenizer = Callable[[Sequence[int]], str]

DOCUMENT_SECTION = "documento"


def _windows(ids: Sequence[int], max_tokens: int, overlap: int) -> Iterator[Sequence[int]]:
    """Sliding token windows with overlap."""
    if max_tokens <= 0:
        raise ValueError("max_tokens must be positive")
    overlap = max(0, min(overlap, max_tokens - 1))
    step = max_tokens - overlap
    start = 0
    while start < len(ids):
        yield ids[start : start + max_tokens]
        if start + max_tokens >= len(ids):
            break
        start += step


def chunk_opportunity(
    record: FundingOpportunity,
    *,
    encode: Tokenizer,
    decode: Detokenizer,
    max_tokens: int = 256,
    overlap: int = 32,
    max_chunks: int = 12,
) -> list[TextChunk]:
    """Split one opportunity into embeddable chunks.

    Parameters
    ----------
    record:
        Normalized opportunity.
    encode, decode:
        Tokenizer pair (Qwen tokenizer in production, a regex tokenizer for
        ``--dry-run``).
    max_tokens, overlap:
        Window size and overlap, mirroring the notebook's ``max_tokens=256``.
    max_chunks:
        Safety cap for pathological records; ``0`` disables it.
    """
    full_text = dataset.document_text(record)
    if not full_text.strip():
        return []

    pieces: list[tuple[str, str]] = []
    full_ids = list(encode(full_text))
    if len(full_ids) <= max_tokens:
        pieces.append((DOCUMENT_SECTION, full_text))
    else:
        for name, text in dataset.sections(record):
            block = f"{dataset.header(record)}\n{name}: {text}"
            for window in _windows(list(encode(block)), max_tokens, overlap):
                decoded = " ".join(decode(window).split())
                if decoded:
                    pieces.append((name, decoded))
        if not pieces:
            # Last resort (e.g. only a very long header): still respect the
            # token budget instead of emitting one unbounded chunk.
            for window in _windows(full_ids, max_tokens, overlap):
                decoded = " ".join(decode(window).split())
                if decoded:
                    pieces.append((DOCUMENT_SECTION, decoded))

    if max_chunks and len(pieces) > max_chunks:
        pieces = pieces[:max_chunks]

    base = dataset.metadata(record)
    total = len(pieces)
    chunks: list[TextChunk] = []
    for index, (section, text) in enumerate(pieces):
        metadata = {
            **base,
            "chunk_index": index,
            "chunk_total": total,
            "section": section,
        }
        chunks.append(
            TextChunk(
                id=f"{record.opportunity_id}::{index:03d}",
                text=text,
                section=section,
                index=index,
                total=total,
                metadata=metadata,
            )
        )
    return chunks


# Dry-run tokenizer ---------------------------------------------------------

_WORD = re.compile(r"\d+(?:[.,]\d+)+|\w+|[^\w\s]", re.UNICODE)


class RegexTokenizer:
    """Approximate tokenizer used only by ``ingest --dry-run``.

    It splits on words and punctuation so chunk counts are comparable to the
    Qwen tokenizer without downloading a model.
    """

    def encode(self, text: str) -> list[str]:
        return _WORD.findall(text.lower())

    def decode(self, tokens: Sequence[str]) -> str:
        return " ".join(tokens)
