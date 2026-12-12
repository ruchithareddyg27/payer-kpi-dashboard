"""Runs the whole project in a temporary copy: generate → dbt build (models + data tests) → dashboard.

dbt's own data tests (unique keys, relationships, accepted values, reconciliation, KPI sanity bounds) run inside
``dbt build``; these tests check that the planted business patterns come through the models intact.
"""

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import duckdb
import pytest

from payer_kpi.dashboard import build
from payer_kpi.generate import generate

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def project(tmp_path_factory):
    work = tmp_path_factory.mktemp("project")
    for item in ("dbt_project.yml", "profiles.yml", "models", "macros", "tests"):
        src = ROOT / item
        (shutil.copytree if src.is_dir() else shutil.copy)(src, work / item)
    generate(work / "data" / "raw", n_members=2500)
    env = {**os.environ, "DBT_PROFILES_DIR": str(work), "PAYER_KPI_DB": str(work / "warehouse.duckdb")}
    result = subprocess.run([sys.executable, "-c", "from dbt.cli.main import cli; cli()", "build"], cwd=work,
                            env=env, capture_output=True, text=True)
    assert result.returncode == 0, result.stdout[-3000:]
    return work, result.stdout


def query(work, sql):
    con = duckdb.connect(str(work / "warehouse.duckdb"), read_only=True)
    try:
        return con.sql(sql).fetchall()
    finally:
        con.close()


def test_dbt_builds_every_model_and_passes_every_data_test(project):
    _, log = project
    summary = re.search(r"PASS=(\d+) WARN=(\d+) ERROR=(\d+) SKIP=(\d+)", log)
    assert summary and summary.group(3) == "0" and summary.group(4) == "0"
    assert int(summary.group(1)) >= 40


def test_prior_auth_rule_shows_up_in_denials(project):
    work, _ = project
    before = query(work, "select sum(claims) from kpi.kpi_denials where outcome = 'CO-197' and month < '2026-03-01'")
    after = query(work, "select sum(claims) from kpi.kpi_denials where outcome = 'CO-197' and month >= '2026-03-01'")
    assert (before[0][0] or 0) == 0 and after[0][0] > 0


def test_backlog_slows_adjudication(project):
    work, _ = project
    rows = dict(query(work, "select strftime(month, '%Y-%m'), within_30_days from kpi.kpi_turnaround"))
    assert rows["2025-11"] < rows["2025-07"] - 0.05


def test_medicare_advantage_costs_more(project):
    work, _ = project
    pmpm = dict(query(work, "select plan_code, avg(allowed_pmpm) from kpi.kpi_monthly_by_plan where is_complete "
                            "group by 1"))
    assert pmpm["MCR-ADV"] > 1.4 * max(v for k, v in pmpm.items() if k != "MCR-ADV")


def test_recent_months_are_flagged_incomplete(project):
    work, _ = project
    flags = query(work, "select strftime(month, '%Y-%m'), is_complete from marts.dim_month order by month")
    assert flags[-1] == ("2026-11", False) and dict(flags)["2026-09"] is True


def test_dashboard_has_every_placeholder_filled(project):
    work, _ = project
    html = build(work / "warehouse.duckdb", work / "docs" / "index.html").read_text()
    assert not re.search(r"__[A-Z_]+__", html)
    assert "<h1>Prior-auth denials" in html
    assert '"monthly":[' in html
