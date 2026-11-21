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
"""
from __future__ import annotations

import logging
import os
from datetime import date, datetime, timedelta
from typing import Any, Dict, Iterator, Optional

import dlt

from src.funding_finder.extraction.BDNS_API import CATALOGS, BDNSClient, BDNSError

log = logging.getLogger("bdns.dlt")

BASE_URL = os.environ.get("BDNS_BASE_URL", "https://www.infosubvenciones.es/bdnstrans/api")


# ---------------------------------------------------------------- helpers
def parse_date(value: Any) -> Optional[date]:
    """Acepta 'YYYY-MM-DD[...]', 'dd/mm/yyyy' o epoch en milisegundos."""
    if value in (None, ""):
        return None
    if isinstance(value, (int, float)) and value > 10_000_000_000:
        return datetime.utcfromtimestamp(value / 1000).date()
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


def is_open(record: Dict[str, Any], today: date) -> Optional[bool]:
    """True/False si se puede deducir; None si el registro no trae datos de plazo."""
    abierto = record.get("abierto")
    if abierto is False:
        return False
    fin = parse_date(record.get("fechaFinSolicitud"))
    if fin is not None:
        return fin >= today
    if abierto is True:
        return True
    return None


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
    return record


# ---------------------------------------------------------------- source
@dlt.source(name="bdns")
def bdns_source(
    base_url: str = BASE_URL,
    rate_per_sec: float = 5.0,
    initial_date: str = "2026-01-01",
    overlap_days: int = 7,
    page_size: int = 100,
    max_items: Optional[int] = None,
    max_refresh_age_days: int = 365,
    include_catalogs: bool = True,
):
    """
    initial_date          primera carga: convocatorias desde esta fecha (YYYY-MM-DD)
    overlap_days          cada semana se vuelve a pedir desde (última fecha - N días);
                          el merge evita duplicados y cubre registros tardíos
    max_items             límite de convocatorias nuevas por ejecución (solo para pruebas)
    max_refresh_age_days  deja de refrescar convocatorias "abiertas" más antiguas que esto
                          (evita seguir para siempre las que no tienen fecha de fin)
    """
    client = BDNSClient(base_url=base_url, rate_per_sec=rate_per_sec)

    @dlt.resource(name="convocatorias", write_disposition="merge",
                  primary_key="numeroConvocatoria")
    def convocatorias() -> Iterator[Dict[str, Any]]:
        # Estado persistente (se guarda en el destino junto con la carga):
        #   last_fecha_recepcion: ISO de la convocatoria más reciente ya cargada
        #   open_calls: {numero: fechaRecepcion ISO} de las que seguían abiertas
        #               (o fallaron) y hay que volver a pedir la próxima semana
        state = dlt.current.resource_state()
        open_calls: Dict[str, str] = state.setdefault("open_calls", {})
        last_iso = state.get("last_fecha_recepcion", initial_date)
        today = date.today()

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
        for light in client.convocatorias(fecha_desde=api_date(since),
                                          page_size=page_size, max_items=max_items):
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
