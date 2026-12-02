"""Smoke test for the FRED client. Run from the project folder."""

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.data.fred_client import RAW_DIR, fetch_all_macro, fetch_series, load_config

config = load_config()

print("--- Single series: UNRATE ---")
unrate = fetch_series("UNRATE", str(config["start_date"]))
print(unrate.head(3))
print(unrate.tail(3))
print("rows:", len(unrate), "| dtype:", unrate.dtype)

print("\n--- All macro series ---")
start = time.time()
macro = fetch_all_macro(config)
print(f"fetched in {time.time() - start:.2f}s (cache hit expected to be fast)")
print("shape:", macro.shape)
print("columns:", list(macro.columns))
print(macro.tail(3))
print("\nNaN count per column:")
print(macro.isna().sum())

print("\n--- Cache files ---")
for p in sorted(RAW_DIR.glob("fred_*.json")):
    print(p.name)