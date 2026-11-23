"""Read-only client for the EU Funding & Tenders public search API.

The Search and Facet APIs require HTTP POST for searches. These requests only
submit a search query; they do not create or modify portal data.
"""
from __future__ import annotations

import argparse
import csv
import json
import logging
import sys
import threading
import time
from typing import Any, Dict, Iterator, List, Optional

import requests

SEARCH_URL = "https://api.tech.ec.europa.eu/search-api/prod/rest/search"
FACET_URL = "https://api.tech.ec.europa.eu/search-api/prod/rest/facet"
DOCUMENT_URL = "https://api.tech.ec.europa.eu/search-api/prod/rest/document"
DEFAULT_API_KEY = "SEDIA"
FUNDING_TYPES = ("1", "2", "8")
TENDER_TYPE = "0"
DEFAULT_STATUSES = ("31094501", "31094502", "31094503")

log = logging.getLogger("eu_funding")


class EUAPIError(RuntimeError):
    """Raised when the public API request cannot be completed."""


class RateLimiter:
    def __init__(self, rate_per_sec: float):
        if rate_per_sec <= 0:
            raise ValueError("rate_per_sec must be positive")
        self._interval = 1.0 / rate_per_sec
        self._lock = threading.Lock()
        self._next = 0.0

    def wait(self) -> None:
        with self._lock:
            now = time.monotonic()
            delay = self._next - now
            self._next = max(now, self._next) + self._interval
        if delay > 0:
            time.sleep(delay)


class EUAPIClient:
    def __init__(
        self,
        api_key: str = DEFAULT_API_KEY,
        rate_per_sec: float = 5.0,
        max_retries: int = 5,
        backoff: float = 2.0,
        timeout: float = 60.0,
    ):
        self.api_key = api_key
        self.max_retries = max_retries
        self.backoff = backoff
        self.timeout = timeout
        self._limiter = RateLimiter(rate_per_sec)
        self._session = requests.Session()
        self._session.headers.update({
            "Accept": "application/json",
            "User-Agent": "funding-finder/1.0 (read-only public search)",
        })

    def _post_search(
        self,
        endpoint: str,
        query: Dict[str, Any],
        text: str = "***",
        page_number: int = 1,
        page_size: int = 100,
        language: str = "en",
    ) -> Dict[str, Any]:
        params = {
            "apiKey": self.api_key,
            "text": text,
            "pageNumber": page_number,
            "pageSize": page_size,
        }
        form = {
            "query": (None, json.dumps(query), "application/json"),
            "sort": (
                None,
                json.dumps({"order": "asc", "field": "sortStatus"}),
                "application/json",
            ),
            "languages": (None, json.dumps([language]), "application/json"),
        }
        last_error: Optional[Exception] = None
        for attempt in range(1, self.max_retries + 1):
            self._limiter.wait()
            try:
                response = self._session.post(
                    endpoint, params=params, files=form, timeout=self.timeout
                )
            except (requests.ConnectionError, requests.Timeout) as exc:
                last_error = exc
            else:
                if response.status_code == 200:
                    try:
                        data = response.json()
                    except ValueError as exc:
                        raise EUAPIError(
                            f"Non-JSON response from {response.url}"
                        ) from exc
                    if not isinstance(data, dict):
                        raise EUAPIError(f"Unexpected response from {response.url}")
                    return data
                if response.status_code in (429, 500, 502, 503, 504):
                    last_error = EUAPIError(
                        f"HTTP {response.status_code} from {response.url}"
                    )
                    retry_after = response.headers.get("Retry-After", "")
                    wait = (
                        float(retry_after)
                        if retry_after.isdigit()
                        else self.backoff ** attempt
                    )
                    log.warning(
                        "HTTP %d; retrying in %.1fs (%d/%d)",
                        response.status_code,
                        wait,
                        attempt,
                        self.max_retries,
                    )
                    if attempt < self.max_retries:
                        time.sleep(wait)
                    continue
                raise EUAPIError(
                    f"HTTP {response.status_code} from {response.url}: "
                    f"{response.text[:300]}"
                )
            if attempt < self.max_retries:
                time.sleep(self.backoff ** attempt)
        raise EUAPIError(f"Giving up on {endpoint}: {last_error}")

    def search(
        self,
        query: Optional[Dict[str, Any]] = None,
        text: str = "***",
        page_size: int = 100,
        max_items: Optional[int] = None,
        language: str = "en",
    ) -> Iterator[Dict[str, Any]]:
        """Yield Search API results in page order."""
        if page_size < 1:
            raise ValueError("page_size must be positive")
        if max_items is not None and max_items < 1:
            return
        query = query or {"match_all": {}}
        page_number = 1
        yielded = 0
        while True:
            data = self._post_search(
                SEARCH_URL,
                query,
                text=text,
                page_number=page_number,
                page_size=page_size,
                language=language,
            )
            results = data.get("results")
            if not isinstance(results, list) or not results:
                return
            for result in results:
                if not isinstance(result, dict):
                    raise EUAPIError("Search result is not a JSON object")
                yield result
                yielded += 1
                if max_items is not None and yielded >= max_items:
                    return
            total = data.get("totalResults")
            if total is not None and yielded >= int(total):
                return
            if len(results) < page_size:
                return
            page_number += 1

    def grants_and_tenders(
        self,
        include_tenders: bool = True,
        include_grants: bool = True,
        statuses: Optional[tuple[str, ...]] = DEFAULT_STATUSES,
        **kwargs: Any,
    ) -> Iterator[Dict[str, Any]]:
        types: List[str] = []
        if include_tenders:
            types.append(TENDER_TYPE)
        if include_grants:
            types.extend(FUNDING_TYPES)
        if not types:
            raise ValueError("Include grants, tenders, or both")
        must: List[Dict[str, Any]] = [{"terms": {"type": types}}]
        if statuses:
            must.append({"terms": {"status": list(statuses)}})
        return self.search({"bool": {"must": must}}, **kwargs)

    def topic_details(
        self, identifier: str, language: str = "en"
    ) -> Iterator[Dict[str, Any]]:
        if not identifier.strip():
            raise ValueError("topic identifier must not be empty")
        return self.search(
            text=f'"{identifier}"',
            query={"match_all": {}},
            language=language,
        )

    def facets(
        self,
        query: Optional[Dict[str, Any]] = None,
        text: str = "***",
        language: str = "en",
    ) -> Dict[str, Any]:
        """Read reference-code descriptions from the Facet API."""
        return self._post_search(
            FACET_URL, query or {"match_all": {}}, text=text, language=language
        )

    def organisation(self, pic: str) -> Dict[str, Any]:
        """Read public organisation data by its nine-digit PIC."""
        if not (pic.isdigit() and len(pic) == 9):
            raise ValueError("PIC must be a nine-digit number")
        url = f"{DOCUMENT_URL}/{pic}"
        last_error: Optional[Exception] = None
        params = {"apiKey": "SEDIA_PERSON"}
        for attempt in range(1, self.max_retries + 1):
            self._limiter.wait()
            try:
                response = self._session.get(url, params=params, timeout=self.timeout)
            except (requests.ConnectionError, requests.Timeout) as exc:
                last_error = exc
            else:
                if response.status_code == 200:
                    try:
                        data = response.json()
                    except ValueError as exc:
                        raise EUAPIError(
                            f"Non-JSON response from {response.url}"
                        ) from exc
                    if not isinstance(data, dict):
                        raise EUAPIError(f"Unexpected response from {response.url}")
                    return data
                if response.status_code not in (429, 500, 502, 503, 504):
                    raise EUAPIError(
                        f"HTTP {response.status_code} from {response.url}: "
                        f"{response.text[:300]}"
                    )
                last_error = EUAPIError(
                    f"HTTP {response.status_code} from {response.url}"
                )
            if attempt < self.max_retries:
                time.sleep(self.backoff ** attempt)
        raise EUAPIError(f"Giving up on {url}: {last_error}")


