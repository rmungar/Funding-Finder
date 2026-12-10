"""Configuration for the RAG layer.

Every value is read at call time (never at import time) so the CLI, the agent
pipeline and tests can override it with environment variables.  The defaults
follow ``Tutorial RAG.ipynb``: ``Qwen/Qwen3-Embedding-0.6B``, 256-token chunks,
Chroma with cosine distance and a 16-document embedding batch.
"""

from __future__ import annotations

import os
from pathlib import Path

# Repository root: src/rag/config.py -> src/rag -> src -> root
ROOT = Path(__file__).resolve().parents[2]

# Load `.env` once so the CLI, the agent pipeline and the UI share the same
# configuration.  ``load_dotenv`` never overrides variables that are already
# set, so tests and CI can still inject values directly.
try:  # pragma: no cover - depends on the optional import
    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env")
except ImportError:  # pragma: no cover
    pass

DEFAULT_DATASET_ID = "Funding-finder/Funding_Finder_Dataset"
DEFAULT_PARQUET_FILE = "all_funding_oportunities.parquet"  # name used by the CI export
DEFAULT_EMBEDDING_MODEL = "Qwen/Qwen3-Embedding-0.6B"
DEFAULT_REMOTE_EMBEDDING_MODEL = "nvidia/nemotron-3.5-embed-1b:free"
DEFAULT_EMBEDDING_API_BASE = "https://openrouter.ai/api/v1"
DEFAULT_COLLECTION = "funding_opportunities"


def _str(name: str, default: str) -> str:
    value = os.getenv(name)
    return value.strip() if value and value.strip() else default


