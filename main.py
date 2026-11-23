from run_weekly import run_ingest as BDNS_ingest
from run_eu_weekly import run_ingest as EUFT_ingest
from run_weekly import run_dbt as DBNS_dbt
from run_eu_weekly import run_dbt as EUFT_dbt
import argparse
import sys
import subprocess
import logging

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-items", type=int, default=100, help="Límite de convocatorias nuevas por ejecución (pruebas)")
    ap.add_argument("--initial-date", default="2026-01-01", help="Solo primera carga: convocatorias desde esta fecha (YYYY-MM-DD)")
    ap.add_argument("--skip-dbt", action="store_true")
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO if args.verbose else logging.WARNING,
                            format="%(levelname)s %(name)s: %(message)s")
    try:
        BDNS_ingest(args.max_items)
        EUFT_ingest(args.max_items)
    except Exception as exc:  # la ingesta falló: no transformar sobre datos a medias
        print(f"[ingesta] FALLÓ: {exc}", file=sys.stderr)
        return 1
    if not args.skip_dbt:
        try:
            DBNS_dbt()
            EUFT_dbt()
        except subprocess.CalledProcessError as exc:
            print(f"[dbt] FALLÓ (código {exc.returncode})", file=sys.stderr)
            return 2
    return 0


if __name__ == "__main__":
    main()