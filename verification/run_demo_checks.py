"""Run the DuckDB checks for the MCP demo questions (verification/demo_q*.sql).

    python verification/run_demo_checks.py            # all four
    python verification/run_demo_checks.py q1 q3      # some

Run from the repo root on the Workbench VM (needs data/curated/{flights,rotation} and, for q3,
data/serving/filings.jsonl). Views come from notebooks/eda_helpers.py, the same ones the EDA uses.
No database credentials needed: this never touches MongoDB.
"""
import os
import sys
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "curated"


def connect():
    con = duckdb.connect()
    for sub in ("flights", "rotation"):
        if (DATA / sub).exists():
            con.execute(f"CREATE VIEW {sub} AS SELECT * FROM read_parquet('{DATA / sub}/*/*/*.parquet', hive_partitioning = true)")
    return con


def main():
    wanted = [a.lower() for a in sys.argv[1:]]
    files = sorted((ROOT / "verification").glob("demo_q*.sql"))
    files = [f for f in files if not wanted or any(f.name.startswith(f"demo_{w}") for w in wanted)]
    con = connect()
    os.chdir(ROOT)  # q3 reads data/serving/filings.jsonl relative to the repo root
    for f in files:
        print(f"\n===== {f.name}")
        sql = "\n".join(l for l in f.read_text().splitlines() if not l.strip().startswith("--"))
        for body in [s.strip() for s in sql.split(";") if s.strip()]:
            rel = con.sql(body)
            if rel is not None and body.split(None, 1)[0].upper() in ("SELECT", "WITH"):
                print(rel.df().to_string(index=False))


if __name__ == "__main__":
    main()
