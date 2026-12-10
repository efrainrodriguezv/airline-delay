"""Download one logo per airline (by IATA code) into demo/assets/logos/, once, for the demo app.

    python demo/fetch_logos.py

Source: Aviasales' public airline-logo CDN, keyed by IATA code (https://pics.avs.io/<w>/<h>/<CODE>.png).
Logos only label each carrier next to its own data; the trademarks belong to the airlines.
A missing or failed logo is fine: the app shows the IATA code as text instead.
"""
import sys
import urllib.request
from pathlib import Path

# Every carrier in carrier_profiles for 2015-2025 (the years the app offers).
CARRIERS = ["9E", "AA", "AS", "B6", "DL", "EV", "F9", "G4", "HA", "MQ", "NK", "OH", "OO", "QX",
            "UA", "US", "VX", "WN", "YV", "YX"]
URL = "https://pics.avs.io/240/80/{code}.png"
OUT = Path(__file__).resolve().parent / "assets" / "logos"


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    ok = 0
    for code in CARRIERS:
        try:
            req = urllib.request.Request(URL.format(code=code), headers={"User-Agent": "flightwise-demo"})
            with urllib.request.urlopen(req, timeout=15) as r:
                data = r.read()
            if len(data) < 500:          # tiny response = placeholder, keep the text fallback
                raise ValueError("placeholder image")
            (OUT / f"{code}.png").write_bytes(data)
            ok += 1
            print(f"{code}  ok ({len(data):,} bytes)")
        except Exception as e:
            print(f"{code}  skipped: {e}", file=sys.stderr)
    (OUT / "SOURCE.txt").write_text(
        "Airline logos downloaded by demo/fetch_logos.py from " + URL + "\n"
        "Used only to identify each carrier next to its data. Trademarks belong to their owners.\n")
    print(f"{ok}/{len(CARRIERS)} logos in {OUT}")


if __name__ == "__main__":
    main()
