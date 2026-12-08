# GCP Guardrails — `efrains-32030-class-project`

Cloud project for the ADSP 32030 final project (airline delay propagation + 10-K costs).
Billing is paid by the course (Steven Barry). This file is the operating policy: what may run, how it is tagged, how cost is watched, and how everything is shut down.

> Lives at `docs/GCP_GUARDRAILS.md`. The repo-root `README.md` is the project README the rubric grades (problem, architecture, how to run).

| | |
|---|---|
| Project ID | `efrains-32030-class-project` |
| Owner | Efrain Rodriguez (project Owner role) |
| Billing owner | Steven Barry (course billing account) |
| Default region | `us-central1` |
| Monthly soft cap | **$50** (raise only after a note in the Change Log) |
| Final submission | Dec 11, 2026; full teardown review by **Dec 18, 2026** |

---

## 1. Principles

1. **Scale to zero by default.** Prefer serverless (Dataproc Serverless, Cloud Run with min instances = 0, BigQuery on-demand) over anything that runs 24/7.
2. **Storage is cheap, idle compute is not.** Persistent clusters and VMs need a reason, an idle timeout and an entry in the Resource Register.
3. **One region.** Everything lives in `us-central1`, including MongoDB Atlas (GCP / Iowa). Cross-region egress is the hidden cost.
4. **Everything is labeled.** No label, no resource.
5. **If it isn't in the register, it gets deleted.**
6. **Never create or upgrade a billing account** (course policy).

---

## 2. Required labels

Apply to every bucket, cluster, batch, job, service and dataset.

| Key | Values | Example |
|---|---|---|
| `project` | `flightwise` | `project=flightwise` |
| `owner` | `efrain` | `owner=efrain` |
| `env` | `dev` \| `demo` | `env=dev` |
| `stage` | `ingest` \| `transform` \| `serve` \| `adhoc` | `stage=transform` |
| `ttl` | date the resource may be deleted (`yyyy-mm-dd`) | `ttl=2026-12-18` |

```bash
# Examples
gcloud storage buckets update gs://BUCKET --update-labels=project=flightwise,owner=efrain,env=dev,stage=ingest,ttl=2026-12-18
gcloud dataproc batches submit pyspark job.py --region=us-central1 \
  --labels=project=flightwise,owner=efrain,env=dev,stage=transform,ttl=2026-12-18
```

---

## 3. Allowed services

| Service | Use | Guardrail |
|---|---|---|
| Cloud Storage | Raw BTS / NOAA / SEC files, Parquet lake | Lifecycle rules (§5); Standard class, single region |
| Dataproc Serverless | Spark transforms, rotations, weather join | Batches end on their own; max executors set per job |
| Dataproc cluster | Only if Serverless can't do the job | `--max-idle=30m`, `--max-age=8h`, register entry required |
| BigQuery | Optional analytics / cross-check | `--maximum_bytes_billed` on every query; partitioned tables |
| Cloud Run | App / API demo | `--min-instances=0`, `--max-instances=2` |
| MongoDB Atlas | Serving layer + Atlas Search | Billed **outside GCP**; use M0 free tier unless approved |
| Compute Engine VMs | Avoid | Only with register entry and a scheduled stop |
| GPUs, Vertex AI endpoints, GKE | **Not allowed** without a Change Log entry | Always-on cost |

Turn on only the APIs in use:

```bash
gcloud config set project efrains-32030-class-project
gcloud config set compute/region us-central1
gcloud config set dataproc/region us-central1

gcloud services enable storage.googleapis.com dataproc.googleapis.com
# Only when needed:
# gcloud services enable bigquery.googleapis.com run.googleapis.com
gcloud services list --enabled
```

---

## 4. Cost visibility

> **Billing access note:** project Owner does **not** include rights on the billing account.
> Budgets and billing export to BigQuery need the **Billing Account Costs Manager** (or Administrator) role on Steve's billing account.
> Action: ask Steve either to create the budget below or to grant that role.

**Budget alerts** (on the course billing account, scoped to this project):

| Threshold | Amount | Action |
|---|---|---|
| 50% | $25 | Review the Resource Register |
| 90% | $45 | Stop non-essential jobs; write a note in the Change Log |
| 100% | $50 | Stop everything except storage; email Steve |

