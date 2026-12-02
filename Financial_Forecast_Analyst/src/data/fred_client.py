"""FRED client: fetch macro series with a local raw-response cache."""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any

import pandas as pd
import requests
import yaml
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = PROJECT_ROOT / "data" / "raw"
CONFIG_PATH = PROJECT_ROOT / "config.yaml"
FRED_URL = "https://api.stlouisfed.org/fred/series/observations"

load_dotenv(PROJECT_ROOT / ".env")


def load_config(path: Path = CONFIG_PATH) -> dict[str, Any]:
    """Load config.yaml into a dictionary."""
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def _get_api_key() -> str:
    """Read the FRED key from the environment, failing clearly if missing."""
    key = os.getenv("FRED_API_KEY")
    if not key:
        raise RuntimeError("FRED_API_KEY not found. Check your .env file.")
    return key


def _cache_path(series_id: str, start_date: str) -> Path:
    """Path of the cached raw JSON for one series and start date."""
    return RAW_DIR / f"fred_{series_id}_{start_date}.json"


def _is_fresh(path: Path, max_age_days: float) -> bool:
    """True if the cache file exists and is younger than max_age_days."""
    if not path.exists():
        return False
    age_seconds = time.time() - path.stat().st_mtime
    return age_seconds < max_age_days * 86400


def _request_observations(series_id: str, start_date: str) -> dict[str, Any]:
    """Call the FRED API. Errors are redacted so the API key never leaks."""
    params = {
        "series_id": series_id,
        "api_key": _get_api_key(),
        "file_type": "json",
        "observation_start": start_date,
    }
    try:
        response = requests.get(FRED_URL, params=params, timeout=30)
        response.raise_for_status()
    except requests.HTTPError as exc:
        status = exc.response.status_code if exc.response is not None else "?"
        raise RuntimeError(
            f"FRED request failed for {series_id} (HTTP {status}). "
            "Check the series id and your FRED_API_KEY."
        ) from None
    except requests.RequestException as exc:
        raise RuntimeError(
            f"FRED request failed for {series_id}: {type(exc).__name__}"
        ) from None
    return response.json()


def fetch_series(
    series_id: str,
    start_date: str,
    use_cache: bool = True,
    max_age_days: float = 1.0,
) -> pd.Series:
    """Return one FRED series as a float Series indexed by observation date.

    The index is the period the value describes, NOT the date it was
    published. Publication lags are applied later in features.py.
    """
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    path = _cache_path(series_id, start_date)

    if use_cache and _is_fresh(path, max_age_days):
        with open(path, "r", encoding="utf-8") as f:
            payload = json.load(f)
    else:
        payload = _request_observations(series_id, start_date)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(payload, f)

    df = pd.DataFrame(payload["observations"])[["date", "value"]]
    df["date"] = pd.to_datetime(df["date"])
    # FRED marks missing values with "."; coerce turns them into NaN.
    df["value"] = pd.to_numeric(df["value"], errors="coerce")
    series = df.set_index("date")["value"].dropna().sort_index()
    series.name = series_id
    return series


def fetch_all_macro(config: dict[str, Any], use_cache: bool = True) -> pd.DataFrame:
    """Fetch every series in config['fred_series'] into one wide DataFrame.

    Columns use the friendly names from the config (for example 'cpi').
    """
    columns: dict[str, pd.Series] = {}
    for name, series_id in config["fred_series"].items():
        columns[name] = fetch_series(
            series_id, str(config["start_date"]), use_cache=use_cache
        )
    return pd.concat(columns, axis=1).sort_index()