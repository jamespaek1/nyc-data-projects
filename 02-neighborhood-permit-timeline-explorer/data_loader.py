"""
data_loader.py - Neighborhood Permit Timeline Explorer
======================================================

Computes how long NYC building permits take to be approved (issuance date minus
filing date) and makes the result legible per neighborhood.

Two data sources, chosen at runtime:

1. LIVE  - NYC OpenData "DOB Permit Issuance" via the Socrata JSON API
           (dataset id ipu4-2q9a). No key needed for modest volumes; set a
           Socrata app token in the SODA_APP_TOKEN env var for higher limits.
           Approval duration = issuance_date - filing_date.

2. SAMPLE - a deterministic synthetic dataset shaped like the cleaned output, so
            the app runs with zero setup / no internet.

"Neighborhood" is derived from the permit's Community District (the unit NYC uses
for local governance), with a curated map to recognizable neighborhood names.
"""

from __future__ import annotations

import os

import numpy as np
import pandas as pd
import requests

SOCRATA_URL = "https://data.cityofnewyork.us/resource/ipu4-2q9a.json"
MAX_APPROVAL_DAYS = 1825  # 5 years; anything longer is treated as bad data

# DOB permit_type codes -> friendly labels (applied to live data).
PERMIT_TYPE_LABELS = {
    "EW": "Equipment Work", "PL": "Plumbing", "AL": "Alteration",
    "NB": "New Building", "DM": "Demolition & Removal", "SG": "Sign",
    "BL": "Boiler", "FO": "Foundation/Earthwork", "FP": "Fire Suppression",
    "EA": "Earthwork", "CC": "Curb Cut", "FN": "Fence", "FB": "Fuel Burning",
    "FS": "Fuel Storage", "SD": "Standpipe", "SP": "Sprinkler", "OT": "Other",
}

# Community District code (borough digit + district) -> neighborhood name.
# Partial but covers the most recognizable districts; unmapped codes fall back
# to "<Borough> CD <n>".
NEIGHBORHOODS = {
    # Manhattan (1xx)
    "101": "Financial District / Tribeca", "102": "Greenwich Village / SoHo",
    "103": "Lower East Side / Chinatown", "104": "Chelsea / Hell's Kitchen",
    "105": "Midtown", "106": "Murray Hill / Gramercy", "107": "Upper West Side",
    "108": "Upper East Side", "109": "Morningside / Hamilton Heights",
    "110": "Central Harlem", "111": "East Harlem", "112": "Washington Heights / Inwood",
    # Bronx (2xx)
    "201": "Mott Haven / Melrose", "203": "Morrisania / Crotona",
    "204": "Highbridge / Concourse", "207": "Bedford Park / Fordham",
    "210": "Throgs Neck / Co-op City", "212": "Williamsbridge / Wakefield",
    # Brooklyn (3xx)
    "301": "Williamsburg / Greenpoint", "302": "Brooklyn Heights / Fort Greene",
    "303": "Bedford-Stuyvesant", "304": "Bushwick", "306": "Park Slope / Carroll Gardens",
    "307": "Sunset Park", "308": "Crown Heights North", "310": "Bay Ridge / Dyker Heights",
    "311": "Bensonhurst", "313": "Coney Island / Brighton Beach", "314": "Flatbush / Midwood",
    # Queens (4xx)
    "401": "Astoria / Long Island City", "402": "Sunnyside / Woodside",
    "403": "Jackson Heights", "404": "Elmhurst / Corona", "407": "Flushing / Whitestone",
    "408": "Fresh Meadows / Briarwood", "412": "Jamaica / Hollis",
    "413": "Queens Village / Bellerose", "414": "Rockaway / Broad Channel",
    # Staten Island (5xx)
    "501": "St. George / Stapleton", "502": "New Springville", "503": "Tottenville / Great Kills",
}
_BOROUGH_BY_DIGIT = {"1": "Manhattan", "2": "Bronx", "3": "Brooklyn", "4": "Queens", "5": "Staten Island"}

SAMPLE_PERMIT_TYPES = {
    # label: (median approval days, sigma) -- New Buildings take longest.
    "New Building": (140, 0.55), "Alteration": (60, 0.6), "Demolition & Removal": (45, 0.5),
    "Plumbing": (18, 0.5), "Equipment Work": (14, 0.5), "Sign": (22, 0.45),
    "Boiler": (12, 0.4), "Sprinkler": (30, 0.5),
}
_BOROUGH_SPEED = {"Manhattan": 1.30, "Brooklyn": 1.10, "Queens": 1.00, "Bronx": 0.95, "Staten Island": 0.90}


# ----------------------------------------------------------------------------
# Helpers
# ----------------------------------------------------------------------------

def neighborhood_label(borough: str, cd_code: str) -> str:
    code = "".join(ch for ch in str(cd_code) if ch.isdigit())
    if code in NEIGHBORHOODS:
        return NEIGHBORHOODS[code]
    if len(code) >= 3 and code[0] in _BOROUGH_BY_DIGIT:
        district = code[-2:].lstrip("0") or "0"
        return f"{_BOROUGH_BY_DIGIT[code[0]]} CD {district}"
    return f"{borough} (district n/a)" if borough else "Unknown"


# ----------------------------------------------------------------------------
# Live data: Socrata
# ----------------------------------------------------------------------------