def _bool(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None or not value.strip():
        return default
    return value.strip().lower() in {"1", "true", "yes", "y", "on", "si", "sí"}


def _int(name: str, default: int) -> int:
    value = os.getenv(name)
    if value is None or not value.strip():
        return default
    try:
        return int(value)
    except ValueError:
        return default


def _float(name: str, default: float) -> float:
    value = os.getenv(name)
    if value is None or not value.strip():
        return default
    try:
        return float(value)
    except ValueError:
        return default


# Dataset -------------------------------------------------------------------


def dataset_id() -> str:
    """Hugging Face dataset that holds the published parquet."""
    return _str("RAG_DATASET_ID", DEFAULT_DATASET_ID)


def parquet_filename() -> str:
    """Preferred parquet file inside the dataset repository."""
    return _str("RAG_PARQUET_FILE", DEFAULT_PARQUET_FILE)


def dataset_split() -> str:
    """Split name used when falling back to the datasets-server parquet URL."""
    return _str("RAG_DATASET_SPLIT", "train")


def cache_dir() -> Path:
    """Local cache for the downloaded parquet (ignored by git)."""
    raw = os.getenv("RAG_CACHE_DIR", str(ROOT / "data" / "rag_cache"))
    return Path(raw).expanduser().resolve()


# Index ---------------------------------------------------------------------


def index_dir() -> Path:
    """Directory that holds the Chroma database and the ingest manifest."""
    raw = os.getenv("RAG_INDEX_DIR", str(ROOT / "data" / "rag_index"))
    return Path(raw).expanduser().resolve()


def collection_name() -> str:
    return _str("RAG_COLLECTION", DEFAULT_COLLECTION)


def index_max_age_days() -> int:
    """Maximum age of the index before ``stats()``/``doctor`` warn."""
    return _int("RAG_INDEX_MAX_AGE_DAYS", 30)


# Embeddings ----------------------------------------------------------------


def embedding_backend() -> str:
    """``openrouter`` (remote, works without a GPU) or ``local``."""
    return _str("RAG_EMBEDDING_BACKEND", "openrouter").strip().lower()


def embedding_model() -> str:
    default = (
        DEFAULT_REMOTE_EMBEDDING_MODEL
        if embedding_backend() == "openrouter"
        else DEFAULT_EMBEDDING_MODEL
    )
    return _str("RAG_EMBEDDING_MODEL", default)


def embedding_api_base() -> str:
    return _str("RAG_EMBEDDING_API_BASE", DEFAULT_EMBEDDING_API_BASE)


def embedding_api_key() -> str:
    return _str("RAG_EMBEDDING_API_KEY", "") or llm_api_key()


def embedding_device() -> str:
    """``cpu``, ``cuda`` or ``auto`` (sentence-transformers decides)."""
    return _str("RAG_EMBEDDING_DEVICE", "auto")


def embedding_batch_size() -> int:
    # Free OpenRouter models allow ~50 requests/day: 1024 chunks per request
    # keeps the full corpus (~31k chunks) inside a single day.
    default = 1024 if embedding_backend() == "openrouter" else 16
    return max(1, _int("RAG_EMBEDDING_BATCH_SIZE", default))


def query_instruction() -> str:
    """Optional instruction prepended to queries (Qwen3-Embedding style).

    Empty by default, exactly like the notebook, which calls ``encode_query``
    without an instruction.
    """
    return _str("RAG_QUERY_INSTRUCTION", "")


# Chunking ------------------------------------------------------------------


def max_tokens() -> int:
    """Chunk size in tokens, matching the notebook's ``max_tokens=256``."""
    return _int("RAG_MAX_TOKENS", 256)


def chunk_overlap() -> int:
    return _int("RAG_CHUNK_OVERLAP", 32)


def max_chunks_per_document() -> int:
    """Safety cap for unusually long records (0 disables the cap)."""
    return _int("RAG_MAX_CHUNKS_PER_DOC", 12)


# Retrieval -----------------------------------------------------------------


def top_k() -> int:
    return _int("RAG_TOP_K", 5)


def candidate_k() -> int:
    return _int("RAG_CANDIDATE_K", 20)


def auto_filter() -> bool:
    """Infer exact metadata filters from the user query by default."""
    return _bool("RAG_AUTO_FILTER", True)


def filter_fallback() -> bool:
    """Relax inferred filters only when the strict search returns nothing.

    The default is strict: a question about Valencia must not silently return
    Madrid calls.  The agent bridge enables the fallback so a profile still
    produces a shortlist, and the answer records which filter was relaxed.
    """
    return _bool("RAG_FILTER_FALLBACK", False)


def filter_candidate_multiplier() -> int:
    """Extra candidates fetched when an exact post-filter is active."""
    return max(1, _int("RAG_FILTER_CANDIDATE_MULTIPLIER", 10))


def filter_candidate_max() -> int:
    """Upper bound for the expanded candidate pool (avoids huge BM25 scans)."""
    return max(1, _int("RAG_FILTER_CANDIDATE_MAX", 200))


def rrf_k() -> int:
    """Constant of Reciprocal Rank Fusion (the notebook concatenated lists)."""
    return _int("RAG_RRF_K", 60)


def use_rrf() -> bool:
    return _bool("RAG_USE_RRF", True)


# Generation ----------------------------------------------------------------


def llm_model() -> str:
    """LiteLLM model id shared by every LLM step.

    Empty means every step uses its deterministic fallback.
    """
    return _str("RAG_LLM_MODEL", "")


def _stage_model(name: str) -> str:
    """Read a per-stage model id, falling back to ``RAG_LLM_MODEL``.

    An explicit empty value (for example ``RAG_MATCHING_MODEL=``) disables the
    LLM for that stage only, while an unset variable inherits the shared model.
    """
    value = os.getenv(name)
    if value is None:
        return llm_model()
    return value.strip()


def extraction_model() -> str:
    """Model used by ``agent/extraction.py`` (``RAG_EXTRACTION_MODEL``)."""
    return _stage_model("RAG_EXTRACTION_MODEL")


def matching_model() -> str:
    """Model used by ``agent/matching.py`` (``RAG_MATCHING_MODEL``)."""
    return _stage_model("RAG_MATCHING_MODEL")


def answer_model() -> str:
    """Model used to write the final RAG answer (``RAG_ANSWER_MODEL``)."""
    return _stage_model("RAG_ANSWER_MODEL")


def llm_api_base() -> str:
    return _str("RAG_LLM_API_BASE", "")


def llm_api_key() -> str:
    # LiteLLM reads OPENROUTER_API_KEY on its own, but passing it explicitly
    # keeps the agent wrapper and `provider_hint()` consistent with the RAG CLI.
    return _str("RAG_LLM_API_KEY", "") or _str("OPENROUTER_API_KEY", "")


def llm_temperature() -> float:
    return _float("RAG_LLM_TEMPERATURE", 0.0)


def llm_max_tokens() -> int:
    return _int("RAG_LLM_MAX_TOKENS", 700)


def llm_timeout() -> float:
    return _float("RAG_LLM_TIMEOUT", 60.0)


def llm_max_retries() -> int:
    """Provider attempts per model for transient errors (default 3)."""
    return max(1, _int("RAG_LLM_MAX_RETRIES", 3))


def llm_retry_base_seconds() -> float:
    """Base of the exponential backoff between 429 retries (default 2s)."""
    return max(0.0, _float("RAG_LLM_RETRY_BASE_SECONDS", 2.0))


def llm_circuit_breaker_seconds() -> float:
    """How long a model stays disabled after exhausting its retries."""
    return max(0.0, _float("RAG_LLM_CIRCUIT_BREAKER_SECONDS", 60.0))


def llm_fallback_models() -> list[str]:
    """Backup model ids tried after the primary exhausts its retries.

    ``RAG_LLM_FALLBACK_MODEL`` holds one model; ``RAG_LLM_MODELS`` accepts a
    comma/space separated list (the primary is removed if it appears).
    """
    raw = os.getenv("RAG_LLM_FALLBACK_MODEL") or os.getenv("RAG_LLM_MODELS") or ""
    models: list[str] = []
    for part in raw.replace(",", " ").split():
        value = part.strip()
        if value and value not in models:
            models.append(value)
    return models


# Agent integration ---------------------------------------------------------


def agent_enabled() -> bool:
    """Whether the pipeline should use the real index instead of mock data."""
    return _bool("RAG_AGENT_ENABLED", False)


def agent_result_limit() -> int:
    return _int("RAG_AGENT_RESULT_LIMIT", 10)


def agent_include_direct_awards() -> bool:
    """Include nominal grants / direct awards to one beneficiary (default no)."""
    return _bool("RAG_AGENT_INCLUDE_DIRECT_AWARDS", False)


def agent_min_criteria() -> int:
    """Minimum extracted criteria for an opportunity to enter the shortlist."""
    return max(0, _int("RAG_AGENT_MIN_CRITERIA", 1))


def agent_allow_relaxed_sector() -> bool:
    """Whether the agent may drop the sector/beneficiary restriction.

    The default is strict: sector/beneficiary is the last thing to relax and is
    only dropped when explicitly allowed.
    """
    return _bool("RAG_AGENT_ALLOW_RELAXED_SECTOR", False)


def agent_generate_answer() -> bool:
    """Whether the agent asks the LLM for the extra "Respuesta RAG" section.

    The per-opportunity checklist already contains the useful information, so
    disabling this saves one chat request per run.  Enabled by default to keep
    the historical report format.
    """
    return _bool("RAG_AGENT_GENERATE_ANSWER", True)


def agent_batch_matching() -> bool:
    """Match every opportunity in one request instead of one request each.

    The batch is split by ``agent_matching_batch_max_criteria`` so a large
    shortlist cannot exceed the model context window.
    """
    return _bool("RAG_AGENT_BATCH_MATCHING", True)


def agent_matching_batch_max_criteria() -> int:
    return max(1, _int("RAG_AGENT_MATCHING_BATCH_MAX_CRITERIA", 80))


# Caching -------------------------------------------------------------------


def cache_enabled() -> bool:
    """Cache extraction and matching results on disk (``data/cache/rag``)."""
    return _bool("RAG_CACHE_ENABLED", True)


def content_cache_dir() -> Path:
    """Root directory for the optional content caches.

    Distinct from :func:`cache_dir`, which is where the downloaded parquet is
    kept (``RAG_CACHE_DIR`` / ``data/rag_cache``).
    """
    raw = os.getenv(
        "RAG_CONTENT_CACHE_DIR", str(ROOT / "data" / "cache" / "rag")
    )
    return Path(raw).expanduser().resolve()


def query_embedding_cache_size() -> int:
    """How many query embeddings an in-memory ``HybridRetriever`` keeps."""
    return max(1, _int("RAG_EMBEDDING_CACHE_SIZE", 32))


def answer_cache_enabled() -> bool:
    """Cache complete ``ask`` answers by normalized question and index state."""
    return _bool("RAG_ANSWER_CACHE_ENABLED", False)


def answer_cache_ttl_days() -> int:
    """Age limit for cached answers; ``0`` disables expiration."""
    return max(0, _int("RAG_ANSWER_CACHE_TTL_DAYS", 7))
