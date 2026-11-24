"""Quick inspection helper for the single Funding Finder database.

Run after an ingestion:

    python db_check.py

It prints counts per source/status and a few sample opportunities from the
canonical mart.  Read-only: it never modifies the database.
"""

from __future__ import annotations

import sys
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.funding_finder import config


def main() -> int:
    db_path = config.funding_db_path()
    if not db_path.is_file():
        print(f"No existe {db_path}. Ejecuta `python run_weekly.py` primero.")
        return 1

    con = duckdb.connect(str(db_path), read_only=True)
    try:
        exists = con.execute(
            "select count(*) from information_schema.tables "
            "where table_schema = 'marts' and table_name = 'dim_opportunity'"
        ).fetchone()[0]
        if not exists:
            print("El mart marts.dim_opportunity no está construido. Revisa dbt.")
            return 1

        print(f"Base: {db_path}")
        print("\nPor fuente y estado:")
        print(
            con.sql(
                """
                select source, status, count(*) as n,
                       count(*) filter (where is_stale) as stale
                from marts.dim_opportunity
                group by all
                order by source, status
                """
            )
        )

        print("\nPróximas a cerrar:")
        print(
            con.sql(
                """
                select opportunity_id, source, country, status, deadline,
                       left(title, 70) as title
                from marts.dim_opportunity
                where is_open
                order by deadline nulls last
                limit 10
                """
            )
        )

        print("\nPermanentes sin plazo:")
        print(
            con.sql(
                """
                select opportunity_id, source, country, left(title, 70) as title
                from marts.dim_opportunity
                where is_permanent
                order by source
                limit 10
                """
            )
        )
    finally:
        con.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
