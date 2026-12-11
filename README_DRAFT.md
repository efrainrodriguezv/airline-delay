<!--
DRAFT for Efrain to rewrite in his own words. Not final.
- Lines starting "EFRAIN:" inside HTML comments are notes to you; they don't render on GitHub. Delete them when done.
- Every number below comes from your own runs (Spark job bts-full-12090534, 01_eda, 02_cost_mapper, Mongo load on Dec 10). Re-check any you change.
- No secrets, URIs or bucket names in here. Keep it that way.
-->

# Airline delay propagation: where it spreads and what it costs

**ADSP 32030 Scalable Data Systems and AI Pipelines, final project.** Efrain Rodriguez, December 2026.

## 1. The problem

**Question:** where does delay propagate through a US airline's network, and what does that propagated delay cost the carrier?

When an aircraft arrives late, every later leg it flies that day starts late too. BTS calls this *late-aircraft delay*, and it is the single largest cause of delay in the US system: **38.3% of all 1.72 billion delay minutes from 2003 to 2025**. It is also the cause an airline controls most directly, through schedule buffer, turn times and spare aircraft.

**Audience:** airline network-planning and strategy teams benchmarking against peers, and the consultants who advise them.

**What a good answer changes:** it shows which carriers and hubs amplify delay most and puts a dollar figure on it, which points to where extra buffer or spare aircraft would pay back. It also yields practical scheduling advice (see the BOS–LGA finding in §6).

**Positioning:** this is a diagnostic and research asset built entirely on public data. Airlines have better internal data, and firms such as Cirium, OAG and FlightAware sell reliability analytics. The value here is a reproducible, peer-comparable view at full 23-year history.

<!-- EFRAIN: rubric #1 wants "specific, named audience, why it matters, what changes". Consider naming the consultant use case (BOS-LGA) in one sentence up top. -->

## 2. Architecture

![Architecture](docs/architecture.png)

Orange boxes are the class tools that count toward the three. The image is drawn by `docs/architecture_diagram.py`; the same flow as text:

<details><summary>Mermaid version</summary>

```mermaid
flowchart LR
  BTS[BTS On-Time Performance<br/>276 monthly zips, 2003-2025] --> GCS[(Google Cloud Storage<br/>raw CSV, 65 GB)]
  GCS --> SPARK[Spark on Dataproc Serverless<br/>clean, cast, rotation window]
  SPARK --> PQ[(Curated Parquet<br/>flights 1.69 GiB, rotation 2.63 GiB<br/>partitioned by Year/Month)]
  PQ --> DUCK[DuckDB<br/>EDA, cost mapper, cross-checks]
  DUCK --> JSONL[serving JSONL]
  SEC[SEC EDGAR 10-K text] --> MONGO
  A4A[A4A delay cost per minute] --> DUCK
  JSONL --> MONGO[(MongoDB Atlas<br/>serving docs + Atlas Search)]
  MONGO --> MCP[MongoDB MCP server]
  MCP --> CLAUDE[Claude<br/>analyst Q&A, answers checked vs DuckDB]
```

</details>

Each class tool has one job:

| Tool | Job | Why this tool fits |
|---|---|---|
| **Spark** (Dataproc Serverless) | Full-history transform: 65 GB of CSV to typed Parquet, plus the per-tail rotation window over 149.7M legs | The raw data is about 4x a laptop's RAM before any join, and the rotation step is a window over every aircraft-day. Scale out, then scale to zero when the batch ends. |
| **DuckDB** | EDA, the cost mapper, and independent recomputation of every headline number | Columnar SQL straight over Parquet on one machine; the curated layer is small enough once Spark has done the heavy pass. |
| **MongoDB Atlas + Atlas Search** | Serving layer: one document per carrier-year and per carrier-hub-year, plus 10-K passages with a full-text index | The questions an analyst asks ("show me AA in 2025 and its worst hubs") map to one document each; filing text needs relevance-ranked search. |
| **Claude + MongoDB MCP server** | Natural-language analyst interface over the serving documents and filings | Lets a non-SQL user ask questions; every scripted answer is verified against a DuckDB query. |

