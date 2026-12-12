"""payer-kpi: generate data, build the dbt project, render the dashboard.

    payer-kpi all          # generate → dbt build (models + tests) → docs/index.html
    payer-kpi generate
    payer-kpi dbt          # dbt build
    payer-kpi dashboard
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

from .dashboard import build
from .generate import generate

ROOT = Path.cwd()
DB = ROOT / "target" / "payer_kpi.duckdb"


def run_dbt() -> None:
    # Separate process, so dbt's DuckDB connection is closed before the dashboard reads the database.
    env = {**os.environ, "DBT_PROFILES_DIR": os.environ.get("DBT_PROFILES_DIR", str(ROOT))}
    cmd = [sys.executable, "-c", "from dbt.cli.main import cli; cli()", "build", "--project-dir", str(ROOT)]
    if subprocess.run(cmd, env=env).returncode != 0:
        sys.exit("dbt build failed")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="payer-kpi", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["all", "generate", "dbt", "dashboard"])
    args = parser.parse_args(argv)

    if args.command in ("all", "generate"):
        print(generate(ROOT / "data" / "raw"))
    if args.command in ("all", "dbt"):
        run_dbt()
    if args.command in ("all", "dashboard"):
        print(f"wrote {build(DB, ROOT / 'docs' / 'index.html')}")


if __name__ == "__main__":
    main()
