"""Fuente dlt para la API BDNS (infosubvenciones.es).

Reutiliza BDNSClient de BDNS_API.py (rate limiter 5 req/s, reintentos con
backoff, paginación Spring), de modo que dlt solo se ocupa de lo suyo:
esquema, tablas hijas, merge y estado.

Tablas que genera en el esquema `raw_bdns`:
  convocatorias                       una fila por convocatoria (búsqueda + detalle)
  convocatorias__sectores             tabla hija (lista `sectores`)
  convocatorias__tipos_beneficiarios  tabla hija (lista `tiposBeneficiarios`)
  ... (el resto de listas anidadas del detalle, cada una en su tabla hija)
  cat_<nombre>                        catálogos (sectores, regiones, ...), reemplazo total

El estado de sincronización vive en dlt.  Si el pipeline se recrea (por
ejemplo en CI), se reconstruye desde la propia DuckDB con
``_state_from_db``: última fecha de recepción y convocatorias que siguen
abiertas.
"""
from __future__ import annotations

import logging
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Iterator, Optional

import dlt

from src.funding_finder import config
from src.funding_finder.extraction.BDNS_API import CATALOGS, BDNSClient, BDNSError

log = logging.getLogger("bdns.dlt")

BASE_URL = "https://www.infosubvenciones.es/bdnstrans/api"


# ---------------------------------------------------------------- helpers
def parse_date(value: Any) -> Optional[date]:
    """Acepta 'YYYY-MM-DD[...]', 'dd/mm/yyyy' o epoch en milisegundos."""
    if value in (None, ""):
        return None
    if isinstance(value, (int, float)) and value > 10_000_000_000:
        return datetime.fromtimestamp(value / 1000, tz=timezone.utc).date()
    text = str(value).strip()[:10]
    for fmt in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def api_date(d: date) -> str:
    """Formato que exige la API: dd/mm/yyyy."""
    return d.strftime("%d/%m/%Y")


PENDING_PLAZO_DAYS = 90


def _as_bool(value: Any) -> Optional[bool]:
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in {"true", "1", "si", "sí", "s", "yes"}:
        return True
    if text in {"false", "0", "no", "n"}:
        return False
    return None


def is_open(record: Dict[str, Any], today: date) -> bool:
    """Whether a BDNS call should still be refreshed.

    The API's ``abierto`` flag wins when present.  Otherwise the deadline is
    used; a call without a deadline stays in the refresh loop for a while in
    case the deadline is published later.
    """
    abierto = _as_bool(record.get("abierto"))
    if abierto is False:
        return False
    fin = parse_date(record.get("fechaFinSolicitud"))
    if fin is not None:
        return fin >= today
    if abierto is True:
        return True
    rec = parse_date(record.get("fechaRecepcion"))
    return rec is not None and (today - rec).days <= PENDING_PLAZO_DAYS


