"""Canonical, source-agnostic models shared by ingestion, storage and the agent.

The dbt mart ``marts.dim_opportunity`` is the single table every consumer
reads.  These models describe one row of that table so the repository can
return typed objects instead of loose dictionaries.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

Source = Literal["bdns", "eu", "fr"]
Status = Literal["open", "upcoming", "closed", "unknown"]


class OpportunityRecord(BaseModel):
    """One funding opportunity after normalisation.

    ``raw`` keeps the source payload for traceability.  Consumers should use
    the explicit fields; ``raw`` is only for evidence and debugging.
    """

    model_config = ConfigDict(extra="allow")

    opportunity_id: str
    source: Source
    source_id: str
    title: str
    organization: str = ""
    description: str | None = None
    summary: str | None = None
    url: str | None = None

    country: str = ""
    geography: list[str] = Field(default_factory=list)
    opportunity_type: str = "grant"
    status: Status = "unknown"
    is_open: bool = False
    is_upcoming: bool = False
    is_permanent: bool = False

    published_at: date | None = None
    opens_at: date | None = None
    deadline: date | None = None
    last_seen_at: datetime | None = None
    ingested_at: datetime | None = None
    is_stale: bool = False

    amount_text: str | None = None
    currency: str | None = None
    sectors: list[str] = Field(default_factory=list)
    beneficiaries: list[str] = Field(default_factory=list)
    documents: list[str] = Field(default_factory=list)
    language: str | None = None

    raw: dict[str, Any] | None = None

    @property
    def is_available(self) -> bool:
        """True when the call is open now or opens soon and is not stale."""
        return not self.is_stale and self.status in {"open", "upcoming"}
