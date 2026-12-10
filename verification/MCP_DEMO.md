# Live MCP demo: Claude over MongoDB Atlas, each answer checked in DuckDB

Claude Desktop runs the official MongoDB MCP server against Atlas database `flightwise`
(`carrier_profiles`, `hub_amplification`, `fact_financial`, `filings` + Atlas Search index `filings_text`).
For each question we show (1) what Claude answers over MCP, (2) the MQL it ran, (3) the DuckDB query over
the curated Parquet that gives the same number from the raw BTS legs. DuckDB never reads Mongo, so a match
means the serving layer and Claude's reading of it are both right.

Run the DuckDB side on the Workbench VM from the repo root: `python verification/run_demo_checks.py`.

## Setup (Claude Desktop)

Settings > Developer > Edit Config, entry `mongodb` in `claude_desktop_config.json`:

```json
"mongodb": {
  "command": "npx",
  "args": ["-y", "mongodb-mcp-server@latest", "--readOnly"],
  "env": { "MDB_MCP_CONNECTION_STRING": "mongodb+srv://<user>:<url-encoded password>@<cluster>/flightwise" }
}
```

`--readOnly` keeps the demo from writing anything. The connection string lives only in that local config
file (outside the repo). The Mac's public IP must be on the Atlas Network Access list. Quit and reopen
Claude Desktop after editing.

## Q1. "Which carrier's hubs amplify delay most in 2024?"

What it means: pass-through = share of a late inbound aircraft's delay that shows up again on its next
departure from that airport. Above 100% the hub adds delay on top (amplifies). Carrier-hubs with fewer than
200 late inbound turns have no rating; carriers need 10+ rated hubs.

MQL (`hub_amplification`):
```js
[
  { $match: { year: 2024, pass_through_pct: { $ne: null } } },
  { $group: { _id: "$carrier", name: { $first: "$carrier_name" }, hubs_rated: { $sum: 1 },
      amplifying_hubs: { $sum: { $cond: [{ $gt: ["$pass_through_pct", 100] }, 1, 0] } },
      turns: { $sum: "$late_inbound_turns" },
      w: { $sum: { $multiply: ["$pass_through_pct", "$late_inbound_turns"] } } } },
  { $match: { hubs_rated: { $gte: 10 } } },
  { $project: { name: 1, hubs_rated: 1, amplifying_hubs: 1,
      weighted_pass_through_pct: { $round: [{ $divide: ["$w", "$turns"] }, 1] } } },
  { $sort: { weighted_pass_through_pct: -1 } }, { $limit: 10 }
]
```
DuckDB check: `demo_q1_hub_amplification.sql` (recomputes pass-through from `rotation`).
Live MCP answer (Dec 10): the low-cost carriers amplify. Allegiant 108.3% (14 of 16 rated hubs above 100%),
Frontier 105.7% (34/39), JetBlue 104.8% (27/33), Southwest 103.5% (80/94). The network majors absorb part of
the delay: American 95.0%, Delta 87.0%, United 80.9% (only 15 of 54 hubs amplify). Talking point: tight
point-to-point turns have no slack, hub-and-spoke banks have some.
Verified in DuckDB (Workbench, Dec 10): identical for all 10 carriers (hubs rated, amplifying hubs, weighted %).
DuckDB also names the worst hub per carrier, e.g. Southwest ROC 146.5%, Frontier BDL 141.0%, American SNA 139.4%.

## Q2. "Which carrier lost the most to propagated delay in 2025, and which hub cost it most?"

MQL: `find` on `carrier_profiles` `{year: 2025}`, sort `{"propagated_cost_usd.base": -1}`, limit 5,
project `carrier_name, propagated_cost_usd, top_hubs`.
DuckDB check: `demo_q2_top_cost_carrier.sql`.
Expected (cost mapper run, Dec 9): American (AA) $827.3M base (2025 dollars);
top hub DFW about $169M, 20% of AA's total.
Live MCP answer (Dec 10): AA $827,294,388.30 (9,332,142 late-aircraft min), DFW $169.4M = 20.5%, DFW pass-through
82.5%. Next: Southwest $762.5M (DEN), Delta $401.6M (ATL), United $396.5M (DEN), PSA $264.9M (DCA).
Verified in DuckDB (Workbench, Dec 10): all five carriers match to the cent, same top hubs and shares
(AA 827,294,388.30, DFW 169,438,606.65 = 20.5%).

## Q3. "What did American's latest 10-K say about air traffic control and delays?" (Atlas Search)

MQL (`filings`):
```js
[
  { $search: { index: "filings_text", compound: {
      must:   [{ text: { query: "air traffic control delays", path: "text" } }],
      filter: [{ equals: { path: "carrier", value: "AA" } },
               { equals: { path: "fiscal_year", value: 2025 } }] },
      highlight: { path: "text" } } },
  { $limit: 3 },
  { $project: { section_title: 1, url: 1, text: 1, score: { $meta: "searchScore" } } }
]
```
Filter to `fiscal_year: 2025`: risk-factor passages repeat almost word for word across FY2023–25.
DuckDB check: `demo_q3_filings_search.sql` (paste the `_id`s Claude cited; it confirms they exist, are AA
FY2025, and contain the quoted words; second query is a plain keyword scan to show search missed nothing).
Live MCP answer (Dec 10), AA 10-K for FY2025, Risk Factors
([EDGAR](https://www.sec.gov/Archives/edgar/data/6201/000000620126000014/aal-20251231.htm)):
- `AA-2025-1A-062`: "Air traffic controllers rely on outdated procedures and technologies that routinely compel
  airlines, including ourselves, to fly inefficient routes or take significant delays on the ground." ATC staffing
  shortages have led to capacity constraints at peak times and in bad weather.
- `AA-2025-1A-065`: "In the fourth quarter of 2025, conditions led to mandated schedule reductions, strained air
  traffic control and security screening resources, reduced air traffic capacity at key U.S. airports, and
  increased delays and cancellations." (the government shutdown)
- `AA-2025-1A-089`: a disruption at a hub from ATC delays, weather, etc. "could result in the cancellation or delay
  of a significant portion of our flights". This ties to our Q2 finding that DFW carries 20% of AA's cost.

Verified in DuckDB (Workbench, Dec 10): all three `_id`s exist, are AA FY2025 Risk Factors, and contain both
"air traffic control" and "delay". Keyword scan: AA has 4 FY2025 passages with both phrases, so search
returned 3 of 4 in its top 3. WN and NK have the most (5 each).

## Q4. "Which carrier pays the most propagated-delay cost per flight it flew in 2025?"

MQL: `find` on `carrier_profiles` `{year: 2025}`, sort `{propagated_cost_per_leg_usd: -1}`, limit 5.
DuckDB check: `demo_q4_cost_per_leg.sql`.
Expected: PSA (OH) about $1,116 per flown leg, Frontier (F9) $1,049, American $865; network average $564.
Live MCP answer (Dec 10): PSA $1,115.92 (237,341 flown legs), Frontier $1,048.82, American $865.39,
Allegiant $760.60, JetBlue $735.33.
Verified in DuckDB (Workbench, Dec 10): same five carriers, same values to the cent; network average $563.65.
Caveat to say out loud: one industry-average $/min for every carrier, so regionals are overstated.

## What to say if asked "how do you know Claude didn't make it up?"

Every number Claude gives comes from a tool call we can show (MQL above). The same number is recomputed
from the raw legs in DuckDB, with no Mongo in the loop. Text answers cite a passage `_id` and EDGAR url,
and Q3's check confirms the passage says what Claude quoted.