```bash
gcloud billing budgets create \
  --billing-account=BILLING_ACCOUNT_ID \
  --display-name="flightwise-monthly" \
  --budget-amount=50USD \
  --filter-projects=projects/efrains-32030-class-project \
  --threshold-rule=percent=0.5 \
  --threshold-rule=percent=0.9 \
  --threshold-rule=percent=1.0
```

**Where to look**
- Console → Billing → Reports, filtered to this project, grouped by *Service* then by label `stage`.
- Optional: billing export to BigQuery (dataset `billing_export`) for a weekly cost-by-label query.

**Weekly check (Sundays):** fill in the Cost Log (§8) with month-to-date spend and the top service.

---

## 5. Storage rules

```
gs://<bucket>/
  raw/bts/year=YYYY/month=MM/       # as downloaded, never edited
  raw/noaa/year=YYYY/
  raw/sec/
  curated/flights/year=YYYY/        # Parquet, partitioned
  features/propagation/
  tmp/                              # auto-deleted
```

Lifecycle policy (`lifecycle.json`):

```json
{
  "rule": [
    { "action": { "type": "Delete" }, "condition": { "age": 7, "matchesPrefix": ["tmp/"] } },
    { "action": { "type": "Delete" }, "condition": { "numNewerVersions": 2 } }
  ]
}
```

```bash
gcloud storage buckets update gs://BUCKET --lifecycle-file=lifecycle.json
```

- Store Parquet, not CSV, past `raw/`.
- Don't download big datasets to your laptop and back. Moving data out of GCS to the internet costs money.

---

## 6. Compute rules

**Dataproc Serverless (default)**
```bash
gcloud dataproc batches submit pyspark jobs/build_features.py \
  --region=us-central1 \
  --properties=spark.dynamicAllocation.maxExecutors=10 \
  --labels=project=flightwise,owner=efrain,env=dev,stage=transform,ttl=2026-12-18
```

**Dataproc cluster (exception only)**
```bash
gcloud dataproc clusters create fw-dev \
  --region=us-central1 --single-node \
  --max-idle=30m --max-age=8h \
  --labels=project=flightwise,owner=efrain,env=dev,stage=adhoc,ttl=2026-12-18
```

**BigQuery**
```bash
bq query --use_legacy_sql=false --maximum_bytes_billed=10000000000 'SELECT ...'  # 10 GB cap
```

**Cloud Run**
```bash
gcloud run deploy flightwise-app --region=us-central1 \
  --min-instances=0 --max-instances=2 \
  --labels=project=flightwise,owner=efrain,env=demo,stage=serve,ttl=2026-12-18
```

---

## 7. Inventory and teardown

**What's running? (run before closing the laptop)**
```bash
gcloud compute instances list
gcloud dataproc clusters list --region=us-central1
gcloud dataproc batches list --region=us-central1 --filter="state=RUNNING"
gcloud run services list
gcloud storage ls --long --readable-sizes gs://BUCKET/**  | tail -1
bq ls
```

**End of session:** no clusters, no VMs, no running batches.

**End of project (by Dec 18, 2026):**
- [ ] Delete Dataproc clusters and Cloud Run services
- [ ] Delete BigQuery datasets not needed for grading
- [ ] Keep `curated/` only if Steve wants the artifacts; otherwise delete buckets
- [ ] Pause or delete the Atlas cluster
- [ ] Disable unused APIs
- [ ] Final Cost Log entry + email Steve the total

---

## 8. Logs

### Resource Register
Anything that isn't scale-to-zero goes here.

| Resource | Type | Why it exists | Idle guard | TTL | Status |
|---|---|---|---|---|---|
| `gs://BUCKET` | GCS bucket | Data lake | Lifecycle on `tmp/` | 2026-12-18 | active |

### Cost Log

| Week ending | MTD spend | Top service | Notes |
|---|---|---|---|
| 2026-11-29 | | | |
| 2026-12-06 | | | |
| 2026-12-13 | | | |

### Change Log
Raising the cap, adding a non-allowed service, or keeping something past its TTL.

| Date | Change | Reason | Approved by |
|---|---|---|---|
| | | | |
