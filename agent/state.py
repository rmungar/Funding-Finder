"""Serializable run state for Funding Finder.

Everything the agent needs to pause, resume and replay a run lives in
:class:`RunState`.  The object is a plain Pydantic model, so it can be written
to JSON and loaded back without any framework magic.

Design notes
------------
* ``step`` is the *next* step to execute, not the step that just finished.
* A checkpoint stops the run by setting ``status = "waiting_for_human"``.
* ``human_decisions`` is append-only: the UI adds records and then resumes.
* ``save()`` writes atomically so an interrupted run cannot leave a half-written
  JSON file behind.
"""

from __future__ import annotations

import json
import os
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

# Directory layout -----------------------------------------------------------

DEFAULT_RUNS_DIR = Path("data/runs")


def utc_now() -> str:
    """Return the current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def runs_dir() -> Path:
    """Return the directory used to persist run logs.

    Read at call time (not import time) so tests can point the pipeline at a
    temporary directory via ``FUNDING_FINDER_RUNS_DIR``.
    """
    return Path(os.getenv("FUNDING_FINDER_RUNS_DIR", str(DEFAULT_RUNS_DIR)))


# Shared literal types -------------------------------------------------------

Verdict = Literal["met", "unclear", "not_met"]
RunStatus = Literal["running", "waiting_for_human", "done", "error"]
DecisionAction = Literal["accept", "edit", "reject", "add", "confirm"]


# Sub-models -----------------------------------------------------------------


class Criterion(BaseModel):
    """One eligibility requirement extracted for an opportunity."""

    model_config = ConfigDict(extra="allow")

    id: str
    text: str
    verdict: Verdict = "unclear"
    evidence: str | None = None
    source_url: str | None = None
    note: str | None = None
    category: str | None = None


class Opportunity(BaseModel):
    """A funding opportunity (grant, accelerator, competition...)."""

    model_config = ConfigDict(extra="allow")

    id: str
    name: str
    organization: str = ""
    deadline: str | None = None
    amount: str | None = None
    url: str | None = None
    last_verified: str | None = None
    criteria: list[Criterion] = Field(default_factory=list)
    required_documents: list[str] = Field(default_factory=list)
    included: bool = True
    is_mock: bool = True
    # Why the opportunity was excluded (e.g. no verifiable requirements).
    exclusion_reason: str | None = None
    # Exact filters that had to be relaxed to retrieve it (backwards compatible).
    relaxed_filters: list[str] = Field(default_factory=list)
    low_confidence: bool = False
    # Structured extraction bookkeeping (defaults keep old runs loadable).
    extraction_status: str = "disabled"
    extraction_error: str | None = None
    requirements_notes: list[str] = Field(default_factory=list)


class HumanDecision(BaseModel):
    """A structured record of something the founder did at a checkpoint."""

    model_config = ConfigDict(extra="allow")

    checkpoint: str
    item_id: str | None = None
    criterion_id: str | None = None
    action: DecisionAction
    new_value: str | None = None
    rationale: str | None = None
    timestamp: str = Field(default_factory=utc_now)


class Usage(BaseModel):
    """Counters used later for the AI Disclosure and run summaries."""

    model_config = ConfigDict(extra="allow")

    calls: int = 0
    tokens: int = 0
    models: dict[str, int] = Field(default_factory=dict)
    # Number of LLM steps served from the local content cache (no request).
    cache_hits: int = 0


# Main state -----------------------------------------------------------------


class RunState(BaseModel):
    """The complete state of one Funding Finder run."""

    model_config = ConfigDict(extra="allow")

    run_id: str = Field(default_factory=lambda: uuid.uuid4().hex[:8])
    user_input: dict[str, Any] = Field(default_factory=dict)
    step: str | None = "retrieve"
    status: RunStatus = "running"
    items: list[Opportunity] = Field(default_factory=list)
    human_decisions: list[HumanDecision] = Field(default_factory=list)
    output: dict[str, Any] = Field(default_factory=dict)
    usage: Usage = Field(default_factory=Usage)
    errors: list[str] = Field(default_factory=list)
    # RAG integration: "mock" keeps the walking skeleton, "rag" means the
    # opportunities came from the vector index.
    data_mode: Literal["mock", "rag", "none"] = "mock"
    rag_status: str = "disabled"
    rag_answer: str | None = None
    rag_error: str | None = None
    # Extraction / matching / index health (defaults keep old runs loadable).
    extraction_status: str = "disabled"
    extraction_error: str | None = None
    matching_status: str = "disabled"
    matching_error: str | None = None
    index_status: str = "unknown"
    index_warnings: list[str] = Field(default_factory=list)
    # Direct awards are excluded by default; keep the audit trail for the report.
    excluded_direct_awards: list[dict[str, Any]] = Field(default_factory=list)
    # Exact filters that had to be relaxed for the retrieved shortlist.
    relaxed_filters: list[str] = Field(default_factory=list)
    # ``None`` means "use RAG_AGENT_INCLUDE_DIRECT_AWARDS"; the CLI flag
    # overrides it per run.
    include_direct_awards: bool | None = None
    # When true, a RAG failure stops the run instead of silently using mock data.
    strict_rag: bool = False
    created_at: str = Field(default_factory=utc_now)
    updated_at: str = Field(default_factory=utc_now)

    # Serialization ----------------------------------------------------------

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-ready dictionary."""
        return self.model_dump(mode="json")

    def save(self, path: str | Path | None = None) -> Path:
        """Persist the state to JSON and return the path that was written.

        By default the file is ``data/runs/<run_id>.json``.  The write is
        atomic: a temporary file is flushed to disk and then renamed.
        """
        target = Path(path) if path is not None else runs_dir() / f"{self.run_id}.json"
        if target.suffix != ".json":
            target = target.with_suffix(".json")
        target.parent.mkdir(parents=True, exist_ok=True)

        self.updated_at = utc_now()
        payload = json.dumps(self.to_dict(), indent=2, ensure_ascii=False)

        fd, tmp_name = tempfile.mkstemp(
            dir=target.parent, prefix=f".{target.name}.", suffix=".tmp"
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp_name, target)
        finally:
            if os.path.exists(tmp_name):
                os.unlink(tmp_name)
        return target

    @classmethod
    def load(cls, source: str | Path) -> "RunState":
        """Load a state from a path, a filename or a bare run id."""
        path = Path(source)
        if not path.is_file():
            if path.suffix != ".json":
                path = path.with_suffix(".json")
            if not path.is_file() and path.parent == Path("."):
                path = runs_dir() / path.name
        if not path.is_file():
            raise FileNotFoundError(f"Run state not found: {source}")

        return cls.model_validate_json(path.read_text(encoding="utf-8"))

    # Convenience helpers ----------------------------------------------------

    def decisions_for(self, checkpoint: str) -> list[HumanDecision]:
        """Return the decisions recorded for one checkpoint."""
        return [d for d in self.human_decisions if d.checkpoint == checkpoint]

    def add_decisions(self, decisions: list[HumanDecision]) -> None:
        """Append human decisions and refresh the modification timestamp."""
        self.human_decisions.extend(decisions)
        self.updated_at = utc_now()
