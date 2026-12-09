# MongoDB Atlas serving layer

Database `flightwise` on the M0 Atlas cluster (GCP us-central1). Credentials only in env vars.

| Collection | One doc per | Built by |
|---|---|---|
| `carrier_profiles` | carrier × year (2003–2025), embedded top 5 hubs | `notebooks/02_cost_mapper.ipynb` |
| `hub_amplification` | carrier × origin hub × year (2015–2025) | `notebooks/02_cost_mapper.ipynb` |
| `fact_financial` | cost scenario (low / base / high $/min, A4A 2025) | `notebooks/02_cost_mapper.ipynb` |
| `filings` | ~2,000-char passage of a 10-K (Items 1, 1A, 2, 7), 11 carriers × 3 years | `mongo/fetch_filings.py` (SEC EDGAR) |

Atlas Search index `filings_text` on `filings` (definition: `search_index_filings.json`): English analyzer on `text` and `section_title`, token filters on `carrier`, `section`, `form`, number on `fiscal_year`.

```bash
pip install -r mongo/requirements.txt
export MONGODB_URI='mongodb+srv://...'           # Atlas > Connect > Drivers
export SEC_USER_AGENT='FlightWise class project you@school.edu'
python mongo/fetch_filings.py                     # -> data/serving/filings.jsonl
python mongo/load_serving.py                      # all data/serving/*.jsonl + search index
python mongo/search_demo.py                       # Atlas Search queries
python verification/ask_it_twice_cost_mql.py      # AA 2025 cost: MQL x3 vs DuckDB
```
