"""
bls_api.py - Cost-of-Living Trend Analyzer
==========================================
Thin client for the U.S. Bureau of Labor Statistics (BLS) public Timeseries API,
used to pull Consumer Price Index (CPI-U) data for several metro areas and
spending categories.

API docs: https://www.bls.gov/developers/api_signature_v2.htm

- With a registration key (env var BLS_API_KEY) it uses the v2 endpoint
  (up to 50 series / 20 years per request).
- Without a key it falls back to the v1 endpoint (up to 25 series / 10 years,
  25 requests/day).

------------------------------------------------------------------------------
CPI-U series ID format:  CUUR{area}{item}
  CU   = Consumer Price Index, all Urban consumers
  U    = not seasonally adjusted
  R    = monthly
  area = geographic area code  (e.g. 0000 = U.S. city average, S12A = NY metro)
  item = item/category code    (e.g. SA0 = all items, SAH = housing)

⚠️  IMPORTANT: BLS revises its geographic-area sampling periodically and not every
metro publishes every category every month. The area/item codes below are the
commonly used ones, but you should VERIFY them (and availability) for your date
range using the BLS series-ID lookup before relying on the live numbers:
    https://www.bls.gov/cpi/    and    https://data.bls.gov/cgi-bin/surveymost?cu
The app's sample-data mode does not depend on any of this.
------------------------------------------------------------------------------
"""

from __future__ import annotations

import os
from typing import Iterable

import pandas as pd
import requests

V2_URL = "https://api.bls.gov/publicAPI/v2/timeseries/data/"
V1_URL = "https://api.bls.gov/publicAPI/v1/timeseries/data/"

# Display name -> CPI area code.
REGIONS: dict[str, str] = {
    "U.S. city average": "0000",
    "New York metro": "S12A",
    "Los Angeles metro": "S49A",
    "Chicago metro": "S23A",
    "Philadelphia metro": "S12B",
    "Boston metro": "S11A",
    "Washington DC metro": "S35A",
    "Atlanta metro": "S35C",
    "Dallas metro": "S37A",
    "San Francisco metro": "S49B",
}

# Display name -> CPI item code.
CATEGORIES: dict[str, str] = {
    "All items": "SA0",
    "Housing": "SAH",
    "Food": "SAF1",
    "Transportation": "SAT",
}

_PERIOD_TO_MONTH = {f"M{m:02d}": m for m in range(1, 13)}  # M13 = annual avg (skipped)


def series_id(area_code: str, item_code: str) -> str:
    return f"CUUR{area_code}{item_code}"


def build_series_catalog(regions: Iterable[str], categories: Iterable[str]) -> dict[str, tuple[str, str]]:
    """Map each series id -> (region_display, category_display) for the chosen selections."""
    catalog: dict[str, tuple[str, str]] = {}
    for r in regions:
        for c in categories:
            if r in REGIONS and c in CATEGORIES:
                catalog[series_id(REGIONS[r], CATEGORIES[c])] = (r, c)
    return catalog


def _chunk(seq: list, size: int):
    for i in range(0, len(seq), size):
        yield seq[i:i + size]


def fetch_cpi(regions: Iterable[str], categories: Iterable[str],
              start_year: int, end_year: int, timeout: int = 60) -> pd.DataFrame:
    """Fetch monthly CPI values for the chosen regions x categories.

    Returns a tidy dataframe: region, category, year, month, date, cpi.
    Series that BLS doesn't publish are simply absent from the result.
    """
    catalog = build_series_catalog(regions, categories)
    if not catalog:
        return pd.DataFrame(columns=["region", "category", "year", "month", "date", "cpi"])

    api_key = os.environ.get("BLS_API_KEY")
    url = V2_URL if api_key else V1_URL
    max_series = 50 if api_key else 25

    rows: list[dict] = []
    for batch in _chunk(list(catalog.keys()), max_series):
        payload = {
            "seriesid": batch,
            "startyear": str(start_year),
            "endyear": str(end_year),
        }
        if api_key:
            payload["registrationkey"] = api_key
        resp = requests.post(url, json=payload, timeout=timeout)
        resp.raise_for_status()
        body = resp.json()
        if body.get("status") != "REQUEST_SUCCEEDED":
            msgs = "; ".join(body.get("message", []) or ["unknown BLS API error"])
            raise RuntimeError(f"BLS API error: {msgs}")
        for series in body.get("Results", {}).get("series", []):
            sid = series.get("seriesID", "")
            region, category = catalog.get(sid, ("Unknown", "Unknown"))
            for point in series.get("data", []):
                period = point.get("period", "")
                if period not in _PERIOD_TO_MONTH:  # skip annual avg (M13) etc.
                    continue
                try:
                    value = float(point["value"])
                except (KeyError, ValueError):
                    continue
                year = int(point["year"])
                month = _PERIOD_TO_MONTH[period]
                rows.append({
                    "region": region, "category": category,
                    "year": year, "month": month,
                    "date": pd.Timestamp(year=year, month=month, day=1),
                    "cpi": value,
                })
    df = pd.DataFrame(rows)
    if not df.empty:
        df = df.sort_values(["region", "category", "date"]).reset_index(drop=True)
    return df
