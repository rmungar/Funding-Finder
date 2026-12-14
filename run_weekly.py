"""
Examples
--------
  python run_weekly.py                      # all sources, default windows
  python run_weekly.py --max-items 100      # first validation run
  python run_weekly.py --sources eu,fr      # only two sources
  python run_weekly.py --skip-dbt           # raw load only
  python run_weekly.py -v

The run is manual by design (no scheduler yet).  A failed source does not stop
the other sources: the mart is built from the ones that did load.  Exit codes:
0 all sources ok, 3 partial (some source failed but the mart was built), 1
nothing was ingested, 2 dbt failed.
Every run writes ``data/ingestion_runs/latest.json`` and a timestamped copy.
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import dlt
from dotenv import load_dotenv

load_dotenv(ROOT / ".env")

from src import config
from src.extraction.bdns_dlt import bdns_source
from src.extraction.eu_dlt import eu_funding_source
from src.extraction.fr_dlt import fr_aides_source

log = logging.getLogger("funding.ingest")

SOURCE_NAMES = ("bdns", "eu", "fr")
SOURCE_DATASETS = {
    "bdns": ("bdns", "raw_bdns"),
    "eu": ("eu_funding", "raw_eu_funding"),
    "fr": ("fr_aides", "raw_fr_aides"),
}
DBT_STAGING_PATHS = {
    "bdns": "path:models/staging/bdns",
    "eu": "path:models/staging/eu_funding",
    "fr": "path:models/staging/fr_aides",
}
DBT_SOURCE_SELECTORS = {
    "bdns": "source:bdns",
    "eu": "source:eu_funding",
    "fr": "source:fr_aides",
}
RAW_REQUIRED = {
    "bdns": ("raw_bdns", "convocatorias"),
    "eu": ("raw_eu_funding", "opportunities"),
    "fr": ("raw_fr_aides", "aides"),
}

# Empty tables with the columns the staging models read.  They are only created
# when a source could not load at all, so the canonical mart can still be built
# from the sources that did work (for example when BDNS blocks the request).
RAW_STUBS: dict[str, dict[str, str]] = {
    "bdns": {
        "convocatorias": (
            "numero_convocatoria VARCHAR, descripcion VARCHAR, descripcion_leng VARCHAR, "
            "fecha_recepcion VARCHAR, fecha_inicio_solicitud VARCHAR, "
            "fecha_fin_solicitud VARCHAR, abierto BOOLEAN, organo__nivel1 VARCHAR, "
            "organo__nivel2 VARCHAR, organo__nivel3 VARCHAR, tipo_convocatoria VARCHAR, "
            "presupuesto_total DOUBLE, presupuesto_total__v_double DOUBLE, "
            "descripcion_finalidad VARCHAR, descripcion_bases_reguladoras VARCHAR, "
            "url_bases_reguladoras VARCHAR, sede_electronica VARCHAR, text_inicio VARCHAR, "
            "text_fin VARCHAR, ingested_at TIMESTAMP, _dlt_id VARCHAR, _dlt_load_id VARCHAR"
        ),
        "convocatorias__sectores": (
            "_dlt_parent_id VARCHAR, codigo VARCHAR, descripcion VARCHAR"
        ),
        "convocatorias__tipos_beneficiarios": (
            "_dlt_parent_id VARCHAR, codigo VARCHAR, descripcion VARCHAR"
        ),
        "cat_sectores": "codigo VARCHAR, descripcion VARCHAR",
        "cat_regiones": "codigo VARCHAR, descripcion VARCHAR",
        "cat_beneficiarios": "codigo VARCHAR, descripcion VARCHAR",
    },
    "eu": {
        "opportunities": (
            "reference VARCHAR, title VARCHAR, description VARCHAR, summary VARCHAR, "
            "url VARCHAR, language VARCHAR, type VARCHAR, status VARCHAR, "
            "call_identifier VARCHAR, programme_period VARCHAR, framework_programme VARCHAR, "
            "start_date VARCHAR, end_date VARCHAR, deadline_date VARCHAR, checksum VARCHAR, "
            "metadata_json VARCHAR, source_result_json VARCHAR, ingested_at TIMESTAMP, "
            "last_seen_at TIMESTAMP"
        ),
    },
    "fr": {
        "aides": (
            "id_aid VARCHAR, aid_nom VARCHAR, aid_objet VARCHAR, aid_operations_el VARCHAR, "
            "aid_conditions VARCHAR, aid_benef VARCHAR, aid_montant VARCHAR, "
            "couverture_geo VARCHAR, id_domaine VARCHAR, date_fin VARCHAR, "
            "aid_validation VARCHAR, status VARCHAR, financeurs VARCHAR, territoires VARCHAR, "
            "natures VARCHAR, projets VARCHAR, profils VARCHAR, complements_sources VARCHAR, "
            "complements_formulaires VARCHAR, complements_reglements VARCHAR, "
            "source_url VARCHAR, ingested_at TIMESTAMP"
        ),
        "financeurs": "id_org VARCHAR, org_nom VARCHAR",
        "territoires": "id_ter VARCHAR, ter_libelle VARCHAR, status VARCHAR",
        "natures": "id_typ VARCHAR, typ_libelle VARCHAR",
        "projets": "id_proj VARCHAR, proj_libelle VARCHAR",
        "profils": "id_tut VARCHAR, tut_libelle VARCHAR",
        "domaines": "id_domaine VARCHAR, nom_domaine VARCHAR",
        "niveaux": "id_geo VARCHAR, geo_nom VARCHAR",
    },
}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _parse_sources(raw: str) -> list[str]:
    if raw.strip().lower() == "all":
        return list(SOURCE_NAMES)
    selected = [part.strip().lower() for part in raw.split(",") if part.strip()]
    unknown = [name for name in selected if name not in SOURCE_NAMES]
    if unknown:
        raise SystemExit(f"Fuentes desconocidas: {', '.join(unknown)}. Usa: {', '.join(SOURCE_NAMES)} o all")
    return selected or list(SOURCE_NAMES)


def _pipeline(name: str, db_path: Path):
    pipeline_name, dataset = SOURCE_DATASETS[name]
    return dlt.pipeline(
        pipeline_name=pipeline_name,
        destination=dlt.destinations.duckdb(str(db_path)),
        dataset_name=dataset,
        pipelines_dir=str(config.pipelines_dir()),
    )


def source_initial_date(name: str, override: str | None = None) -> str | None:
    """First-load window for a source.

    All sources default to the last 3 months; an explicit ``--initial-date``
    wins.  BDNS is the only expensive one (one detail request per call).
    """
    if override:
        return override
    if name == "bdns":
        return config.bdns_initial_date()
    if name == "eu":
        return config.eu_initial_date()
    if name == "fr":
        return config.fr_initial_date()
    return None


def run_source(
    name: str,
    max_items: int | None,
    initial_date: str | None,
    page_size: int = 100,
) -> dict[str, Any]:
    db_path = config.funding_db_path()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    since = source_initial_date(name, initial_date)
    started = time.monotonic()
    try:
        pipeline = _pipeline(name, db_path)
        if name == "bdns":
            source = bdns_source(
                max_items=max_items,
                initial_date=since,
                db_path=str(db_path),
                rate_per_sec=config.rate_limit(),
                page_size=page_size,
            )
        elif name == "eu":
            source = eu_funding_source(
                max_items=max_items,
                page_size=page_size,
                initial_date=since,
            )
        elif name == "fr":
            source = fr_aides_source(max_items=max_items, initial_date=since)
        else:  # pragma: no cover - guarded by argparse
            raise ValueError(name)

        info = pipeline.run(source)
        info.raise_on_failed_jobs()
        elapsed = round(time.monotonic() - started, 1)
        log.info("[%s] OK en %.1fs", name, elapsed)
        return {
            "source": name,
            "status": "ok",
            "duration_s": elapsed,
            "initial_date": since,
        }
    except Exception as exc:  # noqa: BLE001 - the manifest must record the reason
        elapsed = round(time.monotonic() - started, 1)
        log.error("[%s] FALLÓ en %.1fs: %s", name, elapsed, exc)
        return {
            "source": name,
            "status": "failed",
            "duration_s": elapsed,
            "initial_date": since,
            "error": f"{type(exc).__name__}: {exc}",
        }


def _table_exists(con, schema: str, table: str) -> bool:
    row = con.execute(
        "select count(*) from information_schema.tables "
        "where table_schema = ? and table_name = ?",
        [schema, table],
    ).fetchone()
    return bool(row and row[0])


def _raw_tables_status(db_path: Path) -> dict[str, bool]:
    if not db_path.is_file():
        return {name: False for name in SOURCE_NAMES}
    try:
        import duckdb

        con = duckdb.connect(str(db_path), read_only=True)
    except Exception:
        return {name: False for name in SOURCE_NAMES}
    try:
        return {
            name: _table_exists(con, *RAW_REQUIRED[name])
            for name in SOURCE_NAMES
        }
    finally:
        con.close()


def ensure_raw_stubs(db_path: Path, sources: list[str]) -> list[str]:
    """Create empty raw tables that the staging models expect but dlt did not.

    The canonical mart unions the three sources, so a blocked source (BDNS in
    some networks) would otherwise prevent building anything.  It also covers
    child tables (for example ``convocatorias__sectores``): dlt only materializes
    a nested table when at least one loaded record carries that list, so a small
    batch may leave it missing even though its parent loaded fine.  Tables are
    created only when they do not exist, so real data is never overwritten.  The
    run manifest still records the source as failed.
    """
    if not db_path.is_file() or not sources:
        return []
    try:
        import duckdb

        con = duckdb.connect(str(db_path))
    except Exception:  # pragma: no cover - the caller falls back to no mart
        return []
    created: list[str] = []
    try:
        for source in sources:
            schema = RAW_REQUIRED[source][0]
            con.execute(f'create schema if not exists "{schema}"')
            for table, columns in RAW_STUBS[source].items():
                exists = con.execute(
                    "select count(*) from information_schema.tables "
                    "where table_schema = ? and table_name = ?",
                    [schema, table],
                ).fetchone()
                if exists and exists[0]:
                    continue
                con.execute(f'create table "{schema}"."{table}" ({columns})')
                created.append(f"{schema}.{table}")
    finally:
        con.close()
    return created


def _dbt_selection(raw_status: dict[str, bool]) -> list[str]:
    # Build staging for every source whose raw table exists (loaded now or in a
    # previous run), including empty stubs, so the canonical mart can be built.
    selected: list[str] = []
    for name in SOURCE_NAMES:
        if raw_status.get(name):
            selected.extend([DBT_STAGING_PATHS[name], DBT_SOURCE_SELECTORS[name]])
    if all(raw_status.values()):
        selected.extend(["path:models/marts", "path:snapshots"])
    return selected


def run_dbt(selection: list[str]) -> dict[str, Any]:
    dbt_dir = config.dbt_dir()
    if not (dbt_dir / "dbt_project.yml").is_file():
        raise SystemExit(f"No encuentro dbt_project.yml en {dbt_dir}. Ajusta FUNDING_DBT_DIR.")

    db_path = config.funding_db_path()
    env = {
        **os.environ,
        "FUNDING_DUCKDB_PATH": str(db_path),
        # Backwards compatibility for old profiles and manual dbt commands.
        "BDNS_DUCKDB_PATH": str(db_path),
    }
    command = [
        "dbt", "build", "--select", *selection,
        "--vars", json.dumps({"stale_after_days": config.stale_after_days()}),
        "--project-dir", str(dbt_dir), "--profiles-dir", str(dbt_dir),
    ]
    started = time.monotonic()
    log.info("dbt build --select %s", " ".join(selection))
    completed = subprocess.run(command, env=env, cwd=dbt_dir, check=False)
    elapsed = round(time.monotonic() - started, 1)
    return {
        "status": "ok" if completed.returncode == 0 else "failed",
        "returncode": completed.returncode,
        "duration_s": elapsed,
        "selection": selection,
    }


def quality_report() -> dict[str, Any]:
    """Small post-build summary stored in the manifest."""
    db_path = config.funding_db_path()
    if not db_path.is_file():
        return {"available": False}
    try:
        import duckdb

        con = duckdb.connect(str(db_path), read_only=True)
    except Exception as exc:
        return {"available": False, "error": str(exc)}
    try:
        if not _table_exists(con, "marts", "dim_opportunity"):
            return {"available": False, "reason": "marts.dim_opportunity not built"}
        rows = con.execute(
            """
            select source, status, count(*) n,
                   count(*) filter (where is_stale) stale,
                   min(deadline) min_deadline,
                   max(deadline) max_deadline
            from marts.dim_opportunity
            group by source, status
            order by source, status
            """
        ).fetchall()
        columns = [d[0] for d in con.description]
        return {
            "available": True,
            "rows": [
                {
                    key: (value.isoformat() if hasattr(value, "isoformat") else value)
                    for key, value in zip(columns, row)
                }
                for row in rows
            ],
        }
    except Exception as exc:  # pragma: no cover - schema drift
        return {"available": False, "error": str(exc)}
    finally:
        con.close()


def _exit_code(
    ok_sources: list[str],
    failed_sources: list[str],
    dbt_status: str | None,
    skip_dbt: bool,
) -> int:
    """0 = everything loaded, 3 = partial with a fresh mart, 1 = nothing, 2 = dbt."""
    if not ok_sources:
        return 1
    if dbt_status == "failed" or (not skip_dbt and dbt_status != "ok"):
        return 2
    return 3 if failed_sources else 0


def write_manifest(manifest: dict[str, Any]) -> Path:
    target_dir = config.ingestion_runs_dir()
    target_dir.mkdir(parents=True, exist_ok=True)
    stamp = manifest["run_id"].replace(":", "").replace("+00:00", "Z")
    path = target_dir / f"run_{stamp}.json"
    payload = json.dumps(manifest, indent=2, ensure_ascii=False, default=str)
    path.write_text(payload, encoding="utf-8")
    (target_dir / "latest.json").write_text(payload, encoding="utf-8")
    return path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Funding Finder manual ingestion")
    parser.add_argument("--sources", default="all",
                        help="all | lista separada por comas: bdns,eu,fr")
    parser.add_argument("--max-items", type=int, default=None,
                        help="Nº máximo por fuente, quedándose con los más "
                             "recientes (defecto: sin límite; p. ej. 100/500)")
    parser.add_argument("--initial-date", default=None,
                        help="Primera carga: fecha YYYY-MM-DD "
                             "(defecto: últimos 3 meses)")
    parser.add_argument("--page-size", type=int, default=100,
                        help="Tamaño de página de las APIs (defecto: 100)")
    parser.add_argument("--skip-dbt", action="store_true")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.INFO if args.verbose else logging.WARNING,
        format="%(levelname)s %(name)s: %(message)s",
    )
    sources = _parse_sources(args.sources)
    initial_date_override = args.initial_date
    started_at = _now()
    run_id = started_at

    windows = {name: source_initial_date(name, initial_date_override) for name in sources}
    log.warning("Ingesta manual: fuentes=%s, max_items=%s, ventanas=%s, db=%s",
                sources, args.max_items, windows, config.funding_db_path())

    results = [
        run_source(name, args.max_items, initial_date_override, args.page_size)
        for name in sources
    ]
    ok_sources = [item["source"] for item in results if item["status"] == "ok"]
    failed_sources = [item["source"] for item in results if item["status"] != "ok"]

    dbt_result: dict[str, Any] = {"status": "skipped"}
    stub_tables: list[str] = []
    raw_status = _raw_tables_status(config.funding_db_path())
    if not args.skip_dbt and ok_sources:
        # Failed sources get the full stub set; loaded sources only get the
        # tables dlt omitted (e.g. child tables with no rows in this batch).
        stub_tables = ensure_raw_stubs(config.funding_db_path(), list(SOURCE_NAMES))
        if stub_tables:
            log.warning(
                "Tablas raw ausentes: se crean vacías (%s) para poder construir "
                "el mart canónico con las fuentes que sí cargaron.",
                ", ".join(stub_tables),
            )
            raw_status = _raw_tables_status(config.funding_db_path())
        selection = _dbt_selection(raw_status)
        try:
            dbt_result = run_dbt(selection)
        except Exception as exc:  # noqa: BLE001
            dbt_result = {"status": "failed", "error": f"{type(exc).__name__}: {exc}"}

    manifest = {
        "run_id": run_id,
        "started_at": started_at,
        "finished_at": _now(),
        "db_path": str(config.funding_db_path()),
        "params": {
            "sources": sources,
            "max_items": args.max_items,
            "initial_date_override": initial_date_override,
            "initial_dates": windows,
            "page_size": args.page_size,
            "skip_dbt": args.skip_dbt,
        },
        "sources": results,
        "failed_sources": failed_sources,
        "stub_tables": stub_tables,
        "dbt": dbt_result,
        "quality": quality_report(),
    }
    manifest_path = write_manifest(manifest)

    print("")
    print(f"Manifiesto: {manifest_path}")
    for item in results:
        detail = item.get("error", "")
        print(f"  {item['source']}: {item['status']} ({item['duration_s']}s) {detail}")
    print(f"  dbt: {dbt_result.get('status')}")
    quality = manifest.get("quality", {})
    if quality.get("available"):
        for row in quality.get("rows", []):
            print(f"  {row['source']}/{row['status']}: {row['n']} filas ({row['stale']} stale)")
    else:
        print(f"  calidad: {quality.get('reason') or quality.get('error') or 'sin mart canónico'}")

    if failed_sources:
        print(f"  Aviso: ingesta parcial, fallaron {', '.join(failed_sources)}")

    return _exit_code(
        ok_sources, failed_sources, dbt_result.get("status"), args.skip_dbt
    )


if __name__ == "__main__":
    sys.exit(main())