def _flatten_result(result: Dict[str, Any]) -> Dict[str, Any]:
    row = {key: value for key, value in result.items() if not isinstance(value, (dict, list))}
    metadata = result.get("metadata")
    if isinstance(metadata, dict):
        for key, value in metadata.items():
            row[key] = value[0] if isinstance(value, list) and len(value) == 1 else value
    return row


def write_output(
    items: Iterator[Dict[str, Any]], path: Optional[str], fmt: str
) -> int:
    stream = open(path, "w", encoding="utf-8", newline="") if path else sys.stdout
    count = 0
    try:
        if fmt == "jsonl":
            for item in items:
                stream.write(json.dumps(item, ensure_ascii=False) + "\n")
                count += 1
        elif fmt == "json":
            rows = list(items)
            json.dump(rows, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
            count = len(rows)
        elif fmt == "csv":
            rows = [_flatten_result(item) for item in items]
            fields = list(dict.fromkeys(key for row in rows for key in row))
            writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(rows)
            count = len(rows)
        else:
            raise ValueError(fmt)
    finally:
        if path:
            stream.close()
    return count


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Read public data from the EU Funding & Tenders API."
    )
    parser.add_argument(
        "command", choices=("search", "grants", "topic", "organisation")
    )
    parser.add_argument("value", nargs="?")
    parser.add_argument("-o", "--output")
    parser.add_argument(
        "-f", "--format", choices=("jsonl", "json", "csv"), default=None
    )
    parser.add_argument("--page-size", type=int, default=100)
    parser.add_argument("--max-items", type=int)
    parser.add_argument("--language", default="en")
    parser.add_argument("--rate", type=float, default=5.0)
    parser.add_argument("-v", "--verbose", action="store_true")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(
        level=logging.INFO if args.verbose else logging.WARNING,
        format="%(levelname)s %(message)s",
    )
    fmt = args.format or (
        args.output.rsplit(".", 1)[-1].lower() if args.output else "jsonl"
    )
    if fmt not in ("jsonl", "json", "csv"):
        fmt = "jsonl"
    client = EUAPIClient(rate_per_sec=args.rate)
    try:
        if args.command == "search":
            items = client.search(
                page_size=args.page_size,
                max_items=args.max_items,
                language=args.language,
            )
        elif args.command == "grants":
            items = client.grants_and_tenders(
                page_size=args.page_size,
                max_items=args.max_items,
                language=args.language,
            )
        elif args.command == "topic":
            if not args.value:
                raise ValueError("topic requires an identifier")
            items = client.topic_details(args.value, language=args.language)
        else:
            if not args.value:
                raise ValueError("organisation requires a PIC")
            items = iter([client.organisation(args.value)])
        count = write_output(items, args.output, fmt)
        print(f"{count} record(s) written", file=sys.stderr)
        return 0
    except (EUAPIError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
