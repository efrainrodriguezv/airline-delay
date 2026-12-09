"""Ask it twice #2: one carrier-year's propagated delay cost, computed three ways in MongoDB,
compared with the DuckDB number printed by notebooks/02_cost_mapper.ipynb.

    python verification/ask_it_twice_cost_mql.py                          # AA 2025
    python verification/ask_it_twice_cost_mql.py --carrier DL --year 2024 --expect 401234567.89

  A. MQL $group over hub_amplification (one doc per carrier x hub): sum of propagated_cost_usd.base
  B. MQL lookup of carrier_profiles: the stored carrier-year total
  C. MQL recompute in carrier_profiles: late_aircraft_min x cost_per_min_usd.base
  D. DuckDB (cost mapper notebook): AA 2025 = 827,294,388.30 USD
Hub docs are rounded to 4 decimals on export, so the check allows half a cent of drift.
"""
import argparse
import os
import sys

from pymongo import MongoClient

DUCKDB_AA_2025 = 827_294_388.30
TOL = 0.005


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--carrier", default="AA")
    ap.add_argument("--year", type=int, default=2025)
    ap.add_argument("--expect", type=float, help="DuckDB value for this carrier-year (default: the AA 2025 number)")
    a = ap.parse_args()
    expect = a.expect if a.expect is not None else (DUCKDB_AA_2025 if (a.carrier, a.year) == ("AA", 2025) else None)
    if not os.environ.get("MONGODB_URI"):
        sys.exit("Set MONGODB_URI first.")
    db = MongoClient(os.environ["MONGODB_URI"])[os.environ.get("MONGODB_DB", "flightwise")]

    hubs = list(db.hub_amplification.aggregate([
        {"$match": {"carrier": a.carrier, "year": a.year}},
        {"$group": {"_id": {"carrier": "$carrier", "year": "$year"},
                    "hubs": {"$sum": 1},
                    "late_aircraft_min": {"$sum": "$late_aircraft_min"},
                    "cost_base_usd": {"$sum": "$propagated_cost_usd.base"}}},
    ]))
    prof = list(db.carrier_profiles.aggregate([
        {"$match": {"carrier": a.carrier, "year": a.year}},
        {"$project": {"_id": 1, "late_aircraft_min": 1, "stored": "$propagated_cost_usd.base",
                      "recomputed": {"$multiply": ["$late_aircraft_min", "$cost_per_min_usd.base"]}}},
    ]))
    if not hubs or not prof:
        sys.exit(f"No documents for {a.carrier} {a.year}; is the database loaded?")
    h, p = hubs[0], prof[0]
    rows = [("A  MQL sum over hub_amplification", h["cost_base_usd"], f"{h['hubs']} hubs"),
            ("B  MQL carrier_profiles stored", p["stored"], ""),
            ("C  MQL late_aircraft_min x $/min", p["recomputed"], f"{p['late_aircraft_min']:,.0f} min")]
    if expect is not None:
        rows.append(("D  DuckDB (cost mapper notebook)", expect, ""))
    print(f"Propagated delay cost, {a.carrier} {a.year}, base scenario (2025 USD)")
    for name, v, note in rows:
        print(f"  {name:<36} {v:>20,.2f}  {note}")
    spread = max(v for _, v, _ in rows) - min(v for _, v, _ in rows)
    ok = spread <= TOL
    print(f"  max difference {spread:,.4f} USD -> {'MATCH' if ok else 'MISMATCH'}")
    if h["late_aircraft_min"] != p["late_aircraft_min"]:
        print(f"  note: minutes differ (hubs {h['late_aircraft_min']:,} vs profile {p['late_aircraft_min']:,})")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
