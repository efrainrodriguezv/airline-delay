# ADSP 32030 — Final Project Brief

Source: course assignment page (Prof. Steven Barry). Kept verbatim in substance for reference inside the repo.

## Final submission

**Due Friday, December 11, 2026, 11:59 PM CT.** Three parts:

1. **A link to your GitHub repository.** Your code, with a README that states the problem, shows the architecture, and explains how to run the pipeline. Paste the link in the submission comment or the text box.
2. **A zip of all your materials:** code, SQL, notebooks, slides and any app. You do not need to include the data; say in the README where it comes from.
3. **Your recorded presentation**, as an MP4 file or a Zoom recording, about 10 minutes. The time is approximate: enough to go over your slide deck and show your demos.

The recording is your showcase: walk through your slides, highlight what you built, run your demos, and finish on your conclusions and findings.

> **No keys, passwords, tokens or connection strings in the repo, the zip, the slides or the recording.**

## Grading rubric (200 points)

| # | Criterion | Points | Full marks look like |
|---|---|---|---|
| 1 | Business problem | 20 (10%) | A specific, sound problem with a named audience; clear why it matters and what a good answer changes |
| 2 | Data sources and their challenges | 20 (10%) | Every source named with size or rate and how it was obtained; meets the big-data rule (bigger than one computer, or streaming); the hard parts named and handled |
| 3 | EDA | 40 (20%) | Shape, distributions, missing values and outliers profiled; findings that shaped the design; clear visuals |
| 4 | Queries and technical work | 40 (20%) | Complex, correct queries (multi-source joins, windows, aggregations, search or pipeline stages); results checked against the source; performance considered |
| 5 | Architecture and pipeline | 40 (20%) | A working end-to-end pipeline using three or more class tools, each with a clear job; an architecture diagram; choices justified; runs from the repo |
| 6 | Findings and presentation | 40 (20%) | Conclusions that answer the problem, shown visually (charts, dashboard, app); a demo (MCP, app, live pipeline); a recording that covers the deck and the demos |

### Rating bands (each criterion)

| Rating | Share of points | 20-pt criteria | 40-pt criteria |
|---|---|---|---|
| Excellent | 90–100% | 20 to >17 | 40 to >35 |
| Proficient | 75–89% | 17 to >14 | 35 to >29 |
| Developing | 50–74% | 14 to >9 | 29 to >19 |
| Insufficient | under 50% | 9 to >0 | 19 to >0 |

## What every final project must have

- **A compelling business problem:** who has it, why it matters, and what a good answer changes.
- **Identified data sources:** where the data comes from, how you get it, your right to use it, and what makes it hard.
- **Big data:** bigger than one computer (it will not fit in a laptop's memory or disk), or real time / streaming (for example Spark Structured Streaming).
- **Exploratory data analysis (EDA):** shape, distributions, missing values, outliers, and what surprised you.
- **Complex queries:** joins across sources, aggregations, windows, search or pipeline stages, with the numbers checked.
- **An end-to-end pipeline using at least three tools from class:** ingest, store, transform, query and serve, each tool with a clear job.
- **Findings are the payoff:** show them visually (charts, a dashboard or an app), and consider an MCP server, a live demo or an application.

## What this course looks for

- **Scale out, not up:** distributed processing with Spark (for example on Kubernetes/GKE) where one machine is not enough, and a short explanation of why.
- **The right store for the data:** documents in MongoDB Atlas, files in DuckDB or Parquet, and a sentence on why each fits its access pattern.
- **Search or streaming:** Atlas Search over text, or a streaming feed processed as it arrives (Spark Structured Streaming).
- **An AI step in the pipeline:** Claude over the MongoDB MCP server, or a model scoring or classifying the data, with its output checked.
- **Ask it twice:** at least one key number computed two ways (for example SQL and MQL) that agree.

## Tools that count toward the three

**MongoDB Atlas (including Atlas Search), Spark, Kubernetes on GKE, DuckDB, Claude with the MongoDB MCP server.**

## Example project (last year)

*Surviving Chicago* ranked Chicago's 77 community areas with a "Survival Index" built from crime, weather, demographics and business licenses: MySQL → Snowflake star schema → Claude through a Snowflake MCP server → Streamlit dashboard and Leaflet map.

Copy its shape: a clear question, a star schema, Claude over MCP, visual findings and a live demo. It would **not** pass this year's big-data rule (≈195k crimes from 2025, 49k business licenses). To pass, it would use the full 2001–present crime history and add a live feed (e.g. CTA train arrivals). In 32030 the same idea would run on Spark over the full history, keep incidents as documents in MongoDB Atlas, and stream the live feed.

Other starting points from the brief: full-scale Surviving Chicago; Divvy rebalancing (trip history + GBFS feed); late-train detector (CTA Train Tracker via Spark Structured Streaming); NYC TLC taxi/rideshare demand; GH Archive open-source pulse.

## Timeline

| Milestone | Points | Due |
|---|---|---|
| Proposal and data sources | 10 | Tue Oct 27, 11:59 PM CT |
| Week 8 check-in | 10 | Slides by Mon Nov 16, 11:59 PM CT; present Tue Nov 17 |
| Final submission | 200 | Fri Dec 11, 11:59 PM CT |

## Policies

- **Free tiers:** build on free tiers and trial credits, and shut down what you no longer need. **Do not upgrade your account to a billing account.**
- **AI tools:** Claude and other AI tools are welcome on every part. You are responsible for every line, query and number you submit.