Performance choices (more in code comments):
- Explicit schema, read as strings then cast: skips Spark's inference pass over 65 GB and keeps 23 years of files consistent.
- Parquet partitioned by `Year/Month` with dynamic partition overwrite, so one month can be rerun alone and DuckDB prunes partitions.
- 400 shuffle partitions for the full run with adaptive query execution coalescing small ones.
- The EDA notebook scans Parquet once and caches every aggregate in a local DuckDB file; later runs only redraw charts.

## 3. Data sources

No data is committed to this repo. Every source is public.

| Source | What we use | How obtained | Size | Right to use |
|---|---|---|---|---|
| **BTS Reporting Carrier On-Time Performance** | Per-leg schedule and actual times, five delay causes, tail number, operating carrier | Monthly zip files from BTS TranStats, streamed to GCS | 276 monthly files (Jun 2003 – Dec 2025), **65 GB uncompressed CSV, 149,718,295 legs** | US federal public data |
| **SEC EDGAR 10-K filings** | Text of Items 1, 1A, 2 and 7 for 11 carriers, last three 10-Ks each | EDGAR full-text API with a descriptive User-Agent (`mongo/fetch_filings.py`) | 4,363 passages of about 2,000 characters | Public filings |
| **Airlines for America, U.S. Passenger Carrier Delay Costs** | 2025 cost per block minute ($98.41) split into crew, fuel, maintenance, ownership, other | Published table, [airlines.org](https://airlines.org/dataset/u-s-passenger-carrier-delay-costs/) (from DOT Form 41) | One row per cost component | Public, cited |
| **OurAirports + US Census boundaries** | Airport coordinates and state outlines for the hub maps | Downloaded by the EDA notebook into `data/reference/` | Small | Public domain / open |

**Why there is no weather feed.** The proposal planned to join NOAA hourly weather to separate weather delay from propagated delay. BTS already does that split: every delayed leg carries minutes by cause (carrier, weather, NAS, security, late aircraft). The cost model prices **only late-aircraft minutes**, so weather delay is excluded from the cost by design. The NOAA join, and SEC XBRL financials for carrier-specific cost rates, are listed under future work (§6) rather than claimed as delivered sources.
<!-- EFRAIN: honest framing per your call. Note BTS weather minutes cover only "extreme" weather; ordinary weather is booked under NAS. That is why NOAA still matters as future work, not as a gap in the cost number. -->

**Big-data rule.** 65 GB of raw CSV is about four times the memory of a 16 GB laptop before any join, and the rotation step needs a window over all 149.7M legs partitioned by tail number and day. That is why the transform runs on Spark.

### Hard parts and how we handled them

1. **Rotation ordering.** Ordering legs within a tail-day by scheduled time interleaved next-day flights into the chain. Ordering by actual departure (scheduled + departure delay) took continuity from 98.6% to 99.4% on the sample, and **99.60%** on the full history (112.6M chained legs).
2. **Operating vs marketing carrier.** About a quarter of legs are flown by regionals under a major's brand. Cost is attributed to the operating carrier (`Reporting_Airline`), which is the airline whose crew and aircraft absorb the minutes.
3. **Delay cost is not total cost.** Only some costs scale with minutes, so the cost mapper reports three scenarios (§6) instead of one number.
4. **Missing tails and cancellations.** 0.65% of legs have no tail number and 1.83% are cancelled; both are excluded from rotations and counted explicitly.
5. **Odd turn times.** 1.29M chained legs have a negative *scheduled* turn (likely aircraft swaps) against only 17K negative *actual* turns; the propagation metrics cap or exclude them.
6. **Delay causes start in June 2003**, so cost series start in 2004.
7. **Cloud Shell disk fills up** unzipping BTS files; zips were streamed to GCS and the heavy work runs on Dataproc and a Vertex AI Workbench instance.

## 4. Repository layout

```
spark/bronze_to_silver.py        BTS CSV -> Parquet (flights, rotation), cause totals, row counts
verification/                    ask-it-twice checks (DuckDB SQL, MQL)
notebooks/01_eda.ipynb           EDA over curated Parquet (DuckDB)
notebooks/02_cost_mapper.ipynb   propagated delay minutes -> dollars per carrier and hub; writes serving JSONL
notebooks/eda_helpers.py         shared DuckDB/plot helpers
mongo/                           Atlas loader, EDGAR fetcher, Atlas Search index + demo
docs/                            course brief, GCP guardrails, figures/
.env.example                     every setting the code reads; copy to .env (gitignored)
```

## 5. How to run it end to end

Prerequisites: a GCP project with Cloud Storage and Dataproc enabled, the `gcloud` CLI, Python 3.11+, and a MongoDB Atlas cluster (the free M0 tier is enough). Copy `.env.example` to `.env` and fill it in. Never commit `.env`.

<!-- EFRAIN: rubric #5 says "runs from the repo". There is no Makefile or numbered scripts yet; the commands below are the honest version. A small scripts/01_download_bts.sh would make step 1 one command. Ask if you want it. -->

**Step 1. Download BTS to Cloud Storage** (run in Cloud Shell; the zips are streamed, not unzipped on disk):

```bash
source .env
for y in $(seq 2003 2025); do for m in $(seq 1 12); do
  f="On_Time_Reporting_Carrier_On_Time_Performance_1987_present_${y}_${m}.zip"
  curl -sf "https://transtats.bts.gov/PREZIP/$f" -o /tmp/bts.zip || continue
  unzip -p /tmp/bts.zip '*.csv' | gzip | gcloud storage cp - "gs://$GCS_BUCKET/raw/bts_csv/${y}_${m}.csv.gz"
done; done
```
<!-- EFRAIN: replace with the exact loop you actually ran on Dec 8 if it differed. -->

**Step 2. Transform with Spark** (Dataproc Serverless; full history took [RUNTIME]):
<!-- EFRAIN: put the real runtime of bts-full-12090534 here. -->

```bash
gcloud dataproc batches submit pyspark spark/bronze_to_silver.py \
  --region=$GCP_REGION \
  --labels=project=flightwise,owner=efrain,env=dev,stage=transform,ttl=2026-12-18 \
  -- gs://$GCS_BUCKET/raw/bts_csv gs://$GCS_BUCKET/curated 400
```

Test on one month first by pointing the job at a folder holding a single file and dropping the last argument (default 16 partitions).

**Step 3. EDA and cost mapper** (DuckDB over the curated Parquet, on any machine with ~8 GB free disk; we used a Vertex AI Workbench instance):

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
mkdir -p data/curated
gcloud storage cp -r gs://$GCS_BUCKET/curated/flights gs://$GCS_BUCKET/curated/rotation data/curated/   # ~4.3 GiB
jupyter nbconvert --to notebook --execute --inplace notebooks/01_eda.ipynb
jupyter nbconvert --to notebook --execute --inplace notebooks/02_cost_mapper.ipynb
```
Charts go to `docs/figures/`; the cost mapper writes `data/serving/{carrier_profiles,hub_amplification,fact_financial}.jsonl`.

**Step 4. Load MongoDB Atlas and build the search index:**

```bash
pip install -r mongo/requirements.txt
python mongo/fetch_filings.py        # SEC EDGAR -> data/serving/filings.jsonl (needs SEC_USER_AGENT)
python mongo/load_serving.py         # loads all data/serving/*.jsonl, creates Atlas Search index filings_text
python mongo/search_demo.py          # sample Atlas Search queries
```

**Step 5. Verify (ask it twice):**

```bash
duckdb < verification/late_aircraft_share.sql      # Spark totals recomputed in DuckDB
python verification/ask_it_twice_cost_mql.py       # AA 2025 propagated cost: three MQL paths vs DuckDB
```

**Step 6. Claude over the MongoDB MCP server:** see §7.

**Shut down** any Dataproc batches or clusters and stop the Workbench instance when done (`docs/GCP_GUARDRAILS.md`).

## 6. Results

### EDA (149.7M legs, 2003–2025)

<!-- EFRAIN: pick 3-4 figures max for the README; the rest live in docs/figures. -->
![Delay minutes by cause](docs/figures/eda_04_delay_minutes_by_cause.png)
![Late-aircraft share through the day](docs/figures/eda_07_delay_through_the_day.png)

- **Typical flight is early, the tail is long.** Median arrival delay is −4 minutes, mean +5.7, 99th percentile 172; 19.7% of legs arrive 15+ minutes late.
- **Late aircraft is the biggest cause and it compounds.** It is 38.3% of all delay minutes. Its share rises from 10% on an aircraft's first leg of the day to 58% by the eighth, and from 8% of delay at 6am departures to 50% at 8pm.
- **Turn buffers absorb little.** Median scheduled turn is 49 minutes. Once inbound delay exceeds the buffer, a median 0.92 of each extra minute carries into the next departure.
- **Where it lands.** Carried-over inbound delay is worst at MCO, BOS, LAS and LGA (74–79 minutes) and lowest at big connecting hubs such as DFW, CLT and ORD (51–56).

**Consultant finding: Boston–LaGuardia.** Summer 2023–25, BOS↔LGA has *lower* average arrival delay than the network (8.7 vs 13.6 minutes) but three times the cancellation rate (5.7% vs 1.9%; 8.5% in July). Flights before 9am average 2 minutes of departure delay and 2.7% cancellations; from 4pm it is 31 minutes and 11.0%. Late aircraft is a smaller share here (29.6% vs 41.4%), so the driver is afternoon airspace and cancellations, not propagation. **Recommendation:** book the 7–11am departures and hold a backup for afternoon flights.

### Cost of propagated delay

Method: BTS late-aircraft minutes, attributed to the operating carrier, times the A4A 2025 cost per block minute. Three scenarios, all in 2025 dollars:

| Scenario | $/min | What it counts |
|---|---|---|
| Low | 40.96 | Crew + other (a gate hold) |
| **Base** | **88.65** | All delay-variable costs (excludes aircraft ownership) |
| High | 98.41 | Full A4A block-minute cost |

![Propagated cost by carrier](docs/figures/cost_01_propagated_cost_by_carrier.png)

- **2025: 43.9M late-aircraft minutes = $3.89B base ($1.80–4.32B)**, the highest in the series.
- **2004–2025 total: $57.4B base ($26.5–63.7B).**
- By carrier, 2025 base: American $827M, Southwest $762M, Delta $402M, United $396M.
- Per leg, PSA ($1,116) and Frontier ($1,049) lead; the network average is $564.
- American's DFW hub alone is $169M, 20% of AA's total, with 82% of inbound late-aircraft delay passed through to the next leg. Southwest's DEN, LAS and DAL pass through **more than 100%**: those stations amplify delay instead of absorbing it.
- Regional carriers fly 25% of legs and carry 22% of the cost.

### Ask it twice

| Number | Way 1 | Way 2 | Result |
|---|---|---|---|
| Legs, months, chained legs, continuity, late-aircraft share | Spark job | DuckDB over Parquet | All five match (149,718,295 / 276 / 112.59M / 99.60% / 38.31%) |
| American 2025 propagated cost, base | DuckDB SQL: $827,294,388.30 | MQL: sum of hub docs, stored profile, minutes × rate | All four match to the cent |

### Limitations

- One industry-average cost per minute for every carrier; this overstates regionals, whose minutes are cheaper.
- Airline cost only; passenger time and missed connections are not modeled.
- Propagation is measured within one aircraft's day; crew and passenger connections are not chained.

### Future work

- **NOAA hourly weather join.** BTS books only extreme weather as "weather"; ordinary weather lands in NAS delay. Matching NOAA stations to airports by hour (UTC) would show how much NAS and late-aircraft delay starts with weather, for example on the BOS–LGA afternoons.
- **SEC XBRL financials.** Carrier-specific cost per minute from each airline's reported crew, fuel and maintenance lines, instead of one industry average. Needs a carrier-to-SEC-entity bridge; several regionals are subsidiaries or private.
- **Crew and passenger chains**, so propagation is followed beyond one aircraft.

## 7. Demo: Claude over the MongoDB MCP server

<!-- PLACEHOLDER: the MCP demo is being built in a separate thread. Fill in once it runs:
- How to configure the MongoDB MCP server in Claude (read-only user; connection string from env, never in a file in this repo)
- The 3-4 scripted questions and Claude's answers (screenshots in docs/figures/mcp_*.png)
- For each answer, the DuckDB query in verification/ that confirms it, and whether it matched
-->

_Coming soon._

## 8. Use of AI

Claude (Anthropic) helped draft code, notebooks and this README outline. I reviewed, ran and verified every line, query and number; each headline number is cross-checked as shown above.
<!-- EFRAIN: reword in your own voice; the course says AI is allowed but you're responsible for everything. -->
