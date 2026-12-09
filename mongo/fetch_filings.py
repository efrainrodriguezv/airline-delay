"""Pull recent 10-K text for U.S. carriers from SEC EDGAR -> data/serving/filings.jsonl.

    export SEC_USER_AGENT='FlightWise class project your.email@school.edu'   # SEC requires a contact
    python mongo/fetch_filings.py                 # last 3 10-Ks per carrier
    python mongo/fetch_filings.py --years 1 --carriers AA DL

One document per ~2,000-character chunk of Item 1 (Business), 1A (Risk Factors), 2 (Properties)
and 7 (MD&A), so Atlas Search returns a passage, not a 300-page filing. `carrier` uses the BTS
Reporting_Airline code, so filings join to carrier_profiles / hub_amplification on `carrier`.
Raw HTML is cached in data/edgar_cache/ (gitignored), so reruns don't hit EDGAR again.
Stays under the SEC fair-access limit (10 requests/s).
"""
import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "serving" / "filings.jsonl"
CACHE = ROOT / "data" / "edgar_cache"

# BTS code -> (SEC CIK, ticker). Hawaiian (acquired by Alaska Sep 2024) and Spirit file until they stop.
CARRIERS = {
    "AA": (6201, "AAL"), "DL": (27904, "DAL"), "UA": (100517, "UAL"), "WN": (92380, "LUV"),
    "AS": (766421, "ALK"), "B6": (1158463, "JBLU"), "F9": (1670076, "ULCC"), "G4": (1362468, "ALGT"),
    "NK": (1498710, "SAVE"), "HA": (1172222, "HA"), "OO": (793733, "SKYW"),
}

# Section heading patterns and which headings end each section.
ITEM = r"item[\s\xa0]*{num}[\s\xa0]*[\.\:\-–—]?[\s\xa0]*"
HEADINGS = {
    "1":  ITEM.format(num="1") + r"business\b",
    "1A": ITEM.format(num="1a") + r"risk[\s\xa0]+factors",
    "1B": ITEM.format(num="1b") + r"unresolved",
    "1C": ITEM.format(num="1c") + r"cybersecurity",
    "2":  ITEM.format(num="2") + r"properties",
    "3":  ITEM.format(num="3") + r"legal[\s\xa0]+proceedings",
    "7":  ITEM.format(num="7") + r"management[’'`s\s\xa0]+discussion",
    "7A": ITEM.format(num="7a") + r"quantitative",
    "8":  ITEM.format(num="8") + r"financial[\s\xa0]+statements",
}
SECTIONS = {  # section -> (title, headings that can end it)
    "1":  ("Business", ["1A", "1B", "1C", "2"]),
    "1A": ("Risk Factors", ["1B", "1C", "2"]),
    "2":  ("Properties", ["3"]),
    "7":  ("Management's Discussion and Analysis", ["7A", "8"]),
}
CHUNK = 2000      # target characters per chunk
MIN_SECTION = 1500


class Edgar:
    def __init__(self, user_agent):
        self.s = requests.Session()
        self.s.headers.update({"User-Agent": user_agent, "Accept-Encoding": "gzip, deflate"})
        self.last = 0.0

    def get(self, url, cache_name=None):
        if cache_name and (CACHE / cache_name).exists():
            return (CACHE / cache_name).read_text(errors="replace")
        for attempt in range(4):
            wait = 0.15 - (time.time() - self.last)
            if wait > 0:
                time.sleep(wait)
            self.last = time.time()
            r = self.s.get(url, timeout=60)
            if r.status_code == 200:
                if cache_name:
                    CACHE.mkdir(parents=True, exist_ok=True)
                    (CACHE / cache_name).write_text(r.text)
                return r.text
            if r.status_code in (403, 429, 503):
                time.sleep(2 ** attempt)
                continue
            r.raise_for_status()
        sys.exit(f"EDGAR kept refusing {url} (status {r.status_code}). Is SEC_USER_AGENT set to a real contact?")


def html_to_text(html):
    soup = BeautifulSoup(html, "lxml")
    for tag in soup(["script", "style", "ix:header", "head"]):
        tag.decompose()
    for tag in soup.find_all(style=re.compile(r"display:\s*none", re.I)):
        tag.decompose()
    # Newline after block elements only: inline spans (bold words) stay inside their paragraph.
    for tag in soup.find_all(["p", "div", "br", "tr", "li", "h1", "h2", "h3", "h4", "h5", "h6", "table"]):
        tag.append("\n")
    for tag in soup.find_all(["td", "th"]):
        tag.append(" ")
    text = soup.get_text("").replace("\xa0", " ")
    lines = []
    for line in text.splitlines():
        line = re.sub(r"[ \t]+", " ", line).strip()
        if re.fullmatch(r"(table of contents|\d{1,3}|page \d+|[ivx]{1,5})", line, re.I):
            continue                      # page numbers and running headers
        lines.append(line)
    text = "\n".join(lines)
    return re.sub(r"\n{3,}", "\n\n", text)


