"""Small, atomic JSON cache used by the RAG and agent layers.

The cache is intentionally boring: one JSON file per key, sharded by the first
two hash characters, written with ``os.replace`` so an interrupted process never
leaves a half-written entry.  It is used for:

* structured extraction per opportunity (``agent_extraction``);
* profile matching per opportunity (``agent_matching``);
* complete ``ask`` answers (``rag_answers``), when explicitly enabled.

Keys are content hashes (see :func:`stable_key`), so changing the model, the
profile, the chunk text or the cache schema invalidates the entry without any
manual bookkeeping.  Everything is local: the cache never leaves the machine.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import tempfile
import time
from pathlib import Path
from typing import Any

from . import config

log = logging.getLogger("rag.cache")

# Bump when the meaning of a cached payload changes.  Each caller includes its
# own version constant in the key, so old entries simply stop matching.
CACHE_SCHEMA_VERSION = 1


def stable_key(*parts: Any) -> str:
    """Return a deterministic SHA-256 key for arbitrary JSON-serializable data.

    Dictionary order and small formatting differences do not change the key;
    the JSON is normalized with ``sort_keys`` and ``default=str`` (Pydantic
    dumps already contain JSON-compatible values).
    """
    payload = json.dumps(
        [CACHE_SCHEMA_VERSION, *parts],
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class JsonFileCache:
    """Namespace-scoped JSON file cache with optional TTL."""

    def __init__(
        self,
        namespace: str,
        *,
        root: str | Path | None = None,
        enabled: bool | None = None,
        ttl_days: int | None = None,
    ) -> None:
        self.namespace = namespace
        self.root = Path(root or config.content_cache_dir()) / namespace
        self.enabled = config.cache_enabled() if enabled is None else enabled
        self.ttl_seconds = 0.0 if not ttl_days else max(0.0, ttl_days * 86400)
        self.hits = 0
        self.misses = 0

    # Paths ------------------------------------------------------------------

    def _path(self, key: str) -> Path:
        return self.root / key[:2] / f"{key}.json"

    # Public API -------------------------------------------------------------

    def get(self, key: str) -> Any | None:
        """Return the cached value, or ``None`` on a miss/expired/corrupt entry."""
        if not self.enabled:
            return None
        path = self._path(key)
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            self.misses += 1
            return None
        except (OSError, ValueError) as exc:
            log.warning("Ignoring unreadable cache entry %s: %s", path, exc)
            self.misses += 1
            return None

        if payload.get("schema") != CACHE_SCHEMA_VERSION:
            self.misses += 1
            return None
        if self.ttl_seconds:
            created = float(payload.get("created", 0.0) or 0.0)
            if not created or time.time() - created > self.ttl_seconds:
                self.misses += 1
                return None
        self.hits += 1
        return payload.get("value")

    def set(self, key: str, value: Any) -> None:
        """Write ``value`` atomically.  Cache failures never break a run."""
        if not self.enabled:
            return
        path = self._path(key)
        payload = {
            "schema": CACHE_SCHEMA_VERSION,
            "created": time.time(),
            "namespace": self.namespace,
            "value": value,
        }
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp_name = tempfile.mkstemp(
                dir=path.parent, prefix=f".{path.name}.", suffix=".tmp"
            )
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as handle:
                    json.dump(payload, handle, ensure_ascii=False, default=str)
                    handle.flush()
                    os.fsync(handle.fileno())
                os.replace(tmp_name, path)
            finally:
                if os.path.exists(tmp_name):
                    os.unlink(tmp_name)
        except OSError as exc:  # pragma: no cover - depends on the filesystem
            log.warning("Could not write cache entry %s: %s", path, exc)

    def stats(self) -> dict[str, int]:
        return {"hits": self.hits, "misses": self.misses}
