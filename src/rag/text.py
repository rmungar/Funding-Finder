"""Text normalization helpers shared by ingestion and retrieval.

The corpus mixes Spanish, French and English, with accents, punctuation and
different capitalisation.  Exact metadata filters need a stable key, so both
the indexed values and the values extracted from a query go through
:func:`normalize_key`.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Iterable

_PUNCTUATION = re.compile(r"[^\w\s]", re.UNICODE)
_SPACES = re.compile(r"\s+", re.UNICODE)
_PLAIN_NUMBER = re.compile(r"^\d[\d.,\s]*$", re.UNICODE)


def fold(text: str | None) -> str:
    """Lowercase and remove accents/diacritics, keeping the original words."""
    normalized = unicodedata.normalize("NFKD", str(text or "").lower())
    return "".join(char for char in normalized if not unicodedata.combining(char))


def normalize_key(text: str | None) -> str:
    """Return a comparison key: accent-folded, lowercase, punctuation-free.

    ``"Comunitat Valenciana"`` and ``"comunitat  valenciana!"`` both become
    ``"comunitat valenciana"``; ``"Prêt d'honneur"`` becomes
    ``"pret d honneur"``.  The function is deliberately conservative: it keeps
    word order and does not stem, so exact filters stay predictable.
    """
    cleaned = _PUNCTUATION.sub(" ", fold(text))
    return _SPACES.sub(" ", cleaned).strip()


def contains_phrase(haystack: str | None, needle: str | None) -> bool:
    """True when ``needle`` appears as a whole phrase inside ``haystack``.

    Both values are normalized first, so ``"IA"`` does not match ``"familia"``
    and ``"Valencia"`` matches ``"València"``.
    """
    normalized_needle = normalize_key(needle)
    if not normalized_needle:
        return False
    normalized_haystack = normalize_key(haystack)
    pattern = rf"(?<!\w){re.escape(normalized_needle)}(?!\w)"
    return re.search(pattern, normalized_haystack) is not None


def any_phrase(haystack: str | None, needles: Iterable[str]) -> bool:
    """True when at least one needle appears as a whole phrase."""
    return any(contains_phrase(haystack, needle) for needle in needles)


def parse_amount(text: str | None) -> float | None:
    """Parse a plain monetary value, never prose.

    ``"10000.0"`` and ``"10.000"`` both return ``10000.0``; a field such as
    ``"Subvention représentant 80 % ..."`` returns ``None`` because it is not
    entirely numeric.  The corpus is Spanish/French, so ``"10,5"`` is a decimal
    and dots that group three digits are thousands separators.
    """
    raw = str(text or "").strip()
    if not raw or not _PLAIN_NUMBER.match(raw):
        return None
    digits = re.sub(r"\s+", "", raw)
    if "," in digits and "." in digits:
        if digits.rfind(",") > digits.rfind("."):
            digits = digits.replace(".", "").replace(",", ".")
        else:
            digits = digits.replace(",", "")
    elif "," in digits:
        digits = digits.replace(",", ".")
    elif "." in digits:
        parts = digits.split(".")
        if all(len(part) == 3 for part in parts[1:]):
            digits = "".join(parts)
    try:
        value = float(digits)
    except ValueError:
        return None
    return value if value > 0 else None
