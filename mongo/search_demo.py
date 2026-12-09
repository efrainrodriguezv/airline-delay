"""Atlas Search over 10-K text: the queries the demo asks Claude, run directly.

    python mongo/search_demo.py                                   # the scripted demo queries
    python mongo/search_demo.py "air traffic control staffing" --carrier AA --year 2025
"""
import argparse
import os
import sys

from pymongo import MongoClient

DEMO = [
    ("air traffic control staffing delays", None),
    ("aircraft delivery delays Boeing", "WN"),
    ("irregular operations cost of delays and cancellations", "AA"),
]


def pipeline(query, carrier=None, year=None, limit=5):
    """$search on the filings_text index: fuzzy English text match on the passage (boosted on the section
    title), optional exact filters on carrier/year, with highlights for the snippet."""
    filters = []
    if carrier:
        filters.append({"equals": {"path": "carrier", "value": carrier}})
    if year:
        filters.append({"equals": {"path": "fiscal_year", "value": year}})
    return [
        {"$search": {
            "index": "filings_text",
            "compound": {
                "must": [{"text": {"query": query, "path": "text", "fuzzy": {"maxEdits": 1}}}],
                "should": [{"text": {"query": query, "path": "section_title", "score": {"boost": {"value": 2}}}}],
                "filter": filters,
            },
            "highlight": {"path": "text", "maxNumPassages": 2},
        }},
        {"$limit": limit},
        {"$project": {"_id": 1, "carrier": 1, "fiscal_year": 1, "section_title": 1, "url": 1,
                      "score": {"$meta": "searchScore"}, "highlights": {"$meta": "searchHighlights"}}},
    ]


def show(db, query, carrier=None, year=None):
    print(f"\n=== \"{query}\"" + (f"  carrier={carrier}" if carrier else "") + (f"  year={year}" if year else ""))
    rows = list(db.filings.aggregate(pipeline(query, carrier, year)))
    if not rows:
        print("  no hits (index still building? check Atlas UI > Search)")
    for r in rows:
        snippet = " … ".join("".join(t["value"] for t in h["texts"]) for h in r.get("highlights", []))
        print(f"  {r['score']:5.2f}  {r['_id']:<16} FY{r['fiscal_year']} {r['section_title']}")
        print(f"         {snippet[:300]}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("query", nargs="?")
    ap.add_argument("--carrier")
    ap.add_argument("--year", type=int)
    a = ap.parse_args()
    if not os.environ.get("MONGODB_URI"):
        sys.exit("Set MONGODB_URI first.")
    db = MongoClient(os.environ["MONGODB_URI"])[os.environ.get("MONGODB_DB", "flightwise")]
    for q, c in ([(a.query, a.carrier)] if a.query else DEMO):
        show(db, q, c, a.year)


if __name__ == "__main__":
    main()
