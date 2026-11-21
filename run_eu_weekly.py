#!/usr/bin/env python3
"""Read EU calls into DuckDB with dlt, then build the EU staging model with dbt."""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

import dlt
from dotenv import load_dotenv

load_dotenv()

from src.funding_finder.extraction.eu_dlt import eu_funding_source

ROOT = Path(__file__).resolve().parent
DB_PATH = (
    ROOT / os.environ.get("EU_FUNDING_DUCKDB_PATH", "data/eu_funding.duckdb")
).resolve()
DBT_DIR = (ROOT / os.environ.get("BDNS_DBT_DIR", "src/funding_finder/dbt")).resolve()


def run_ingest(max_items: int | None, page_size: int) -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    pipeline = dlt.pipeline(
        pipeline_name="eu_funding",
        destination=dlt.destinations.duckdb(str(DB_PATH)),
        dataset_name="raw_eu_funding",
        pipelines_dir=str(ROOT / ".dlt_pipelines"),
    )
    info = pipeline.run(
        eu_funding_source(max_items=max_items, page_size=page_size)
    )
    print(info)
    info.raise_on_failed_jobs()


def run_dbt() -> None:
    if not (DBT_DIR / "dbt_project.yml").is_file():
        raise SystemExit(f"dbt project not found: {DBT_DIR}")
    env = {**os.environ, "BDNS_DUCKDB_PATH": str(DB_PATH)}
    subprocess.run(
        [
            "dbt", "build", "--select",
            "path:models/staging/eu_funding", "source:eu_funding",
            "--project-dir", str(DBT_DIR), "--profiles-dir", str(DBT_DIR),
        ],
        check=True,
        env=env,
        cwd=DBT_DIR,
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--max-items", type=int, default=None)
    parser.add_argument("--page-size", type=int, default=100)
    parser.add_argument("--skip-dbt", action="store_true")
    args = parser.parse_args()
    try:
        run_ingest(args.max_items, args.page_size)
        if not args.skip_dbt:
            run_dbt()
    except subprocess.CalledProcessError as exc:
        print(f"[dbt] FAILED (exit {exc.returncode})", file=sys.stderr)
        return 2
    except Exception as exc:
        print(f"[EU ingestion] FAILED: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
