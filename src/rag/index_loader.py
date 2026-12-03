"""Fetch the prebuilt RAG index when the Space has none.

The Chroma index is not committed to git: the full corpus is ~43k chunks and
takes hours to embed on CPU.  Instead it is published once as a Hugging Face
dataset and downloaded on first use.

Configuration
-------------
``RAG_INDEX_DIR``
    Where the index lives locally (default ``data/rag_index``).
``RAG_INDEX_REPO``
    Hugging Face **dataset** repository holding the index, for example
    ``Funding-finder/Funding_Finder_Index``.  Empty disables the download.
``RAG_INDEX_ALLOW_DOWNLOAD``
    Set to ``0`` to forbid network access (CI, offline demos).
``HF_TOKEN``
    Optional; only needed if the dataset is private.

The download is idempotent: if ``chroma.sqlite3`` and ``manifest.json`` are
already there, nothing happens.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Any, Callable

from . import config

log = logging.getLogger("rag.index_loader")

MANIFEST = "manifest.json"
CHROMA_DB = "chroma.sqlite3"
DEFAULT_INDEX_REPO = "Funding-finder/Funding_Finder_Index"


def index_dir(path: str | Path | None = None) -> Path:
    return Path(path) if path is not None else config.index_dir()


def _manifest(path: Path) -> dict[str, Any]:
    import json

    try:
        return json.loads((path / MANIFEST).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def index_present(path: str | Path | None = None) -> bool:
    """True when a usable Chroma index looks present on disk."""
    target = index_dir(path)
    if not target.is_dir():
        return False
    if (target / CHROMA_DB).is_file():
        return True
    # Older/copied directories may only have the manifest and segments folder.
    return any(target.glob("*.sqlite3")) or any(target.glob("*/data_level0.bin"))


def index_repo() -> str:
    return os.getenv("RAG_INDEX_REPO", DEFAULT_INDEX_REPO).strip()


def backend_for_model(model: str | None) -> str | None:
    """Which embedder built an index, guessed from its model id.

    ``None`` means "unknown" (old manifests without ``embedding_model``).
    """
    name = (model or "").strip().lower()
    if not name:
        return None
    if name.startswith("qwen/") or "qwen" in name:
        return "local"
    return "openrouter"


def download_allowed() -> bool:
    raw = os.getenv("RAG_INDEX_ALLOW_DOWNLOAD", "1").strip().lower()
    return raw not in {"0", "false", "no", "off"}


def describe(path: str | Path | None = None) -> dict[str, Any]:
    """Cheap, offline description of the index (never downloads)."""
    target = index_dir(path)
    manifest = _manifest(target)
    model = manifest.get("embedding_model") or manifest.get("model")
    return {
        "index_dir": str(target),
        "present": index_present(target),
        "chunks": manifest.get("total_chunks") or manifest.get("chunks"),
        "records": manifest.get("row_count") or manifest.get("records"),
        "model": model,
        "backend": backend_for_model(model),
        "metadata_version": manifest.get("metadata_version"),
        "created_at": manifest.get("created_at"),
        "repo": index_repo(),
        "download_allowed": download_allowed(),
    }


def ensure_index(
    path: str | Path | None = None,
    *,
    force: bool = False,
    progress: Callable[[float, str], None] | None = None,
) -> dict[str, Any]:
    """Make sure a local index exists, downloading it if configured.

    Returns a dict with ``status`` in ``present`` / ``downloaded`` / ``missing``
    / ``error`` plus a human-readable ``detail``.  It never raises: the caller
    decides whether a missing index is fatal.
    """
    target = index_dir(path)

    def report(fraction: float, message: str) -> None:
        if progress is not None:
            try:
                progress(fraction, message)
            except Exception:  # noqa: BLE001 - progress is cosmetic
                pass

    if index_present(target) and not force:
        info = describe(target)
        info.update(status="present", detail="índice local disponible")
        return info

    repo = index_repo()
    if not repo:
        return {
            "status": "missing",
            "detail": (
                "No hay índice local y RAG_INDEX_REPO está vacío. Ejecuta "
                "`python -m src.rag.cli ingest` o define el repositorio del índice."
            ),
            "index_dir": str(target),
        }
    if not download_allowed():
        return {
            "status": "missing",
            "detail": (
                "No hay índice local y la descarga está desactivada "
                "(RAG_INDEX_ALLOW_DOWNLOAD=0)."
            ),
            "index_dir": str(target),
        }

    try:
        from huggingface_hub import snapshot_download
    except ImportError as exc:  # pragma: no cover - depends on the env
        return {
            "status": "error",
            "detail": f"huggingface_hub no está instalado: {exc}",
            "index_dir": str(target),
        }

    target.mkdir(parents=True, exist_ok=True)
    report(0.05, f"Descargando el índice desde {repo}…")
    try:
        snapshot_download(
            repo_id=repo,
            repo_type="dataset",
            local_dir=str(target),
            token=os.getenv("HF_TOKEN") or None,
            max_workers=4,
        )
    except Exception as exc:  # noqa: BLE001 - surfaced to the UI
        log.exception("Index download failed")
        return {
            "status": "error",
            "detail": f"No se pudo descargar {repo}: {exc}",
            "index_dir": str(target),
            "repo": repo,
        }

    if not index_present(target):
        return {
            "status": "error",
            "detail": (
                f"Se descargó {repo} pero no contiene un índice Chroma "
                "(falta chroma.sqlite3)."
            ),
            "index_dir": str(target),
            "repo": repo,
        }

    report(1.0, "Índice listo.")
    info = describe(target)
    info.update(status="downloaded", detail=f"índice descargado desde {repo}")
    log.info("Index downloaded from %s into %s", repo, target)
    return info