def find_section(text, sec):
    """Longest span from a heading of `sec` to the next ending heading: skips the table of contents
    and in-text cross-references, which give short spans."""
    _, enders = SECTIONS[sec]
    end_re = re.compile("|".join(HEADINGS[e] for e in enders), re.I)
    best = ""
    for anchored in (True, False):
        start_re = re.compile((r"(?m)^[ \t]*" if anchored else "") + HEADINGS[sec], re.I)
        for m in start_re.finditer(text):
            e = end_re.search(text, m.end())
            if e and e.start() - m.start() > len(best):
                best = text[m.end():e.start()]
        if len(best) >= MIN_SECTION:
            break
    return best.strip()


def chunks(section_text):
    """Split on paragraphs, then pack paragraphs into ~CHUNK-character passages."""
    paras = [p.strip() for p in section_text.splitlines() if p.strip()]   # one line per block element
    pieces = []
    for p in paras:
        if len(p) <= CHUNK * 2:
            pieces.append(p)
        else:                              # very long paragraph: split on sentences
            buf = ""
            for s in re.split(r"(?<=[.;])\s+", p):
                if len(buf) + len(s) > CHUNK and buf:
                    pieces.append(buf); buf = ""
                buf = f"{buf} {s}".strip()
            if buf:
                pieces.append(buf)
    out, buf = [], ""
    for p in pieces:
        if len(buf) + len(p) > CHUNK and buf:
            out.append(buf); buf = ""
        buf = f"{buf}\n\n{p}".strip()
    if buf:
        out.append(buf)
    return [c for c in out if len(c) > 80]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--years", type=int, default=3, help="most recent N annual reports per carrier")
    ap.add_argument("--carriers", nargs="*", default=list(CARRIERS))
    args = ap.parse_args()
    ua = os.environ.get("SEC_USER_AGENT")
    if not ua or "@" not in ua:
        sys.exit("Set SEC_USER_AGENT to 'project-name your.email@example.edu' (SEC requires a contact email).")
    ed = Edgar(ua)

    docs = []
    for code in args.carriers:
        cik, ticker = CARRIERS[code]
        sub = json.loads(ed.get(f"https://data.sec.gov/submissions/CIK{cik:010d}.json"))
        company = sub["name"]
        rec = sub["filings"]["recent"]
        tenks = [i for i, f in enumerate(rec["form"]) if f == "10-K"][: args.years]
        if not tenks:
            print(f"{code} {company}: no 10-K in recent filings"); continue
        for i in tenks:
            acc = rec["accessionNumber"][i]
            primary = rec["primaryDocument"][i]
            url = f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc.replace('-', '')}/{primary}"
            text = html_to_text(ed.get(url, cache_name=f"{ticker}_{acc}.htm"))
            fy = int((rec["reportDate"][i] or rec["filingDate"][i])[:4])
            found = []
            for sec, (title, _) in SECTIONS.items():
                body = find_section(text, sec)
                if len(body) < MIN_SECTION:
                    continue
                parts = chunks(body)
                found.append(f"{sec}:{len(parts)}")
                for n, part in enumerate(parts, 1):
                    docs.append({
                        "_id": f"{code}-{fy}-{sec}-{n:03d}", "carrier": code, "ticker": ticker, "company": company,
                        "cik": cik, "form": "10-K", "fiscal_year": fy, "filing_date": rec["filingDate"][i],
                        "accession": acc, "section": sec, "section_title": title,
                        "chunk": n, "chunks_in_section": len(parts), "text": part, "url": url,
                    })
            print(f"{code} {ticker} FY{fy} ({rec['filingDate'][i]}): {len(text)/1e3:,.0f}K chars; chunks by item {', '.join(found) or 'NONE FOUND'}")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT, "w") as f:
        for d in docs:
            f.write(json.dumps(d) + "\n")
    print(f"{OUT.relative_to(ROOT)}: {len(docs):,} docs, {OUT.stat().st_size/1e6:,.1f} MB")


if __name__ == "__main__":
    main()
