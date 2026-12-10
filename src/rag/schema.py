"""Data models shared by the RAG layer.

``FundingOpportunity`` is the normalized view of one parquet row (a subset of
the 28 columns, typed and cleaned).  ``TextChunk`` is what actually gets
embedded.  ``SearchHit`` and ``RagAnswer`` are the public, JSON-ready results
returned to the CLI and to the agent pipeline.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, Field


@dataclass(slots=True)
class FundingOpportunity:
    """One normalized funding opportunity."""

    opportunity_id: str
    source: str
    source_id: str
    title: str
    organization: str = ""
    description: str = ""
    summary: str = ""
    url: str | None = None
    country: str | None = None
    geography: list[str] = field(default_factory=list)
    opportunity_type: str | None = None
    status: str | None = None
    is_open: bool | None = None
    is_upcoming: bool | None = None
    is_permanent: bool | None = None
    published_at: date | None = None
    opens_at: date | None = None
    deadline: date | None = None
    amount_text: str | None = None
    currency: str | None = None
    sectors: list[str] = field(default_factory=list)
    beneficiaries: list[str] = field(default_factory=list)
    documents: list[str] = field(default_factory=list)
    language: str | None = None
    last_seen_at: datetime | None = None
    ingested_at: datetime | None = None
    is_stale: bool | None = None
    raw: dict[str, Any] = field(default_factory=dict)

    @property
    def amount(self) -> str | None:
        """Human-readable amount, e.g. ``"6000.0 EUR"``."""
        parts = [part for part in (self.amount_text, self.currency) if part]
        return " ".join(parts) or None


@dataclass(slots=True)
class TextChunk:
    """A chunk ready to be embedded and stored."""

    id: str
    text: str
    section: str
    index: int
    total: int
    metadata: dict[str, Any]


class SearchHit(BaseModel):
    """One retrieval result."""

    id: str
    text: str
    metadata: dict[str, Any] = Field(default_factory=dict)
    score: float = 0.0
    similarity: float | None = None
    vector_rank: int | None = None
    keyword_rank: int | None = None

    @property
    def title(self) -> str:
        return str(self.metadata.get("title") or "")

    @property
    def url(self) -> str | None:
        value = self.metadata.get("url")
        return str(value) if value else None

    @property
    def deadline(self) -> str | None:
        value = self.metadata.get("deadline")
        return str(value) if value else None


class Citation(BaseModel):
    """A source referenced by a generated answer."""

    opportunity_id: str
    title: str
    url: str | None = None
    deadline: str | None = None


class RagAnswer(BaseModel):
    """Answer plus the evidence used to produce it."""

    question: str
    answer: str
    citations: list[Citation] = Field(default_factory=list)
    hits: list[SearchHit] = Field(default_factory=list)
    model: str | None = None
    grounded: bool = True
    usage: dict[str, Any] = Field(default_factory=dict)
    # Exact metadata filters inferred from the question (where/contains/…)
    # and the labels shown to the user.  Empty for a purely semantic query.
    filters: dict[str, Any] = Field(default_factory=dict)
