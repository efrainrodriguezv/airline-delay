# CLAUDE.md — Airline Delay Propagation (FlightWise)

> Context file for Claude Code. Put it at the root of `airline-delay/` so every session starts with the full picture. Sections marked **TODO** are things I need to confirm.

**Final submission due: Fri Dec 11, 2026, 11:59 PM CT.** Today is Dec 8. Every task gets judged against the rubric in §2. If work doesn't earn rubric points, it waits until after Dec 11.

---

## 1. The project

**Question:** *Where does delay propagate through a US airline's network, and what does it cost the carrier?*

We rebuild each aircraft's day from its **tail number**, measure how much a delay grows as the plane flies its next legs, separate weather-driven delay from propagated delay (NOAA), and put a cost on propagated delay using carrier financials (SEC / DOT Form 41).

- **Course:** ADSP 32030, Scalable Data Systems and AI Pipelines (UChicago, Prof. Steven Barry)
- **Repo:** `github.com/efrainrodriguezv/airline-delay`
- **Named audience:** airline network-planning and strategy teams benchmarking against peers, and the consultants who advise them (e.g. an airline practice at a firm like BCG).
- **What a good answer changes:** it shows which hubs and rotations amplify delay most, and how much that costs in delay-variable dollars per carrier. That points to where schedule buffer or spare aircraft would pay back.
- **Honest positioning:** this is a diagnostic and research asset, not a SaaS product. Airlines have better internal data, Cirium/OAG/FlightAware own reliability analytics, and every input is public. Say that on a slide; it makes the problem more credible, not less.

---

## 2. Rubric → what we must show (200 pts)

| # | Criterion | Pts | What "Excellent" requires from *this* project |
|---|---|---|---|
| 1 | Business problem | 20 | §1 above: specific question, named audience, why it matters, what changes |
| 2 | Data sources & challenges | 20 | Every source with **size/rows and how obtained**, right to use, big-data rule met, hard parts named + handled (§3) |
| 3 | EDA | 40 | Shape, distributions, missing values, outliers, **what surprised us**, and how findings changed the design (rotation-ordering fix, regional share) |
| 4 | Queries & technical work | 40 | Multi-source joins, window functions (rotation chains), aggregations, Atlas Search / Mongo pipeline stages; **ask it twice**; performance notes (partitioning, broadcast joins) |
| 5 | Architecture & pipeline | 40 | End-to-end pipeline with **≥3 counting tools**, each with a clear job; architecture diagram; choices justified; **runs from the repo** |
| 6 | Findings & presentation | 40 | Conclusions that answer the question, shown visually; **live demo (Claude over MongoDB MCP)**; ~10-min recording covering deck + demos |

### Tools that COUNT toward the three (per brief)
**MongoDB Atlas (incl. Atlas Search), Spark, Kubernetes on GKE, DuckDB, Claude with the MongoDB MCP server.**

We use four: **Spark, MongoDB Atlas + Atlas Search, DuckDB, Claude via MongoDB MCP.**
Neo4j, Airflow, Pub/Sub, BigQuery and LangGraph **do not count**. Keep any of them only if they already work. Don't build new things on them this week.

### What the course looks for (bonus judgment, not separate points)
- **Scale out, not up:** Spark on Dataproc, plus one sentence on why one machine isn't enough.
- **Right store per access pattern:** one sentence each. Parquet/DuckDB for columnar scans and cross-checks. MongoDB documents for serving per-carrier / per-route / per-tail-day views. Atlas Search for text.
- **Search or streaming:** Atlas Search over 10-K / filing text (primary). Spark Structured Streaming is insurance (§7).
- **AI step with output checked:** Claude over the MongoDB MCP server answers questions, and each answer is verified against a DuckDB query.
- **Ask it twice:** the 41.2% late-aircraft share (Spark vs DuckDB). Add a second number (e.g. propagated-delay cost for one carrier, MQL vs DuckDB SQL).

---

## 3. Data sources

