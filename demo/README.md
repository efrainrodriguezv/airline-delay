# Executive briefing demo (Streamlit)

Role-play for the final recording: a partner at a fictional consultancy ("Flightwise Advisory") walks an
airline executive through what propagated delay costs their airline. Every number is read live from MongoDB
Atlas (`flightwise`), the same collections Claude queries over MCP in `verification/MCP_DEMO.md`. Read-only.

## Run it (Mac)

```bash
cd ~/Documents/GitHub/airline-delay
python3 -m venv .venv && source .venv/bin/activate      # once
pip install -r demo/requirements.txt                    # once
python demo/fetch_logos.py                              # once: airline logos into demo/assets/logos/
export MONGODB_URI='mongodb+srv://<user>:<url-encoded password>@<cluster>/'   # same string as Claude Desktop; never commit
cd demo && streamlit run app.py                          # opens http://localhost:8501
```

Run it from inside `demo/` so Streamlit picks up `demo/.streamlit/config.toml` (light theme).
Logos come from Aviasales' public CDN keyed by IATA code; they only label each carrier, and a missing one
falls back to the code as text. If it hangs on connect, add the Mac's current IP under Atlas > Network Access.

## What each tab shows, and which query feeds it

| Tab | Mongo query (function in app.py) | 2025 check value |
|---|---|---|
| 1 Industry | `industry_by_year`: `$group` of `carrier_profiles` by year | $3.89B base ($1.80–4.32B); 2004–2025 $57.4B |
| 2 Your airline | `profiles` (`find` year) + `hubs` (`find` carrier+year on `hub_amplification`) | AA $827.3M, #1; DFW 20.5%; $865/flight vs $564 avg |
| 3 Peers | cost/flight from `profiles`; `peer_pass_through` = MCP demo Q1 pipeline | PSA $1,116/flight; 2024: G4 108.3% ... UA 80.9% |
| 4 10-K | `search_filings`: `$search` on index `filings_text`, filtered by carrier + fiscal year = MCP demo Q3 | AA FY2025: AA-2025-1A-062, -065, -089 |

The sidebar picks the airline, the year (2015–2025, the years with hub data) and the $/min scenario
(A4A 2025: low $40.96, base $88.65, high $98.41).

## Suggested 3-minute flow

1. Tab 1: "U.S. airlines lost about $3.9B to late aircraft in 2025, $57B since 2004."
2. Tab 2 with American: "$827M, the most of any carrier; DFW alone is a fifth of it."
3. Tab 3: "Per flight you're above the network average; low-cost peers' hubs amplify delay, yours partly absorb it."
4. Tab 4: "Your own 10-K names ATC delays and hub disruption as a risk" (passage + EDGAR link).
5. Close: the numbers were checked twice (DuckDB from raw legs, see verification/MCP_DEMO.md).
