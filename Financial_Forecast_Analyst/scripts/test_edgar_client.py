"""Smoke test for the EDGAR client. Run from the project folder."""

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.data.edgar_client import (
    available_revenue_tags,
    download_filing_text,
    get_cik,
    get_company_facts,
    list_filings,
)
from src.data.fred_client import load_config

config = load_config()

print("--- CIK lookup ---")
print("WMT ->", get_cik("WMT"))

print("\n--- Revenue tags per ticker ---")
start = time.time()
for ticker in config["tickers"]:
    facts = get_company_facts(ticker)
    print(f"\n{ticker}")
    print(available_revenue_tags(facts).to_string(index=False))
print(f"\nfacts for all tickers took {time.time() - start:.1f}s")

print("\n--- Filings: WMT ---")
tenk = list_filings("WMT", "10-K")
tenq = list_filings("WMT", "10-Q")
print("10-K count:", len(tenk), "| 10-Q count:", len(tenq))
print(tenk[["form", "filing_date", "report_date", "accession_number"]].head(3))
print("oldest 10-Q filed:", tenq["filing_date"].min().date())

print("\n--- Download latest WMT 10-Q ---")
text = download_filing_text(tenq.loc[0, "url"])
print("characters:", len(text))
print("contains 'Net sales':", "Net sales" in text)
print(text[:300].replace("\n", " "))