| Source | Content | How obtained | Right to use | Size / rows |
|---|---|---|---|---|
| **BTS On-Time Performance** (Reporting Carrier) | Per-leg schedule/actual times, delay causes, tail number, operating vs marketing carrier | Monthly zip downloads → GCS | US federal public data | **149,718,295 legs**, 2003–2025 (276 monthly files), **65 GB uncompressed CSV** (measured). Full run `bts-full-12090534` (Dec 9): 112.6M chained legs, continuity 99.60%; 1.72B delay minutes, late aircraft 38.3%. Parquet (Snappy, by Year/Month): `curated/flights` 1.69 GiB, `curated/rotation` 2.63 GiB |
| **NOAA hourly (ISD / LCD)** | Station observations near airports | NOAA bulk download → GCS | US federal public data | **TODO** |
| **SEC EDGAR (10-K text + XBRL financials)** | Carrier cost lines; filing text for Atlas Search | EDGAR API (needs a `User-Agent` header with contact email) | Public filings | **TODO** |
| **DOT Form 41** (if used) | Airline cost detail by carrier | BTS TranStats | US federal public data | **TODO** |

**Big-data rule: risk to manage.** The brief says the data must *not fit in a laptop's memory or disk*, or be streaming. 65 GB raw (measured) fits on a laptop disk, so argue memory, not disk: 65 GB is ~4× a 16 GB laptop's RAM before any join. Make the case with **actual numbers**: uncompressed size, row count (149.7M legs), and the cost of the rotation self-join × hourly weather join at full history. If the numbers look borderline, add the streaming insurance in §7.

**Hard parts (name them + how we handled each):**
1. **Rotation ordering:** sort legs within a tail-day by actual departure time, not scheduled time. Sorting by schedule interleaved cross-day chains; the fix took continuity from 98.6% to 99.4%.
2. **Operating vs marketing carrier:** about a quarter of legs are flown by regionals under a major's code. Attribute cost to the operating carrier.
3. **Carrier ↔ SEC entity mapping:** `bridge_carrier_cik`. Some regionals are subsidiaries or private, so state the coverage gaps.
4. **Delay cost is not total cost:** only delay-variable costs scale with minutes (crew, fuel, some airport fees). Ownership and overhead don't. Cite passenger-borne costs from published research; don't model them.
5. **Weather station ↔ airport matching** and hourly alignment with local vs UTC times.
6. **Missing tail numbers / cancelled legs:** quantify and exclude explicitly.
7. **Cloud Shell disk fills up** when unzipping: unzip on Dataproc / stream from GCS instead.

---

## 4. Data model

- `fact_flight`: one row per leg (BTS grain)
- `fact_rotation`: per-tail ordered chain within an aircraft-day, inbound→outbound delay links (window functions)
- `fact_weather_hourly`: NOAA keyed to airport + hour (UTC)
- `fact_financial`: carrier-year delay-variable cost lines
- Dimensions: carrier, airport, date, aircraft
- `bridge_carrier_cik`

**MongoDB serving documents** (what Claude queries over MCP):
- `carrier_profiles`: one doc per carrier-year: propagation stats, top amplifying hubs, cost per propagated minute, total propagated cost, with embedded arrays
- `hub_amplification`: one doc per carrier × hub
- `filings`: 10-K sections (risk factors, operations, cost discussion) with an **Atlas Search index**

---

## 5. Architecture

```
BTS zips ──┐
NOAA ──────┼─► GCS raw ─► Spark (Dataproc Serverless) ─► Parquet curated ─┬─► DuckDB  (EDA, cross-checks, "ask it twice")
SEC/Form41 ┘                                                              └─► MongoDB Atlas (serving docs + Atlas Search on filings)
                                                                                       │
                                                                   Claude ◄── MongoDB MCP server   (demo: answers checked vs DuckDB)
```

Each counting tool has one job:
- **Spark:** distributed transform at full history (clean, rotations, weather join)
- **DuckDB:** fast local SQL over curated Parquet, used for EDA and independent verification
- **MongoDB Atlas + Atlas Search:** document serving layer + text search over filings
- **Claude + MongoDB MCP:** natural-language analyst interface, checked against SQL

The README needs a real diagram image (export to `docs/architecture.png`), not only ASCII.

---

## 6. Current state

