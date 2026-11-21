#!/usr/bin/env python3
"""Job semanal: dlt (extraer + cargar en DuckDB) -> dbt build (staging, snapshot, mart).

  python run_weekly.py                 # ejecución normal
  python run_weekly.py --max-items 20  # prueba rápida contra la API real
  python run_weekly.py --skip-dbt      # solo ingesta

Cron (lunes 03:00):  0 3 * * 1  cd /ruta/bdns_pipeline && python run_weekly.py >> logs/weekly.log 2>&1
"""
from __future__ import annotations

import argparse
import logging
import os
import subprocess
import sys
from pathlib import Path
from dotenv import load_dotenv
import dlt
load_dotenv()
from src.funding_finder.extraction.bdns_dlt import bdns_source

ROOT = Path(__file__).resolve().parent
DB_PATH = (ROOT / os.environ.get("BDNS_DUCKDB_PATH", "data/bdns.duckdb")).resolve()
DBT_DIR = (ROOT / os.environ.get("BDNS_DBT_DIR", "src/funding_finder/dbt")).resolve()

log = logging.getLogger("bdns.run")


def run_ingest(max_items: int | None, initial_date: str) -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    pipeline = dlt.pipeline(
        pipeline_name="bdns",
        destination=dlt.destinations.duckdb(str(DB_PATH)),
        dataset_name="raw_bdns",
        pipelines_dir=str(ROOT / ".dlt_pipelines"),
    )
    info = pipeline.run(bdns_source(max_items=max_items, initial_date=initial_date))
    print(info)
    info.raise_on_failed_jobs()


def run_dbt() -> None:
    if not (DBT_DIR / "dbt_project.yml").is_file():
        raise SystemExit(f"No encuentro dbt_project.yml en {DBT_DIR}. "
                         "Ajusta BDNS_DBT_DIR en el .env.")
    env = {**os.environ, "BDNS_DUCKDB_PATH": str(DB_PATH)}
    subprocess.run(
        [
            "dbt", "build", "--select",
            "path:models/staging/bdns", "convocatorias_vigentes", "source:bdns",
            "--project-dir", str(DBT_DIR), "--profiles-dir", str(DBT_DIR),
        ],
        check=True, env=env, cwd=DBT_DIR,
    )


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-items", type=int, default=None,
                    help="Límite de convocatorias nuevas por ejecución (pruebas)")
    ap.add_argument("--initial-date", default="2026-01-01",
                    help="Solo primera carga: convocatorias desde esta fecha (YYYY-MM-DD)")
    ap.add_argument("--skip-dbt", action="store_true")
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO if args.verbose else logging.WARNING,
                        format="%(levelname)s %(name)s: %(message)s")
    try:
        run_ingest(args.max_items, args.initial_date)
    except Exception as exc:  # la ingesta falló: no transformar sobre datos a medias
        print(f"[ingesta] FALLÓ: {exc}", file=sys.stderr)
        return 1
    if not args.skip_dbt:
        try:
            run_dbt()
        except subprocess.CalledProcessError as exc:
            print(f"[dbt] FALLÓ (código {exc.returncode})", file=sys.stderr)
            return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
