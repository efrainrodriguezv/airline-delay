# Airline delay propagation — ADSP 32030 final project

Where does delay propagate through an airline's network, and what does it cost the carrier?
BTS on-time data (2003–2025) + NOAA hourly weather + SEC financial statements.

## Layout
- `spark/bronze_to_silver.py` — BTS CSV → Parquet, cause totals, rotation window per tail-day
- `verification/late_aircraft_share.sql` — DuckDB recomputation of the Spark aggregates (ask it twice)
- `sql/`, `mongo/`, `notebooks/`, `tests/` — DuckDB models/EDA, Mongo loaders + Atlas Search, EDA notebooks, tests
- `docs/` — course brief (`assignment.md`), GCP operating policy (`GCP_GUARDRAILS.md`), figures

## Setup
Copy `.env.example` to `.env` and fill in values. `.env` is gitignored; no data or secrets are committed.

## EDA (DuckDB over the curated Parquet)
`notebooks/01_eda.ipynb` profiles all 149.7M legs: shape, missing values, distributions, outliers,
and the delay-propagation views the cost mapper builds on. Charts are written to `docs/figures/eda_*.png`.

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
mkdir -p data/curated
gcloud storage cp -r gs://<bucket>/curated/flights gs://<bucket>/curated/rotation data/curated/   # ~4.3 GiB
jupyter lab notebooks/01_eda.ipynb      # or: FW_DATA=/other/path jupyter lab ...
```
The first run scans the Parquet once and caches every aggregate in `data/eda_cache/eda.duckdb`
(gitignored); later runs only redraw charts.

## Week 8 status
Two months loaded (Jan, Jul 2024): 1,181,884 legs, 534 MB raw CSV.
Late-aircraft share of delay minutes: 41.2% (Spark and DuckDB agree).
Chain continuity: 99.4% (up from 98.6% after reordering the rotation window by actual
departure, having found next-day flights interleaved with the scheduled day).
