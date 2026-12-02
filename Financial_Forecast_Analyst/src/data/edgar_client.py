"""EDGAR client: company facts, filing lists, and filing text, with caching."""

from __future__ import annotations

import html
import json
import logging
import os
import re
import time
from pathlib import Path
from typing import Any

import pandas as pd
import requests
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = PROJECT_ROOT / "data" / "raw"
FILINGS_DIR = RAW_DIR / "filings"

load_dotenv(PROJECT_ROOT / ".env")
logger = logging.getLogger(__name__)

TICKER_MAP_URL = "https://www.sec.gov/files/company_tickers.json"
FACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json"
SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik}.json"
SUBMISSIONS_PAGE_URL = "https://data.sec.gov/submissions/{name}"
ARCHIVES_URL = "https://www.sec.gov/Archives/edgar/data/{cik_int}/{acc}/{doc}"

# Revenue tags vary by company and by year. Order is only a display order here.
REVENUE_TAGS = [
    "Revenues",
    "RevenueFromContractWithCustomerExcludingAssessedTax",
    "RevenueFromContractWithCustomerIncludingAssessedTax",
    "SalesRevenueNet",
    "SalesRevenueGoodsNet",
]

MIN_INTERVAL_SECONDS = 0.15  # about 6.7 requests per second, under SEC's 10
_last_request_time = 0.0


def _user_agent() -> str:
    """Read the SEC-required User-Agent from the environment."""
    agent = os.getenv("EDGAR_USER_AGENT")
    if not agent:
        raise RuntimeError("EDGAR_USER_AGENT not found. Check your .env file.")
    return agent


def _get(url: str, retries: int = 3) -> requests.Response:
    """GET a URL with the SEC User-Agent, rate limiting, and simple retries."""
    global _last_request_time
    headers = {"User-Agent": _user_agent()}
    for attempt in range(1, retries + 1):
        wait = MIN_INTERVAL_SECONDS - (time.time() - _last_request_time)
        if wait > 0:
            time.sleep(wait)
        _last_request_time = time.time()
        try:
            response = requests.get(url, headers=headers, timeout=60)
        except requests.RequestException as exc:
            if attempt == retries:
                raise RuntimeError(f"EDGAR request failed: {type(exc).__name__}") from None
            time.sleep(2 * attempt)
            continue
        if response.status_code in (429, 500, 502, 503, 504) and attempt < retries:
            time.sleep(2 * attempt)
            continue
        if response.status_code != 200:
            raise RuntimeError(f"EDGAR returned HTTP {response.status_code} for {url}")
        return response
    raise RuntimeError(f"EDGAR request failed after {retries} attempts: {url}")


def _is_fresh(path: Path, max_age_days: float) -> bool:
    """True if the cache file exists and is younger than max_age_days."""
    return path.exists() and (time.time() - path.stat().st_mtime) < max_age_days * 86400


def _get_json_cached(url: str, path: Path, max_age_days: float = 1.0) -> Any:
    """Return parsed JSON from cache if fresh, otherwise download and cache it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if _is_fresh(path, max_age_days):
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    payload = _get(url).json()
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f)
    return payload


def get_cik(ticker: str) -> str:
    """Map a ticker to its 10-digit, zero-padded CIK string."""
    mapping = _get_json_cached(
        TICKER_MAP_URL, RAW_DIR / "edgar_company_tickers.json", max_age_days=7
    )
    for entry in mapping.values():
        if entry["ticker"].upper() == ticker.upper():
            return str(entry["cik_str"]).zfill(10)
    raise ValueError(f"Ticker {ticker} not found in the SEC ticker map")


def get_company_facts(ticker: str, max_age_days: float = 1.0) -> dict[str, Any]:
    """Return the full XBRL company facts JSON for one ticker."""
    cik = get_cik(ticker)
    path = RAW_DIR / f"edgar_facts_{ticker.upper()}.json"
    return _get_json_cached(FACTS_URL.format(cik=cik), path, max_age_days)


def available_revenue_tags(facts: dict[str, Any]) -> pd.DataFrame:
    """Summarize which revenue tags a company reports and over what dates.

    Companies often switch tags over time, so more than one row is normal.
    """
    gaap = facts.get("facts", {}).get("us-gaap", {})
    rows = []
    for tag in REVENUE_TAGS:
        usd = gaap.get(tag, {}).get("units", {}).get("USD", [])
        if usd:
            ends = [item["end"] for item in usd]
            rows.append(
                {"tag": tag, "n_facts": len(usd), "first_end": min(ends), "last_end": max(ends)}
            )
    return pd.DataFrame(rows, columns=["tag", "n_facts", "first_end", "last_end"])


def list_filings(
    ticker: str, form_type: str = "10-K", max_age_days: float = 1.0
) -> pd.DataFrame:
    """List filings of one form type, newest first, with their document URLs.

    Includes older submission pages, because the 'recent' block alone can miss
    years of 10-K and 10-Q filings for companies that file many Form 4s.
    """
    cik = get_cik(ticker)
    base = _get_json_cached(
        SUBMISSIONS_URL.format(cik=cik),
        RAW_DIR / f"edgar_submissions_{ticker.upper()}.json",
        max_age_days,
    )
    blocks = [base["filings"]["recent"]]
    for page in base["filings"].get("files", []):
        name = page["name"]
        blocks.append(
            _get_json_cached(
                SUBMISSIONS_PAGE_URL.format(name=name),
                RAW_DIR / f"edgar_{ticker.upper()}_{name}",
                max_age_days,
            )
        )

    frames = [
        pd.DataFrame(
            {
                "form": b["form"],
                "filing_date": b["filingDate"],
                "report_date": b["reportDate"],
                "accession_number": b["accessionNumber"],
                "primary_document": b["primaryDocument"],
            }
        )
        for b in blocks
    ]
    df = pd.concat(frames, ignore_index=True)
    df = df[df["form"] == form_type].copy()
    df["filing_date"] = pd.to_datetime(df["filing_date"])
    df["report_date"] = pd.to_datetime(df["report_date"], errors="coerce")
    df["url"] = [
        ARCHIVES_URL.format(
            cik_int=int(cik), acc=acc.replace("-", ""), doc=doc
        )
        for acc, doc in zip(df["accession_number"], df["primary_document"])
    ]
    return df.sort_values("filing_date", ascending=False).reset_index(drop=True)


def _html_to_text(raw_html: str) -> str:
    """Strip an HTML filing down to readable plain text."""
    text = re.sub(r"(?is)<ix:header>.*?</ix:header>", " ", raw_html)  # hidden XBRL block
    text = re.sub(r"(?is)<(script|style).*?</\1>", " ", text)
    text = re.sub(r"(?i)</(p|div|tr|li|h[1-6])>|<br\s*/?>", "\n", text)
    text = re.sub(r"(?s)<[^>]+>", " ", text)
    text = html.unescape(text).replace("\xa0", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n\n", text)
    return text.strip()


def download_filing_text(url: str) -> str:
    """Download one filing document (cached as raw HTML) and return plain text."""
    FILINGS_DIR.mkdir(parents=True, exist_ok=True)
    parts = url.rstrip("/").split("/")
    cache_file = FILINGS_DIR / f"{parts[-3]}_{parts[-2]}_{parts[-1]}.html"
    if cache_file.exists():
        raw_html = cache_file.read_text(encoding="utf-8")
    else:
        raw_html = _get(url).content.decode("utf-8", errors="replace")
        cache_file.write_text(raw_html, encoding="utf-8")
    return _html_to_text(raw_html)