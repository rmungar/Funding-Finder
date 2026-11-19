#!/usr/bin/env python3
"""
bdns_fetch.py - Client/CLI for the public BDNS / SNPSAP REST API
(Base de Datos Nacional de Subvenciones - infosubvenciones.es).

API base : https://www.infosubvenciones.es/bdnstrans/api
Swagger  : https://www.infosubvenciones.es/bdnstrans/doc/swagger
Auth     : none (open data, JSON responses)
Terms    : https://www.infosubvenciones.es/bdnstrans/GE/es/avisolegal

Official good-practice rules this script follows:
  * max 10 GET requests/second per IP  -> built-in rate limiter (default 5/s)
  * incremental sync should use registration dates (fechaRegInicio/fechaRegFin)
    for "concesiones", not the grant date filters
  * the API may be restricted against abusive use -> retries with backoff,
    no parallel hammering

NOTE: the "concesiones" endpoints return beneficiary data that can include
natural persons. Handle it according to GDPR / the legal notice above.

Requirements: Python 3.9+, `pip install requests`

Examples
--------
  # Latest published calls
  python bdns_fetch.py ultimas --max-items 20

  # Search calls by text and date range, save as JSONL
  python bdns_fetch.py convocatorias --descripcion "digitalización" \
      --desde 01/10/2026 --hasta 14/11/2026 -o calls.jsonl

  # Full detail of one call by BDNS code
  python bdns_fetch.py detalle 932712

  # Grants awarded for a call, as CSV
  python bdns_fetch.py concesiones --numero-convocatoria 932712 -o out.csv

  # Catalogues (regions, sectors, ...)
  python bdns_fetch.py catalogo regiones

  # Store in DuckDB (pip install duckdb); re-runs update rows, no duplicates
  python bdns_fetch.py --duckdb bdns.duckdb convocatorias --desde 2026-10-01
  python bdns_fetch.py --duckdb bdns.duckdb endpoint minimis-busqueda --param descripcion=energia
  duckdb bdns.duckdb "SELECT numeroConvocatoria, descripcion FROM v_convocatorias LIMIT 5"
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import logging
import re
import sys
import threading
import time
import unicodedata
from datetime import datetime, timezone
from typing import Any, Dict, Iterator, List, Optional

import requests

BASE_URL = "https://www.infosubvenciones.es/bdnstrans/api"
DEFAULT_VPD = "GE"  # "General" portal; required by the API
MAX_PAGE_SIZE = 10000  # Upper limit accepted by the API for search endpoints
CATALOGS = (
    "actividades", "sectores", "regiones", "finalidades", "beneficiarios",
    "instrumentos", "reglamentos", "objetivos",
)

# Additional endpoints: name -> path. ALL of them are requested with
# page/pageSize and paginated automatically (see BDNSClient.paginate, which
# also copes with endpoints that return a plain list or ignore the paging
# parameters). Paths follow the naming used by the public bdns-fetch client;
# they could NOT be verified against the official Swagger from this
# environment, so check them with `-v` on first use and fix here if needed.
ENDPOINTS: Dict[str, str] = {
    "ayudasestado-busqueda": "ayudasestado/busqueda",
    "minimis-busqueda": "minimis/busqueda",
    "grandesbeneficiarios-busqueda": "grandesbeneficiarios/busqueda",
    "planesestrategicos-busqueda": "planesestrategicos/busqueda",
    "partidospoliticos-busqueda": "partidospoliticos/busqueda",
    "sanciones-busqueda": "sanciones/busqueda",
    "grandesbeneficiarios-anios": "grandesbeneficiarios/anios",
    "planesestrategicos": "planesestrategicos",
    "planesestrategicos-documentos": "planesestrategicos/documentos",
    "planesestrategicos-vigencia": "planesestrategicos/vigencia",
    "organos-agrupacion": "organos/agrupacion",
    "organos-codigo": "organos/codigo",
    "organos-codigoadmin": "organos/codigoadmin",
    "convocatorias-documentos": "convocatorias/documentos",
    "terceros": "terceros",  # redundant: concesiones/busqueda has it
}

# Natural keys used to de-duplicate rows in DuckDB (re-runs update, not duplicate).
# Anything not listed is keyed by a hash of its content; override with --key.
DEFAULT_KEYS = {
    "ultimas": "numeroConvocatoria",
    "convocatorias": "numeroConvocatoria",
    "convocatorias_detalle": "codigoBDNS",
}
EXPORTS = {"convocatorias": "convocatorias/exportar",
           "concesiones": "concesiones/exportar"}

log = logging.getLogger("bdns")


class BDNSError(RuntimeError):
    """Raised when the API returns an unrecoverable error."""


class RateLimiter:
    """Thread-safe minimum-interval limiter (requests per second)."""

    def __init__(self, rate_per_sec: float):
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


class BDNSClient:
    def __init__(
        self,
        base_url: str = BASE_URL,
        vpd: str = DEFAULT_VPD,
        rate_per_sec: float = 5.0,
        max_retries: int = 5,
        backoff: float = 2.0,
        timeout: float = 60.0,
    ):
        if rate_per_sec > 10:
            raise ValueError("Official limit is 10 requests/second per IP.")
        self.base_url = base_url.rstrip("/")
        self.vpd = vpd
        self.max_retries = max_retries
        self.backoff = backoff
        self.timeout = timeout
        self._limiter = RateLimiter(rate_per_sec)
        self._session = requests.Session()
        self._session.headers.update({
            "Accept": "application/json",
            "User-Agent": "bdns-fetch-script/1.0 (open-data client)",
        })

    # ------------------------------------------------------------------ core
    def _get(self, path: str, params: Optional[Dict[str, Any]] = None,
             raw: bool = False) -> Any:
        url = f"{self.base_url}/{path.lstrip('/')}"
        params = {k: v for k, v in (params or {}).items() if v not in (None, "")}
        params.setdefault("vpd", self.vpd)

        last_exc: Optional[Exception] = None
        for attempt in range(1, self.max_retries + 1):
            self._limiter.wait()
            try:
                resp = self._session.get(url, params=params, timeout=self.timeout)
            except (requests.ConnectionError, requests.Timeout) as exc:
                last_exc = exc
                log.warning("Network error (%s) attempt %d/%d", exc, attempt, self.max_retries)
            else:
                if resp.status_code == 200:
                    if raw:
                        return resp.content
                    try:
                        return resp.json()
                    except ValueError as exc:
                        raise BDNSError(f"Non-JSON response from {resp.url}") from exc
                if resp.status_code in (429, 500, 502, 503, 504):
                    last_exc = BDNSError(f"HTTP {resp.status_code} from {resp.url}")
                    retry_after = resp.headers.get("Retry-After")
                    wait = float(retry_after) if retry_after and retry_after.isdigit() \
                        else self.backoff ** attempt
                    log.warning("HTTP %d, retrying in %.1fs (%d/%d)",
                                resp.status_code, wait, attempt, self.max_retries)
                    time.sleep(wait)
                    continue
                # 4xx other than 429: caller error, don't retry
                raise BDNSError(f"HTTP {resp.status_code} from {resp.url}: {resp.text[:300]}")
            time.sleep(self.backoff ** attempt)
        raise BDNSError(f"Giving up on {url}: {last_exc}")

    def paginate(self, path: str, params: Optional[Dict[str, Any]] = None,
                 page_size: int = 100, max_items: Optional[int] = None,
                 start_page: int = 0) -> Iterator[Dict[str, Any]]:
        """Iterate over all items of a Spring-style paged endpoint
        (response: content[], totalElements, totalPages, number, last)."""
        page_size = max(1, min(page_size, MAX_PAGE_SIZE))
        params = dict(params or {})
        page, yielded = start_page, 0
        prev_sig: Optional[str] = None
        while True:
            data = self._get(path, {**params, "page": page, "pageSize": page_size})
            if isinstance(data, list):
                # Plain list: endpoint isn't paginated -> one response is everything.
                items, paged = data, False
            elif isinstance(data, dict) and isinstance(data.get("content"), list):
                items, paged = data["content"], True
            else:
                # Single object (no "content"): yield it and stop.
                items, paged = [data], False
            if page == start_page and paged:
                log.info("%s: totalElements=%s totalPages=%s",
                         path, data.get("totalElements"), data.get("totalPages"))
            # Guard: an endpoint that ignores `page` would return the same
            # content forever -> stop when a page repeats the previous one.
            sig = hashlib.sha1(json.dumps(items, sort_keys=True, default=str)
                               .encode()).hexdigest()
            if sig == prev_sig:
                log.warning("%s: page %d repeats page %d; endpoint ignores paging, stopping",
                            path, page, page - 1)
                return
            prev_sig = sig
            for item in items:
                yield item
                yielded += 1
                if max_items is not None and yielded >= max_items:
                    return
            if not paged or not items or data.get("last") is True:
                return
            if data.get("totalPages") is not None and page + 1 >= data["totalPages"]:
                return
            page += 1

    # ------------------------------------------------------------- endpoints
    def ultimas(self, **kw) -> Iterator[Dict[str, Any]]:
        """Latest published calls (convocatorias)."""
        return self.paginate("convocatorias/ultimas", **kw)

    def convocatorias(self, descripcion: Optional[str] = None,
                      fecha_desde: Optional[str] = None,
                      fecha_hasta: Optional[str] = None,
                      numero_convocatoria: Optional[str] = None,
                      tipo_administracion: Optional[str] = None,
                      order: str = "fechaRecepcion", direccion: str = "desc",
                      extra: Optional[Dict[str, Any]] = None,
                      **kw) -> Iterator[Dict[str, Any]]:
        """Search calls. Dates must be dd/mm/yyyy. tipoAdministracion:
        C=estatal, A=autonómica, L=local, O=otros."""
        params = {
            "descripcion": descripcion,
            "fechaDesde": fecha_desde,
            "fechaHasta": fecha_hasta,
            "numeroConvocatoria": numero_convocatoria,
            "tipoAdministracion": tipo_administracion,
            "order": order,
            "direccion": direccion,
            **(extra or {}),
        }
        return self.paginate("convocatorias/busqueda", params, **kw)

    def convocatoria_detalle(self, numero: str) -> Dict[str, Any]:
        """Full detail of one call by BDNS code (numConv)."""
        return self._get("convocatorias", {"numConv": numero})

    def concesiones(self, numero_convocatoria: Optional[str] = None,
                    nif_cif: Optional[str] = None,
                    fecha_reg_inicio: Optional[str] = None,
                    fecha_reg_fin: Optional[str] = None,
                    extra: Optional[Dict[str, Any]] = None,
                    **kw) -> Iterator[Dict[str, Any]]:
        """Grants awarded. Use fechaRegInicio/Fin for incremental sync."""
        params = {
            "numeroConvocatoria": numero_convocatoria,
            "nifCif": nif_cif,
            "fechaRegInicio": fecha_reg_inicio,
            "fechaRegFin": fecha_reg_fin,
            **(extra or {}),
        }
        return self.paginate("concesiones/busqueda", params, **kw)

    def catalogo(self, name: str, **params) -> Any:
        if name not in CATALOGS:
            raise ValueError(f"Unknown catalogue '{name}'. Choose from: {', '.join(CATALOGS)}")
        return self._get(name, params)

    def organos(self, id_admon: str = "C") -> Any:
        """Organisms by administration type (C, A, L, O)."""
        return self._get("organos", {"idAdmon": id_admon})

    def documento_pdf(self, doc_id: int) -> bytes:
        return self._get("convocatorias/pdf", {"id": doc_id}, raw=True)

    def fetch(self, name: str, params: Optional[Dict[str, Any]] = None,
              paged: bool = True, **kw) -> Iterator[Any]:
        """Generic access to every endpoint in ENDPOINTS, paginated
        automatically. paged=False sends one request without page/pageSize
        (for endpoints that reject those parameters)."""
        if name not in ENDPOINTS:
            raise ValueError(f"Unknown endpoint '{name}'. Choose from: {', '.join(ENDPOINTS)}")
        path = ENDPOINTS[name]
        if paged:
            return self.paginate(path, params, **kw)
        data = self._get(path, params)
        if isinstance(data, dict) and isinstance(data.get("content"), list):
            data = data["content"]
        return iter(data if isinstance(data, list) else [data])

    def export(self, kind: str, tipo_doc: str = "csv", page_size: int = MAX_PAGE_SIZE,
               params: Optional[Dict[str, Any]] = None, page: int = 0) -> bytes:
        """Bulk export (same filters as the search). Without pageSize the API
        silently returns only 50 rows; the cap is 10000 rows per request."""
        if kind not in EXPORTS:
            raise ValueError(f"kind must be one of {', '.join(EXPORTS)}")
        return self._get(EXPORTS[kind], {**(params or {}), "tipoDoc": tipo_doc,
                                         "page": page, "pageSize": page_size}, raw=True)


# ----------------------------------------------------------------- output
def _flatten(item: Dict[str, Any], prefix: str = "") -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for k, v in item.items():
        key = f"{prefix}{k}"
        if isinstance(v, dict):
            out.update(_flatten(v, key + "."))
        elif isinstance(v, (list, tuple)):
            out[key] = json.dumps(v, ensure_ascii=False)
        else:
            out[key] = v
    return out


def write_output(items: Iterator[Any], path: Optional[str], fmt: str) -> int:
    """Stream items to stdout/file as jsonl | json | csv. Returns count."""
    fh = open(path, "w", encoding="utf-8", newline="") if path else sys.stdout
    count = 0
    try:
        if fmt == "jsonl":
            for it in items:
                fh.write(json.dumps(it, ensure_ascii=False) + "\n")
                count += 1
        elif fmt == "json":
            rows = list(items)
            json.dump(rows, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
            count = len(rows)
        elif fmt == "csv":
            rows = [_flatten(r) if isinstance(r, dict) else {"value": r} for r in items]
            fields: List[str] = []
            for r in rows:
                for k in r:
                    if k not in fields:
                        fields.append(k)
            w = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
            w.writeheader()
            w.writerows(rows)
            count = len(rows)
        else:
            raise ValueError(fmt)
    finally:
        if path:
            fh.close()
    return count


def write_duckdb(items: Iterator[Any], db_path: str, endpoint: str,
                 key: Optional[str] = None, batch_size: int = 1000) -> int:
    """Store records in a DuckDB file.

    One table `records(_endpoint, _key, _fetched_at, data JSON)` holds every
    endpoint, primary key (_endpoint, _key). _key is the value of `key` in the
    record, or a content hash when there is none, so re-running the script
    updates existing rows instead of duplicating them. After loading, a view
    `v_<endpoint>` exposes the JSON fields as columns (all VARCHAR; cast in SQL).
    """
    try:
        import duckdb
    except ImportError as exc:
        raise BDNSError("DuckDB output needs the package: pip install duckdb") from exc

    con = duckdb.connect(db_path)
    try:
        con.execute("""
            CREATE TABLE IF NOT EXISTS records (
                _endpoint   VARCHAR   NOT NULL,
                _key        VARCHAR   NOT NULL,
                _fetched_at TIMESTAMP NOT NULL,
                data        JSON      NOT NULL,
                PRIMARY KEY (_endpoint, _key))""")
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        batch: List[tuple] = []
        n = 0

        def flush() -> None:
            if batch:
                con.executemany("INSERT OR REPLACE INTO records VALUES (?, ?, ?, ?)", batch)
                batch.clear()

        for it in items:
            # Every detail record repeats a ~1 KB legal notice ("advertencia");
            # don't store it a million times. The notice still applies:
            # https://www.infosubvenciones.es/bdnstrans/GE/es/avisolegal
            if isinstance(it, dict) and "advertencia" in it:
                it = {k: v for k, v in it.items() if k != "advertencia"}
            text = json.dumps(it, ensure_ascii=False, sort_keys=True, default=str)
            k = it.get(key) if key and isinstance(it, dict) else None
            k = str(k) if k is not None else hashlib.sha1(text.encode()).hexdigest()
            batch.append((endpoint, k, now, text))
            n += 1
            if len(batch) >= batch_size:
                flush()
        flush()

        # Convenience view with one column per top-level JSON field.
        keys = [r[0] for r in con.execute(
            "SELECT DISTINCT unnest(json_keys(data)) FROM records "
            "WHERE _endpoint = ? AND json_type(data) = 'OBJECT' ORDER BY 1",
            [endpoint]).fetchall()]
        if keys:
            cols = ", ".join(
                "json_extract_string(data, '$.\"{0}\"') AS \"{0}\"".format(k.replace('"', ""))
                for k in keys)
            view = "v_" + re.sub(r"\W", "_", endpoint)
            ep = endpoint.replace("'", "''")
            con.execute(f'CREATE OR REPLACE VIEW "{view}" AS '
                        f"SELECT _fetched_at, {cols} FROM records WHERE _endpoint = '{ep}'")
            log.info("view \"%s\" created with %d columns", view, len(keys))
    finally:
        con.close()
    return n


def _norm(value: Any) -> str:
    """Lower-case, accent-free, trimmed text ('Programación' -> 'programacion')."""
    text = unicodedata.normalize("NFKD", str(value))
    return text.encode("ascii", "ignore").decode().lower().strip()


def _sector_entries(record: Any) -> List[tuple]:
    """(code, description) pairs, normalised, from the record's `sectores`
    list, which looks like [{"descripcion": "...", "codigo": "K"}, ...]."""
    sect = record.get("sectores") if isinstance(record, dict) else None
    out: List[tuple] = []
    for e in sect if isinstance(sect, list) else []:
        if isinstance(e, dict):
            out.append((_norm(e.get("codigo", "")), _norm(e.get("descripcion", ""))))
        elif e is not None:
            out.append(("", _norm(e)))
    return out


def sector_verdict(record: Any, wanted: List[str], max_sectors: Optional[int] = None) -> str:
    """Classify a call as 'match', 'too_many' (lists a wanted sector but more
    than max_sectors sectors in total), 'no_match' or 'no_sectors' (empty list).

    Sector codes are single letters (CNAE sections A-V), so a one-letter term
    must equal the code exactly; longer terms are matched as an accent- and
    case-insensitive substring of the sector name. max_sectors skips calls that
    list more than N sectors: a call listing all 21 is effectively open to
    every sector, which is noise when you want sector-specific funding."""
    entries = _sector_entries(record)
    if not entries:
        return "no_sectors"
    hit = any(w == code or (len(w) > 1 and w in desc)
              for w in (_norm(x) for x in wanted) if w
              for code, desc in entries)
    if not hit:
        return "no_match"
    if max_sectors is not None and len(entries) > max_sectors:
        return "too_many"
    return "match"


def sector_match(record: Any, wanted: List[str], max_sectors: Optional[int] = None) -> bool:
    return sector_verdict(record, wanted, max_sectors) == "match"


def beneficiary_match(record: Any, wanted: List[str]) -> bool:
    """True if any wanted term is a substring (ignoring case and accents) of the
    call's `tiposBeneficiarios` descriptions, e.g. 'PYME Y PERSONAS FÍSICAS QUE
    DESARROLLAN ACTIVIDAD ECONÓMICA' or 'PERSONAS FÍSICAS QUE NO DESARROLLAN
    ACTIVIDAD ECONÓMICA'."""
    tb = record.get("tiposBeneficiarios") if isinstance(record, dict) else None
    descs = [_norm(e.get("descripcion", "") if isinstance(e, dict) else e)
             for e in (tb if isinstance(tb, list) else [])]
    return any(w in d for w in (_norm(x) for x in wanted) if w for d in descs)


