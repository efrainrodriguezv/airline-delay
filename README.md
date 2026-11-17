# Airline delay propagation — ADSP 32030 final project

Where does delay propagate through an airline's network, and what does it cost the carrier?
BTS on-time data (2010–2025) + NOAA hourly weather + SEC financial statements.

## Layout
- spark/bronze_to_silver.py — BTS CSV → Parquet, cause totals, rotation window per tail-day
- checks/eda_duckdb.sql — DuckDB recomputation of the Spark aggregates (ask it twice)

## Week 8 status
Two months loaded (Jan, Jul 2024): 1,181,884 legs, 534 MB raw CSV.
Late-aircraft share of delay minutes: 41.2% (Spark and DuckDB agree).
Chain continuity: 98.6%. Rotation window reordered by actual departure after finding
next-day flights interleaved with the scheduled day.