def build_record(client: BDNSClient, num: str,
                 light: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Registro ligero de la búsqueda + detalle completo, sin el aviso legal
    de ~1 KB que la API repite en cada detalle."""
    detail = client.convocatoria_detalle(num)
    if not isinstance(detail, dict):
        raise BDNSError(f"detalle de {num} no es un objeto JSON")
    detail = {k: v for k, v in detail.items() if k != "advertencia"}
    record = {**(light or {}), **detail}
    record["numeroConvocatoria"] = str(num)
    record["ingested_at"] = datetime.now(timezone.utc).isoformat()
    return record


def _state_from_db(
    db_path: Optional[str],
    today: date,
    max_refresh_age_days: int,
) -> tuple[Optional[str], Dict[str, str]]:
    """Rebuild the incremental state from the raw DuckDB tables.

    Used only when dlt's own state is empty, so a fresh ``.dlt_pipelines``
    folder does not force a full backfill or lose the open-call watchlist.
    """
    if not db_path:
        return None, {}
    path = Path(db_path)
    if not path.is_file():
        return None, {}
    try:
        import duckdb

        con = duckdb.connect(str(path), read_only=True)
    except Exception as exc:  # pragma: no cover - depends on local file state
        log.warning("No se pudo leer el estado desde %s: %s", path, exc)
        return None, {}

    try:
        exists = con.execute(
            "select count(*) from information_schema.tables "
            "where table_schema = 'raw_bdns' and table_name = 'convocatorias'"
        ).fetchone()[0]
        if not exists:
            return None, {}

        last_iso = con.execute(
            """
            select max(coalesce(
                try_strptime(substr(fecha_recepcion, 1, 10), '%Y-%m-%d')::date,
                try_strptime(substr(fecha_recepcion, 1, 10), '%d/%m/%Y')::date,
                case when try_cast(fecha_recepcion as bigint) > 10000000000
                     then epoch_ms(try_cast(fecha_recepcion as bigint))::date end
            ))::varchar
            from raw_bdns.convocatorias
            """
        ).fetchone()[0]

        open_rows = con.execute(
            """
            select numero_convocatoria, fecha_recepcion
            from raw_bdns.convocatorias
            where coalesce(lower(cast(abierto as varchar)), '') not in ('false', '0')
              and (
                  fecha_fin_solicitud is null
                  or try_strptime(substr(fecha_fin_solicitud, 1, 10), '%Y-%m-%d')::date >= current_date
                  or try_strptime(substr(fecha_fin_solicitud, 1, 10), '%d/%m/%Y')::date >= current_date
              )
              and try_strptime(substr(fecha_recepcion, 1, 10), '%Y-%m-%d')::date
                  >= current_date - ?
            """,
            [max_refresh_age_days],
        ).fetchall()
        open_calls = {
            str(num): (parse_date(rec) or today).isoformat()
            for num, rec in open_rows
            if num
        }
    except Exception as exc:  # pragma: no cover - schema drift or empty DB
        log.warning("Estado desde DuckDB no disponible: %s", exc)
        return None, {}
    finally:
        con.close()

    return (str(last_iso) if last_iso else None), open_calls


# ---------------------------------------------------------------- source
@dlt.source(name="bdns")
def bdns_source(
    base_url: Optional[str] = None,
    rate_per_sec: Optional[float] = None,
    initial_date: Optional[str] = None,
    overlap_days: int = 7,
    page_size: int = 100,
    max_items: Optional[int] = None,
    max_refresh_age_days: int = 365,
    include_catalogs: bool = True,
    tipo_administracion: Optional[str] = None,
    db_path: Optional[str] = None,
):
    """
    base_url              API base URL (default: config)
    initial_date          primera carga: convocatorias desde esta fecha (YYYY-MM-DD)
    overlap_days          cada semana se vuelve a pedir desde (última fecha - N días);
                          el merge evita duplicados y cubre registros tardíos
    max_items             límite de convocatorias nuevas por ejecución (solo para pruebas)
    max_refresh_age_days  deja de refrescar convocatorias "abiertas" más antiguas que esto
                          (evita seguir para siempre las que no tienen fecha de fin)
    tipo_administracion   C/A/L/O; None = todas
    db_path               DuckDB de la que reconstruir el estado si dlt no lo tiene
    """
    base_url = base_url or config.bdns_base_url()
    rate_per_sec = rate_per_sec or config.rate_limit()
    initial_date = initial_date or config.bdns_initial_date()
    client = BDNSClient(base_url=base_url, rate_per_sec=rate_per_sec)
    today = date.today()

    @dlt.resource(name="convocatorias", write_disposition="merge",
                  primary_key="numeroConvocatoria")
    def convocatorias() -> Iterator[Dict[str, Any]]:
        # Estado persistente (se guarda en el destino junto con la carga):
        #   last_fecha_recepcion: ISO de la convocatoria más reciente ya cargada
        #   open_calls: {numero: fechaRecepcion ISO} de las que seguían abiertas
        #               (o fallaron) y hay que volver a pedir la próxima semana
        state = dlt.current.resource_state()
        db_last, db_open = _state_from_db(db_path, today, max_refresh_age_days)
        open_calls: Dict[str, str] = state.setdefault("open_calls", {})
        if not open_calls and db_open:
            open_calls.update(db_open)
        # Until a run covers the whole initial window, keep starting from
        # ``initial_date``.  This also covers older state files created before
        # the ``backfill_complete`` flag existed: the first run after the
        # upgrade re-reads the window (merge deduplicates) instead of silently
        # skipping everything older than the newest 100 rows.
        if state.get("backfill_complete") is not True:
            last_iso = initial_date
        else:
            last_iso = state.get("last_fecha_recepcion") or db_last or initial_date

        since = (parse_date(last_iso) or parse_date(initial_date)) - timedelta(days=overlap_days)
        newest = parse_date(last_iso) or parse_date(initial_date)
        seen: set = set()
        n_new = n_refreshed = n_failed = 0

        def track(num: str, record: Dict[str, Any]) -> None:
            rec_date = parse_date(record.get("fechaRecepcion"))
            still_open = is_open(record, today)
            too_old = rec_date is not None and \
                (today - rec_date).days > max_refresh_age_days
            if still_open and not too_old:
                open_calls[num] = rec_date.isoformat() if rec_date else today.isoformat()
            else:
                open_calls.pop(num, None)

        # 1) Convocatorias nuevas (búsqueda desde `since`) + su detalle
        log.info("Buscando convocatorias desde %s", api_date(since))
        for light in client.convocatorias(
            fecha_desde=api_date(since),
            page_size=page_size,
            max_items=max_items,
            tipo_administracion=tipo_administracion,
        ):
            num = str(light.get("numeroConvocatoria") or "")
            if not num or num in seen:
                continue
            seen.add(num)
            try:
                record = build_record(client, num, light)
            except BDNSError as exc:
                log.warning("detalle de %s falló (%s); se reintenta la próxima semana", num, exc)
                open_calls[num] = (parse_date(light.get("fechaRecepcion")) or today).isoformat()
                n_failed += 1
                continue
            rd = parse_date(record.get("fechaRecepcion"))
            if rd and rd > newest:
                newest = rd
            track(num, record)
            n_new += 1
            yield record

        # 2) Refresco de las que seguían abiertas: capta cambios de plazo/estado
        for num in list(open_calls):
            if num in seen:
                continue
            try:
                light = next(iter(client.convocatorias(numero_convocatoria=num,
                                                       page_size=1, max_items=1)), None)
            except BDNSError:
                light = None
            try:
                record = build_record(client, num, light)
            except BDNSError as exc:
                log.warning("refresco de %s falló: %s", num, exc)
                n_failed += 1
                continue
            track(num, record)
            n_refreshed += 1
            yield record

        # ``--max-items`` is a validation cap, not a backfill cursor.  If the
        # search was truncated, keep the previous high-water mark so the next
        # run without a cap still fetches the whole configured window instead of
        # jumping straight to the newest dates.
        truncated = max_items is not None and len(seen) >= max_items
        if truncated:
            state["backfill_complete"] = False
            log.warning(
                "max_items=%s alcanzado: no se avanza la fecha de la carga inicial. "
                "Ejecuta sin --max-items para completar el backfill.",
                max_items,
            )
        else:
            state["backfill_complete"] = True
            state["last_fecha_recepcion"] = newest.isoformat()
        log.info("convocatorias: %d nuevas, %d refrescadas, %d fallidas, %d abiertas en seguimiento",
                 n_new, n_refreshed, n_failed, len(open_calls))

    yield convocatorias

    if include_catalogs:
        for name in CATALOGS:
            def make(cat: str):
                @dlt.resource(name=f"cat_{cat}", write_disposition="replace")
                def catalogo() -> Iterator[Dict[str, Any]]:
                    data = client.catalogo(cat)
                    if isinstance(data, dict) and isinstance(data.get("content"), list):
                        data = data["content"]
                    yield from (data if isinstance(data, list) else [data])
                return catalogo
            yield make(name)
