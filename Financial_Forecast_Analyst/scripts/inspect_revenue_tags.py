"""Inspect revenue-like XBRL tags for tickers the standard tag list misses."""

import re
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.data.edgar_client import get_company_facts

PATTERN = re.compile(r"revenue|sales", re.IGNORECASE)
tickers = sys.argv[1:] or ["DG", "KR"]

for ticker in tickers:
    gaap = get_company_facts(ticker)["facts"]["us-gaap"]
    rows = []
    for tag, body in gaap.items():
        if not PATTERN.search(tag):
            continue
        usd = body.get("units", {}).get("USD", [])
        if len(usd) >= 20:
            ends = [item["end"] for item in usd]
            rows.append(
                {"tag": tag, "n_facts": len(usd), "first_end": min(ends), "last_end": max(ends)}
            )
    df = pd.DataFrame(rows).sort_values("n_facts", ascending=False).head(12)
    print(f"\n{ticker}: revenue or sales tags with 20+ facts")
    print(df.to_string(index=False))

print("\n--- WMT: structure of the latest 12 revenue facts ---")
tag = "RevenueFromContractWithCustomerExcludingAssessedTax"
wmt = pd.DataFrame(get_company_facts("WMT")["facts"]["us-gaap"][tag]["units"]["USD"])
wmt["days"] = (pd.to_datetime(wmt["end"]) - pd.to_datetime(wmt["start"])).dt.days
cols = ["start", "end", "days", "val", "form", "filed", "fp"]
print(wmt.sort_values("end").tail(12)[cols].to_string(index=False))