def filter_by_sector(client: "BDNSClient", items: Iterator[Any], wanted: List[str],
                     stats: Dict[str, int], max_sectors: Optional[int] = None,
                     beneficiarios: Optional[List[str]] = None) -> Iterator[Any]:
    """Keep only calls whose detail record lists a matching business sector.
    Search results don't include sectors, so each call costs one extra detail
    request (unless the record already carries `sectores`). Yields the light
    record merged with its detail."""
    for it in items:
        if not isinstance(it, dict):
            continue
        stats["checked"] += 1
        if "sectores" in it:
            detail = it
        else:
            num = it.get("numeroConvocatoria")
            if not num:
                continue
            try:
                detail = {**it, **client.convocatoria_detalle(num)}
            except BDNSError as exc:
                log.warning("detail for %s failed: %s", num, exc)
                continue
        if stats["checked"] % 50 == 0:
            log.info("checked %d calls, %d matched", stats["checked"], stats["matched"])
        verdict = sector_verdict(detail, wanted, max_sectors) if wanted else "match"
        if verdict == "match" and beneficiarios and not beneficiary_match(detail, beneficiarios):
            verdict = "no_beneficiary"
        stats[verdict] = stats.get(verdict, 0) + 1
        if verdict == "match":
            stats["matched"] += 1
            yield detail


