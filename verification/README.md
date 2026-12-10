# Verification

Two kinds of checks: "ask it twice" (the same number from two engines) and the MCP demo answers
(Claude's answer over MongoDB vs DuckDB over the curated Parquet).

## Ask it twice

| # | Number | Engine 1 | Engine 2 | Result |
|---|---|---|---|---|
| 1 | Late-aircraft share of delay minutes, 2003–2025 | Spark (`bronze_to_silver.py`, run bts-full-12090534) | DuckDB (`late_aircraft_share.sql`, EDA notebook) | 38.31% both; also legs 149,718,295, months 276, chained legs 112.59M, continuity 99.60% (all 5 match, Dec 9) |
| 2 | American (AA) 2025 propagated-delay cost, base $88.65/min | MQL in Atlas (`ask_it_twice_cost_mql.py`): A sum over AA's 2025 hub docs, B stored carrier profile, C late-aircraft minutes x $/min | DuckDB (`notebooks/02_cost_mapper.ipynb`) | $827,294,388.30 in all four, max difference under half a cent (Dec 10, run on Workbench) |

Run #2 again: `MONGODB_URI=... python verification/ask_it_twice_cost_mql.py` (exit code 0 = MATCH).

## MCP demo answers

See `MCP_DEMO.md` for the four questions, the MQL, and the expected answers.
`python verification/run_demo_checks.py` runs `demo_q1..q4_*.sql` in DuckDB (no Mongo credentials needed).
