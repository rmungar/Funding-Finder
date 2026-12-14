"""Exit-code contract of the ingestion script (the weekly workflow depends on it)."""

from __future__ import annotations

import pytest

pytest.importorskip("dlt")

from run_weekly import _exit_code


@pytest.mark.parametrize(
    ("ok_sources", "failed_sources", "dbt_status", "skip_dbt", "expected"),
    [
        (["bdns", "eu", "fr"], [], "ok", False, 0),        # todo correcto
        (["eu", "fr"], ["bdns"], "ok", False, 3),          # parcial con mart
        ([], ["bdns", "eu", "fr"], "skipped", False, 1),   # nada ingerido
        (["bdns"], [], "failed", False, 2),                # dbt roto
        (["bdns"], [], "skipped", False, 2),               # sin mart fresco
        (["eu"], ["bdns"], "skipped", True, 3),            # --skip-dbt
    ],
)
def test_exit_code(ok_sources, failed_sources, dbt_status, skip_dbt, expected):
    assert _exit_code(ok_sources, failed_sources, dbt_status, skip_dbt) == expected
