"""Load the serving JSONL files into MongoDB Atlas and create the Atlas Search index.

    export MONGODB_URI='mongodb+srv://<user>:<password>@<cluster>/'   # never commit this
    python mongo/load_serving.py                      # all files in data/serving/
    python mongo/load_serving.py --only filings       # one collection

Each data/serving/<name>.jsonl becomes collection <name> in database $MONGODB_DB (default
"flightwise"). A load replaces the collection's documents (idempotent: rerun after the notebook
reruns). Secondary indexes and the Atlas Search index on `filings` are created if missing.
"""
import argparse
import json
import os
import sys
import time
from pathlib import Path

from pymongo import ASCENDING, DESCENDING, MongoClient, ReplaceOne
from pymongo.operations import SearchIndexModel

ROOT = Path(__file__).resolve().parents[1]
SERVING = ROOT / "data" / "serving"
SEARCH_DEF = Path(__file__).with_name("search_index_filings.json")
SEARCH_NAME = "filings_text"
BATCH = 1000

# Secondary indexes per collection: the access patterns Claude uses over MCP.
INDEXES = {
    "carrier_profiles": [[("carrier", ASCENDING), ("year", ASCENDING)], [("year", ASCENDING), ("propagated_cost_usd.base", DESCENDING)]],
    "hub_amplification": [[("carrier", ASCENDING), ("year", ASCENDING)], [("hub", ASCENDING), ("year", ASCENDING)],
                          [("year", ASCENDING), ("pass_through_pct", DESCENDING)]],
    "filings": [[("carrier", ASCENDING), ("fiscal_year", DESCENDING)]],
}


def read_jsonl(path):
    with open(path) as f:
        for n, line in enumerate(f, 1):
            line = line.strip()
            if line:
                try:
                    yield json.loads(line)
                except json.JSONDecodeError as e:
                    sys.exit(f"{path.name} line {n}: {e}")


def load(db, path):
    name = path.stem
    coll = db[name]
    t0 = time.time()
    ids, ops, n = set(), [], 0
    for doc in read_jsonl(path):
        ids.add(doc["_id"])
        ops.append(ReplaceOne({"_id": doc["_id"]}, doc, upsert=True))
        if len(ops) == BATCH:
            coll.bulk_write(ops, ordered=False); n += len(ops); ops = []
    if ops:
        coll.bulk_write(ops, ordered=False); n += len(ops)
    # Drop documents that are no longer in the file (e.g. after a notebook change).
    stale = coll.delete_many({"_id": {"$nin": list(ids)}}).deleted_count if len(ids) < 200_000 else 0
    for keys in INDEXES.get(name, []):
        coll.create_index(keys)
    count = coll.count_documents({})
    print(f"{name:<18} {n:>7,} upserted, {stale:,} stale removed, {count:,} in collection ({time.time() - t0:,.1f}s)")
    if count != len(ids):
        sys.exit(f"{name}: collection has {count:,} docs but file has {len(ids):,} unique _id")


def ensure_search_index(db):
    coll = db["filings"]
    definition = json.loads(SEARCH_DEF.read_text())
    existing = {ix["name"]: ix for ix in coll.list_search_indexes()}
    if SEARCH_NAME in existing:
        coll.update_search_index(SEARCH_NAME, definition)
        print(f"Atlas Search index '{SEARCH_NAME}' updated")
    else:
        coll.create_search_index(SearchIndexModel(definition=definition, name=SEARCH_NAME, type="search"))
        print(f"Atlas Search index '{SEARCH_NAME}' created")
    # Building takes about a minute on M0; wait so the next step can query it.
    for _ in range(60):
        ix = next((i for i in coll.list_search_indexes(SEARCH_NAME)), None)
        if ix and ix.get("queryable"):
            print(f"  status {ix.get('status')}, queryable")
            return
        time.sleep(5)
    print("  still building; check Atlas UI > Search, then run mongo/search_demo.py")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="*", help="collection names to load (default: every .jsonl in data/serving)")
    ap.add_argument("--no-search-index", action="store_true")
    args = ap.parse_args()

    uri = os.environ.get("MONGODB_URI")
    if not uri:
        sys.exit("Set MONGODB_URI first (export MONGODB_URI='mongodb+srv://...'); never put it in a file in the repo.")
    files = sorted(SERVING.glob("*.jsonl"))
    if args.only:
        files = [f for f in files if f.stem in args.only]
    if not files:
        sys.exit(f"No JSONL files in {SERVING}")

    client = MongoClient(uri, appname="flightwise-loader", serverSelectionTimeoutMS=15000)
    client.admin.command("ping")
    db = client[os.environ.get("MONGODB_DB", "flightwise")]
    print(f"Connected; database '{db.name}'")
    for path in files:
        load(db, path)
    if not args.no_search_index and "filings" in db.list_collection_names():
        ensure_search_index(db)


if __name__ == "__main__":
    main()