def _label(args: argparse.Namespace) -> str:
    """Name under which a command's records are stored in DuckDB."""
    if args.cmd == "endpoint":
        return args.name
    if args.cmd == "catalogo":
        return f"catalogo_{args.name}"
    if args.cmd == "detalle" or (args.cmd == "convocatorias" and getattr(args, "detalle", False)) \
            or getattr(args, "sector", None) or getattr(args, "beneficiario", None):
        return "convocatorias_detalle"
    return args.cmd


def _date(value: str) -> str:
    """Accept dd/mm/yyyy or yyyy-mm-dd; return dd/mm/yyyy (API format)."""
    for f in ("%d/%m/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(value, f).strftime("%d/%m/%Y")
        except ValueError:
            pass
    raise argparse.ArgumentTypeError(f"Invalid date '{value}' (use dd/mm/yyyy or yyyy-mm-dd)")


# -------------------------------------------------------------------- CLI
def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Fetch data from the BDNS/SNPSAP open API.")
    p.add_argument("-o", "--output", help="Output file (default: stdout)")
    p.add_argument("-f", "--format", choices=("jsonl", "json", "csv"), default=None,
                   help="Output format (default: from file extension, else jsonl)")
    p.add_argument("--rate", type=float, default=5.0, help="Requests/second (max 10, default 5)")
    p.add_argument("--vpd", default=DEFAULT_VPD, help="Portal code (default GE)")
    p.add_argument("--duckdb", metavar="FILE",
                   help="Store results in this DuckDB file instead of -o (pip install duckdb)")
    p.add_argument("--key", metavar="FIELD",
                   help="Record field used as the DuckDB row key so re-runs update rows "
                        "(default: known key per command, else a content hash)")
    p.add_argument("-v", "--verbose", action="store_true")

    def paging(sp):
        sp.add_argument("--page-size", type=int, default=100)
        sp.add_argument("--max-items", type=int, default=None,
                        help="Stop after N items (recommended while testing)")

    sub = p.add_subparsers(dest="cmd", required=True)

    sector_help = ("Keep only calls listing this business sector; repeatable = OR. A single "
                   "letter (A-V) matches the CNAE section code exactly (K = telecom/IT); longer "
                   "text matches the sector name, ignoring case and accents. Costs 1 extra "
                   "request per call scanned; --max-items limits calls SCANNED, not matches.")
    beneficiario_help = ("Keep only calls open to this beneficiary type; repeatable = OR. Text "
                         "match ignoring case and accents, e.g. --beneficiario pyme. Values seen: "
                         "'PYME Y PERSONAS FÍSICAS QUE DESARROLLAN ACTIVIDAD ECONÓMICA', "
                         "'PERSONAS FÍSICAS QUE NO DESARROLLAN ...', 'PERSONAS JURÍDICAS QUE NO "
                         "DESARROLLAN ...' (list all: `catalogo beneficiarios`). Beware that "
                         "'desarrollan actividad' also matches the 'NO desarrollan' types; "
                         "use 'pyme' or 'que desarrollan'.")
    max_sectors_help = ("With --sector: skip calls listing more than N sectors (a call listing "
                        "all 21 is open to everyone, e.g. --max-sectors 5).")

    sp = sub.add_parser("ultimas", help="Latest published calls"); paging(sp)
    sp.add_argument("--sector", action="append", metavar="SECTOR", help=sector_help)
    sp.add_argument("--max-sectors", type=int, metavar="N", help=max_sectors_help)
    sp.add_argument("--beneficiario", action="append", metavar="TEXT", help=beneficiario_help)

    sp = sub.add_parser("convocatorias", help="Search calls"); paging(sp)
    sp.add_argument("--descripcion")
    sp.add_argument("--desde", type=_date, help="dd/mm/yyyy or yyyy-mm-dd")
    sp.add_argument("--hasta", type=_date)
    sp.add_argument("--numero-convocatoria")
    sp.add_argument("--tipo-administracion", choices=("C", "A", "L", "O"),
                    help="C=estatal A=autonómica L=local O=otros")
    sp.add_argument("--detalle", action="store_true",
                    help="Fetch full detail for each result (1 extra request per item)")
    sp.add_argument("--sector", action="append", metavar="SECTOR", help=sector_help)
    sp.add_argument("--max-sectors", type=int, metavar="N", help=max_sectors_help)
    sp.add_argument("--beneficiario", action="append", metavar="TEXT", help=beneficiario_help)

    sp = sub.add_parser("detalle", help="Full detail of one call")
    sp.add_argument("numero", help="BDNS code (numConv)")

    sp = sub.add_parser("concesiones", help="Awarded grants (may contain personal data)"); paging(sp)
    sp.add_argument("--numero-convocatoria")
    sp.add_argument("--nif-cif")
    sp.add_argument("--reg-inicio", type=_date, help="Registration date from (incremental sync)")
    sp.add_argument("--reg-fin", type=_date)

    sp = sub.add_parser("catalogo", help="Reference catalogues")
    sp.add_argument("name", choices=CATALOGS)

    sp = sub.add_parser("organos", help="Organisms by administration type")
    sp.add_argument("--id-admon", default="C", choices=("C", "A", "L", "O"))

    sp = sub.add_parser("endpoint", help="Any other endpoint (see ENDPOINTS); filters via --param")
    paging(sp)
    sp.add_argument("name", choices=sorted(ENDPOINTS))
    sp.add_argument("--no-paging", action="store_true",
                    help="Single request without page/pageSize (if the endpoint rejects them)")
    sp.add_argument("--param", action="append", default=[], metavar="KEY=VALUE",
                    help="Query parameter, repeatable (e.g. --param descripcion=energia)")

    sp = sub.add_parser("exportar", help="Bulk CSV/XLSX export (binary file, needs -o)")
    sp.add_argument("kind", choices=sorted(EXPORTS))
    sp.add_argument("--tipo-doc", default="csv", choices=("csv", "xlsx", "pdf"))
    sp.add_argument("--export-page-size", type=int, default=MAX_PAGE_SIZE)
    sp.add_argument("--param", action="append", default=[], metavar="KEY=VALUE")

    return p


def _kv(pairs: List[str]) -> Dict[str, str]:
    out: Dict[str, str] = {}
    for p in pairs:
        if "=" not in p:
            raise ValueError(f"--param expects KEY=VALUE, got '{p}'")
        k, v = p.split("=", 1)
        out[k.strip()] = v
    return out


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(level=logging.INFO if args.verbose else logging.WARNING,
                        format="%(levelname)s %(message)s")
    fmt = args.format
    if fmt is None:
        fmt = (args.output or "").rsplit(".", 1)[-1].lower() if args.output else "jsonl"
        fmt = fmt if fmt in ("jsonl", "json", "csv") else "jsonl"

    client = BDNSClient(vpd=args.vpd, rate_per_sec=args.rate)
    stats: Dict[str, int] = {"checked": 0, "matched": 0}
    pg = {}
    if hasattr(args, "page_size"):
        pg = {"page_size": args.page_size, "max_items": args.max_items}

    try:
        if args.cmd == "ultimas":
            items: Iterator[Any] = client.ultimas(**pg)
        elif args.cmd == "convocatorias":
            items = client.convocatorias(
                descripcion=args.descripcion, fecha_desde=args.desde, fecha_hasta=args.hasta,
                numero_convocatoria=args.numero_convocatoria,
                tipo_administracion=args.tipo_administracion, **pg)
            if args.detalle:
                base = items
                items = (client.convocatoria_detalle(i["numeroConvocatoria"]) for i in base)
        elif args.cmd == "detalle":
            items = iter([client.convocatoria_detalle(args.numero)])
        elif args.cmd == "concesiones":
            items = client.concesiones(
                numero_convocatoria=args.numero_convocatoria, nif_cif=args.nif_cif,
                fecha_reg_inicio=args.reg_inicio, fecha_reg_fin=args.reg_fin, **pg)
        elif args.cmd == "catalogo":
            data = client.catalogo(args.name)
            items = iter(data if isinstance(data, list) else [data])
        elif args.cmd == "organos":
            data = client.organos(args.id_admon)
            items = iter(data if isinstance(data, list) else [data])
        elif args.cmd == "endpoint":
            items = client.fetch(args.name, _kv(args.param),
                                 paged=not args.no_paging, **pg)
        elif args.cmd == "exportar":
            if args.duckdb:
                raise ValueError("exportar produces a CSV/XLSX file; --duckdb doesn't apply")
            if not args.output:
                raise ValueError("exportar writes a binary file: pass -o FILE")
            blob = client.export(args.kind, args.tipo_doc, args.export_page_size,
                                 _kv(args.param))
            with open(args.output, "wb") as fh:
                fh.write(blob)
            print(f"{len(blob)} bytes written to {args.output}", file=sys.stderr)
            return 0
        else:  # pragma: no cover
            return 2
        sector = getattr(args, "sector", None)
        benef = getattr(args, "beneficiario", None)
        if getattr(args, "max_sectors", None) is not None and not sector:
            raise ValueError("--max-sectors only works together with --sector")
        if sector or benef:
            items = filter_by_sector(client, items, sector or [], stats,
                                     getattr(args, "max_sectors", None), benef)
        if args.duckdb:
            if args.output:
                raise ValueError("use either -o or --duckdb, not both")
            label = _label(args)
            n = write_duckdb(items, args.duckdb, label, args.key or DEFAULT_KEYS.get(label))
            view = "v_" + re.sub(r"\W", "_", label)
            dest = f"DuckDB {args.duckdb} (table records, view {view})"
        else:
            n = write_output(items, args.output, fmt)
            dest = args.output
    except (BDNSError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Interrupted.", file=sys.stderr)
        return 130

    if stats["checked"]:
        print(f"Filter: {stats['matched']} of {stats['checked']} scanned calls matched",
              file=sys.stderr)
        print("  rejected: "
              f"{stats.get('no_sectors', 0)} list no sectors, "
              f"{stats.get('no_match', 0)} list only other sectors, "
              f"{stats.get('too_many', 0)} include the sector but exceed --max-sectors, "
              f"{stats.get('no_beneficiary', 0)} fit the sector but not the beneficiary type",
              file=sys.stderr)
    print(f"{n} record(s) written" + (f" to {dest}" if dest else ""), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())