As of the Week 8 check-in (Nov 16):
- 1,181,884 legs processed (2 sample months). Late aircraft = **41.2%** of delay minutes, matched in Spark and DuckDB. Rotation continuity 99.4%.
- GCP project `efrains-32030-class-project` (professor's billing, **do not create or upgrade any billing account**). Neo4j Aura connected.

**TODO, fill in before Claude Code starts:** Has the full backfill run? Is the cost mapper done? Is Mongo loaded? Is the MongoDB MCP server set up in Claude?

---

## 7. Plan to Dec 11 (cut-down)

**Tue Dec 8 (tonight)**
- Inventory what exists. Get the full-history Spark job running/finished; record row counts and sizes for §3.
- Secrets audit: move everything to `.env`, add `.env.example`, run `gitleaks detect` on the repo **including history**. Rotate anything ever committed.

**Wed Dec 9**
- Full-scale EDA notebook (DuckDB over curated Parquet): shape, null rates (tail number, delay causes), distributions, outliers (e.g. delays > 24h, negative turn times), surprises. Export charts to `docs/figures/`.
- Cost mapper → `fact_financial` + propagated cost per carrier.
- Load Mongo collections (§4); create Atlas Search index on `filings`.

**Thu Dec 10**
- Configure Claude with the **MongoDB MCP server**; script 3–4 demo questions (e.g. "Which carrier's hubs amplify delay most in 2024?", "What did Carrier X's 10-K say about delays?" via Atlas Search). For each one, a DuckDB query that verifies the answer → `verification/`.
- Second "ask it twice" number (MQL aggregation vs DuckDB SQL).
- README: problem, architecture diagram, data sources + where to get them, how to run (`make` targets or numbered scripts), results.
- *Insurance, only if big-data case is weak:* Spark Structured Streaming with the file source over a GCS folder; replay one day of BTS files minute by minute, compute rolling propagation by hub.

**Fri Dec 11**
- Deck finalized (I write the words). Record ~10 min: problem → data → EDA → architecture → queries → live MCP demo → findings.
- Final secret scan of repo, zip, slides and recording. Zip (no data). Submit by early evening, not 11:58 PM.
- Shut down Dataproc / any running resources.

**Cut entirely this week:** custom MCP server, LangGraph agent, ADS-B, buffer simulation, new Neo4j work, Pub/Sub, Airflow (unless it already runs).

---

## 8. Submission checklist

- [ ] GitHub link in submission box
- [ ] README: problem statement, architecture diagram, data provenance (+ download instructions, no data committed), how to run end to end, results
- [ ] Zip: code, SQL, notebooks, slides, any app. **No data**
- [ ] Recording (MP4 or Zoom), ~10 min, covers deck **and** live demos
- [ ] **No keys, passwords, tokens or connection strings** in repo, git history, zip, slides or recording (watch for terminals/env vars on screen while recording)
- [ ] All Dataproc / running resources shut down

---

## 9. How Claude Code should work in this repo

- **Python 3.** PySpark for heavy transforms, DuckDB for checks. Readable SQL (CTEs; no `SELECT *` in curated layers).
- Every pipeline step must be **idempotent** (rerunnable per partition) and **testable on one month** before full runs. Partition Parquet by year/month.
- Every headline number gets an **independent cross-check** (DuckDB vs Spark or vs MQL). Put them in `verification/`.
- Note performance choices in code comments and the README (partition pruning, broadcast of small dims, file sizes).
- Secrets live only in `.env` (gitignored). Never print connection strings in logs or notebooks.
- **GCP:** follow `docs/GCP_GUARDRAILS.md`. In short: `us-central1` only; scale to zero; label everything (`project=flightwise`, `owner=efrain`, `env=dev|demo`, `stage=ingest|transform|serve|adhoc`, `ttl=yyyy-mm-dd`). **Ask before creating anything that bills by the hour.** Never create or upgrade a billing account.
- **Brief and rubric:** `docs/assignment.md` is the source of truth. Check its exact wording before claiming a requirement is met.
- Small, reviewable commits.
- **AI use:** allowed on every part, but I'm responsible for every line, query and number. Explain the code so I can defend it. Draft outlines and give feedback on deck/README text; I write the final words.
- Push back if a choice is weak or doesn't earn rubric points.

---

## 10. Repo layout (proposed; reconcile with the existing repo)

```
airline-delay/
├── CLAUDE.md
├── README.md
├── .env.example
├── Makefile               # make ingest / transform / load / verify
├── spark/                 # clean_flights, build_rotations, join_weather, cost_mapper
├── sql/                   # DuckDB models + EDA queries
├── mongo/                 # loaders, aggregation pipelines, Atlas Search index def
├── verification/          # ask-it-twice + MCP answer checks
├── notebooks/             # EDA
├── stream/                # (insurance) Structured Streaming replay
├── docs/                  # assignment.md, GCP_GUARDRAILS.md, architecture.png, figures/, slides
└── tests/                 # incl. rotation-ordering test
```