def fetch_dob_permits(max_rows: int = 60_000, since: str = "2022-01-01",
                      app_token: str | None = None, page: int = 50_000,
                      timeout: int = 90) -> pd.DataFrame:
    """Page through the DOB Permit Issuance API, newest first."""
    app_token = app_token or os.environ.get("SODA_APP_TOKEN")
    headers = {"X-App-Token": app_token} if app_token else {}
    select = ",".join([
        "borough", "community_board", "zip_code", "permit_type", "work_type",
        "job_type", "permit_status", "filing_date", "issuance_date",
    ])
    where = (
        "filing_date IS NOT NULL AND issuance_date IS NOT NULL "
        f"AND issuance_date >= '{since}T00:00:00.000'"
    )
    records: list[dict] = []
    offset = 0
    while offset < max_rows:
        limit = min(page, max_rows - offset)
        params = {
            "$select": select, "$where": where, "$order": "issuance_date DESC",
            "$limit": limit, "$offset": offset,
        }
        resp = requests.get(SOCRATA_URL, params=params, headers=headers, timeout=timeout)
        resp.raise_for_status()
        batch = resp.json()
        if not batch:
            break
        records.extend(batch)
        if len(batch) < limit:
            break
        offset += limit
    return pd.DataFrame(records)


def clean_permits(df: pd.DataFrame) -> pd.DataFrame:
    """Parse dates, compute approval_days, attach neighborhood labels."""
    df = df.copy()
    df.columns = [c.strip().lower() for c in df.columns]
    df["filing_date"] = pd.to_datetime(df.get("filing_date"), errors="coerce")
    df["issuance_date"] = pd.to_datetime(df.get("issuance_date"), errors="coerce")
    df = df.dropna(subset=["filing_date", "issuance_date"])

    df["approval_days"] = (df["issuance_date"] - df["filing_date"]).dt.days
    df = df[(df["approval_days"] >= 0) & (df["approval_days"] <= MAX_APPROVAL_DAYS)]

    df["borough"] = df.get("borough").astype(str).str.title().replace({"Nan": "Unknown"})
    raw_type = df.get("permit_type").astype(str).str.upper()
    df["permit_type"] = raw_type.map(PERMIT_TYPE_LABELS).fillna(raw_type)
    df["community_board"] = df.get("community_board").astype(str).str.strip()
    df["neighborhood"] = [
        neighborhood_label(b, cb) for b, cb in zip(df["borough"], df["community_board"])
    ]
    df["issue_year"] = df["issuance_date"].dt.year
    df["issue_month"] = df["issuance_date"].dt.to_period("M").astype(str)

    keep = ["borough", "neighborhood", "community_board", "zip_code", "permit_type",
            "filing_date", "issuance_date", "approval_days", "issue_year", "issue_month"]
    return df[[c for c in keep if c in df.columns]].reset_index(drop=True)


def load_live(max_rows: int = 60_000, since: str = "2022-01-01") -> pd.DataFrame:
    raw = fetch_dob_permits(max_rows=max_rows, since=since)
    cleaned = clean_permits(raw)
    if cleaned.empty:
        raise RuntimeError("DOB Permit Issuance returned no usable rows after cleaning.")
    return cleaned


# ----------------------------------------------------------------------------
# Sample data (offline, deterministic)
# ----------------------------------------------------------------------------

def generate_sample_data(n: int = 7000, seed: int = 11) -> pd.DataFrame:
    """Synthetic permits with realistic approval-time distributions."""
    rng = np.random.default_rng(seed)
    cd_codes = list(NEIGHBORHOODS.keys())
    permit_types = list(SAMPLE_PERMIT_TYPES.keys())
    start = pd.Timestamp("2022-01-01")
    span_days = (pd.Timestamp("2024-12-31") - start).days

    cd = rng.choice(cd_codes, size=n)
    boroughs = [_BOROUGH_BY_DIGIT[c[0]] for c in cd]
    ptype = rng.choice(permit_types, size=n, p=_normalised([5, 4, 1.5, 4, 4, 1.5, 2, 1.5]))

    filing = start + pd.to_timedelta(rng.integers(0, span_days, size=n), unit="D")
    approval = np.empty(n, dtype=int)
    for i in range(n):
        med, sigma = SAMPLE_PERMIT_TYPES[ptype[i]]
        speed = _BOROUGH_SPEED[boroughs[i]]
        days = rng.lognormal(mean=np.log(med * speed), sigma=sigma)
        approval[i] = int(np.clip(days, 1, MAX_APPROVAL_DAYS))
    issuance = filing + pd.to_timedelta(approval, unit="D")

    df = pd.DataFrame({
        "borough": boroughs,
        "community_board": cd,
        "permit_type": ptype,
        "filing_date": filing,
        "issuance_date": issuance,
        "approval_days": approval,
    })
    df["neighborhood"] = [neighborhood_label(b, c) for b, c in zip(df["borough"], df["community_board"])]
    df["zip_code"] = ""
    df["issue_year"] = df["issuance_date"].dt.year
    df["issue_month"] = df["issuance_date"].dt.to_period("M").astype(str)
    return df.reset_index(drop=True)


def _normalised(weights):
    w = np.asarray(weights, dtype=float)
    return w / w.sum()


# ----------------------------------------------------------------------------
# Public entry point
# ----------------------------------------------------------------------------

def get_permit_data(use_live: bool, max_rows: int = 60_000) -> tuple[pd.DataFrame, str]:
    if use_live:
        try:
            return load_live(max_rows=max_rows), "live"
        except Exception as exc:
            print(f"[data_loader] live fetch failed ({exc}); using sample data.")
    return generate_sample_data(), "sample"


if __name__ == "__main__":
    df, src = get_permit_data(use_live=False)
    print(f"source={src} rows={len(df)}")
    print(df.head())
    print("\nMedian approval days by borough:")
    print(df.groupby("borough")["approval_days"].median().sort_values(ascending=False).to_string())
