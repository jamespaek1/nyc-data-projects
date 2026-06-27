"""
data_loader.py - NYC Job Market Skills Dashboard
================================================

Two data sources, picked at runtime:

1. LIVE  - BLS Quarterly Census of Employment and Wages (QCEW), pulled per NYC
           county (borough). No API key required. Annual-average files give one
           clean row per industry per year, which is ideal for trend charts.
           Endpoint pattern (q = 'a' means annual average):
             https://data.bls.gov/cew/data/api/{year}/{q}/area/{area_fips}.csv

2. SAMPLE - a deterministic synthetic dataset shaped exactly like the cleaned
            QCEW output, so the dashboard runs with zero setup and no internet.

The "skills" layer is a curated crosswalk that maps industry sectors to the
skills those sectors hire for. A skill's demand index is the employment of its
industries times an intensity weight. A production build would instead join
O*NET occupation->skill data with OEWS staffing patterns; this crosswalk keeps
the project runnable while staying methodologically honest (documented in README).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

# ----------------------------------------------------------------------------
# Reference data
# ----------------------------------------------------------------------------

# NYC's five boroughs are five NY State counties. FIPS codes used by QCEW:
BOROUGH_FIPS = {
    "36005": "Bronx",
    "36047": "Brooklyn",
    "36061": "Manhattan",
    "36081": "Queens",
    "36085": "Staten Island",
}

# QCEW county "NAICS sector by ownership" rows live at this aggregation level.
# If the live filter ever returns empty, clean_qcew() falls back gracefully.
SECTOR_AGGLVL = {"74"}
PRIVATE_OWN_CODE = "5"  # 5 = Private; 0 = Total all ownerships

# Industry sectors used by the sample generator (short, readable labels).
SAMPLE_INDUSTRIES = [
    "Health Care & Social Assistance",
    "Professional & Technical Services",
    "Finance & Insurance",
    "Retail Trade",
    "Construction",
    "Accommodation & Food Services",
    "Educational Services",
    "Information",
    "Transportation & Warehousing",
    "Administrative & Support Services",
    "Real Estate & Rental",
    "Manufacturing",
]

# Rough relative size of each sector per borough (sample data only). Manhattan
# skews finance/professional; the outer boroughs skew health/retail/transport.
_BOROUGH_TILT = {
    "Manhattan": {"Finance & Insurance": 2.4, "Professional & Technical Services": 2.2, "Information": 2.0, "Real Estate & Rental": 1.8},
    "Brooklyn": {"Health Care & Social Assistance": 1.8, "Educational Services": 1.5, "Construction": 1.4},
    "Queens": {"Transportation & Warehousing": 2.1, "Accommodation & Food Services": 1.6, "Retail Trade": 1.5},
    "Bronx": {"Health Care & Social Assistance": 2.0, "Administrative & Support Services": 1.5},
    "Staten Island": {"Retail Trade": 1.5, "Health Care & Social Assistance": 1.4, "Construction": 1.3},
}

# Curated skill -> sectors crosswalk. "intensity" ~ how heavily the sector hires
# for that skill (0-1). Demand index = sum(industry_employment * intensity).
SKILLS_CROSSWALK = [
    {"skill": "SQL", "category": "Data & Tech", "weights": {"Information": 0.9, "Finance & Insurance": 0.7, "Professional & Technical Services": 0.8, "Administrative & Support Services": 0.4}},
    {"skill": "Python", "category": "Data & Tech", "weights": {"Information": 0.9, "Professional & Technical Services": 0.7, "Finance & Insurance": 0.5}},
    {"skill": "Data Analysis", "category": "Data & Tech", "weights": {"Finance & Insurance": 0.8, "Professional & Technical Services": 0.7, "Information": 0.7, "Health Care & Social Assistance": 0.4}},
    {"skill": "Cloud / DevOps", "category": "Data & Tech", "weights": {"Information": 0.8, "Professional & Technical Services": 0.5}},
    {"skill": "Cybersecurity", "category": "Data & Tech", "weights": {"Information": 0.7, "Finance & Insurance": 0.6, "Professional & Technical Services": 0.4}},
    {"skill": "Financial Modeling", "category": "Business & Finance", "weights": {"Finance & Insurance": 0.9, "Real Estate & Rental": 0.6, "Professional & Technical Services": 0.5}},
    {"skill": "Accounting", "category": "Business & Finance", "weights": {"Finance & Insurance": 0.7, "Professional & Technical Services": 0.6, "Real Estate & Rental": 0.4}},
    {"skill": "Project Management", "category": "Business & Finance", "weights": {"Construction": 0.7, "Professional & Technical Services": 0.7, "Information": 0.6, "Administrative & Support Services": 0.5}},
    {"skill": "Digital Marketing", "category": "Business & Finance", "weights": {"Information": 0.7, "Retail Trade": 0.6, "Professional & Technical Services": 0.5}},
    {"skill": "Patient Care", "category": "Healthcare", "weights": {"Health Care & Social Assistance": 1.0}},
    {"skill": "Medical Coding", "category": "Healthcare", "weights": {"Health Care & Social Assistance": 0.7}},
    {"skill": "Nursing", "category": "Healthcare", "weights": {"Health Care & Social Assistance": 0.9}},
    {"skill": "Electrical & HVAC", "category": "Skilled Trades", "weights": {"Construction": 0.9, "Real Estate & Rental": 0.4, "Manufacturing": 0.5}},
    {"skill": "Welding / Fabrication", "category": "Skilled Trades", "weights": {"Manufacturing": 0.9, "Construction": 0.5}},
    {"skill": "Logistics & Warehousing", "category": "Skilled Trades", "weights": {"Transportation & Warehousing": 0.9, "Retail Trade": 0.5}},
    {"skill": "Commercial Driving (CDL)", "category": "Skilled Trades", "weights": {"Transportation & Warehousing": 0.8}},
    {"skill": "Customer Service", "category": "Service & Ops", "weights": {"Retail Trade": 0.8, "Accommodation & Food Services": 0.8, "Administrative & Support Services": 0.6}},
    {"skill": "Food Preparation", "category": "Service & Ops", "weights": {"Accommodation & Food Services": 0.9}},
    {"skill": "Teaching / Instruction", "category": "Service & Ops", "weights": {"Educational Services": 0.9, "Health Care & Social Assistance": 0.3}},
    {"skill": "Sales", "category": "Service & Ops", "weights": {"Retail Trade": 0.8, "Real Estate & Rental": 0.6, "Information": 0.4}},
]


# ----------------------------------------------------------------------------
# Live data: BLS QCEW
# ----------------------------------------------------------------------------

def fetch_qcew_area(year: int, area_fips: str, quarter: str = "a", timeout: int = 60) -> pd.DataFrame:
    """Fetch one QCEW area CSV. quarter='a' returns annual averages.

    pandas reads directly from the URL. Raises on network/HTTP errors so the
    caller can fall back to sample data.
    """
    url = f"https://data.bls.gov/cew/data/api/{year}/{quarter}/area/{area_fips}.csv"
    return pd.read_csv(url, dtype=str, storage_options={"User-Agent": "nyc-skills-dashboard"})


def clean_qcew(raw: pd.DataFrame) -> pd.DataFrame:
    """Reduce a raw QCEW frame to private-sector, sector-level rows with tidy
    columns: borough, industry, year, employment, avg_weekly_wage, establishments.
    """
    df = raw.copy()
    df.columns = [c.strip().lower() for c in df.columns]

    # Keep private ownership and sector-level aggregation when those columns exist.
    if "own_code" in df.columns:
        df = df[df["own_code"] == PRIVATE_OWN_CODE]
    sector = df
    if "agglvl_code" in df.columns:
        sector = df[df["agglvl_code"].isin(SECTOR_AGGLVL)]
    # Fallback: if the agglvl filter wiped everything, keep named-industry rows
    # that are not the grand "Total" line.
    if sector.empty and "industry_title" in df.columns:
        sector = df[~df["industry_title"].str.contains("Total", case=False, na=False)]
    df = sector

    def num(col):
        return pd.to_numeric(df.get(col), errors="coerce") if col in df.columns else None

    # Employment: prefer annual average, else mean of the three monthly levels.
    employment = num("annual_avg_emplvl")
    if employment is None:
        months = [num(c) for c in ("month1_emplvl", "month2_emplvl", "month3_emplvl") if c in df.columns]
        employment = pd.concat(months, axis=1).mean(axis=1) if months else pd.Series(np.nan, index=df.index)

    wage = num("avg_annual_pay")
    if wage is not None:
        wage = wage / 52.0  # annual pay -> approx weekly, to match quarterly files
    else:
        wage = num("avg_wkly_wage")

    estabs = num("annual_avg_estabs")
    if estabs is None:
        estabs = num("qtrly_estabs")

    out = pd.DataFrame(
        {
            "borough": df.get("area_title"),
            "industry": df.get("industry_title"),
            "year": pd.to_numeric(df.get("year"), errors="coerce").astype("Int64"),
            "employment": employment.round().astype("Int64"),
            "avg_weekly_wage": wage.round().astype("Int64"),
            "establishments": estabs.round().astype("Int64") if estabs is not None else pd.NA,
        }
    )
    # area_title looks like "New York County, New York" -> map to borough name.
    out["borough"] = out["borough"].map(_area_title_to_borough).fillna(out["borough"])
    out = out.dropna(subset=["industry", "employment"])
    out = out[out["employment"] > 0]
    return out.reset_index(drop=True)


_COUNTY_TO_BOROUGH = {
    "bronx": "Bronx",
    "kings": "Brooklyn",
    "new york county": "Manhattan",
    "queens": "Queens",
    "richmond": "Staten Island",
}


def _area_title_to_borough(title) -> str | None:
    if not isinstance(title, str):
        return None
    low = title.lower()
    for key, name in _COUNTY_TO_BOROUGH.items():
        if key in low:
            return name
    return None


def load_live(years: list[int]) -> pd.DataFrame:
    """Fetch + clean QCEW annual data for all five boroughs across `years`."""
    frames = []
    for year in years:
        for fips in BOROUGH_FIPS:
            raw = fetch_qcew_area(year, fips, quarter="a")
            frames.append(clean_qcew(raw))
    if not frames:
        raise RuntimeError("No QCEW data fetched.")
    combined = pd.concat(frames, ignore_index=True)
    if combined.empty:
        raise RuntimeError("QCEW returned no usable rows after cleaning.")
    return combined


# ----------------------------------------------------------------------------
# Sample data (offline, deterministic)
# ----------------------------------------------------------------------------

def generate_sample_data(years: list[int] | None = None, seed: int = 7) -> pd.DataFrame:
    """Build a QCEW-shaped synthetic dataset for all boroughs / industries / years."""
    if years is None:
        years = list(range(2019, 2025))
    rng = np.random.default_rng(seed)
    rows = []
    base_by_industry = {ind: rng.integers(8_000, 60_000) for ind in SAMPLE_INDUSTRIES}
    wage_by_industry = {
        ind: rng.integers(900, 1500)
        if ind in ("Finance & Insurance", "Information", "Professional & Technical Services")
        else rng.integers(600, 1100)
        for ind in SAMPLE_INDUSTRIES
    }
    for borough in BOROUGH_FIPS.values():
        borough_scale = {"Manhattan": 1.9, "Brooklyn": 1.5, "Queens": 1.4, "Bronx": 1.0, "Staten Island": 0.5}[borough]
        tilt = _BOROUGH_TILT.get(borough, {})
        for ind in SAMPLE_INDUSTRIES:
            base = base_by_industry[ind] * borough_scale * tilt.get(ind, 1.0)
            growth = rng.uniform(-0.02, 0.05)  # annual trend, varies by series
            for i, year in enumerate(years):
                covid = 0.88 if (year == 2020 and ind in ("Accommodation & Food Services", "Retail Trade")) else 1.0
                noise = rng.normal(1.0, 0.04)
                emp = int(max(50, base * ((1 + growth) ** i) * covid * noise))
                wage = int(wage_by_industry[ind] * (1 + 0.03 * i) * rng.normal(1.0, 0.02))
                estabs = max(1, int(emp / rng.integers(8, 25)))
                rows.append(
                    {
                        "borough": borough,
                        "industry": ind,
                        "year": year,
                        "employment": emp,
                        "avg_weekly_wage": wage,
                        "establishments": estabs,
                    }
                )
    return pd.DataFrame(rows)


# ----------------------------------------------------------------------------
# Skills layer
# ----------------------------------------------------------------------------

def compute_skill_demand(employment_df: pd.DataFrame, year: int | None = None,
                         boroughs: list[str] | None = None) -> pd.DataFrame:
    """Rank skills by the (optionally filtered) employment of the industries
    that hire for them. Returns skill, category, demand_index (0-100 scaled)."""
    df = employment_df
    if year is not None:
        df = df[df["year"] == year]
    if boroughs:
        df = df[df["borough"].isin(boroughs)]
    emp_by_industry = df.groupby("industry")["employment"].sum()

    records = []
    for entry in SKILLS_CROSSWALK:
        score = sum(emp_by_industry.get(ind, 0) * w for ind, w in entry["weights"].items())
        records.append({"skill": entry["skill"], "category": entry["category"], "raw_score": float(score)})
    out = pd.DataFrame(records)
    if out["raw_score"].max() > 0:
        out["demand_index"] = (100 * out["raw_score"] / out["raw_score"].max()).round(1)
    else:
        out["demand_index"] = 0.0
    return out.sort_values("demand_index", ascending=False).reset_index(drop=True)


# ----------------------------------------------------------------------------
# Public entry point
# ----------------------------------------------------------------------------

def get_employment_data(use_live: bool, years: list[int] | None = None) -> tuple[pd.DataFrame, str]:
    """Return (dataframe, source_label). Falls back to sample data on any error."""
    if years is None:
        years = list(range(2019, 2025))
    if use_live:
        try:
            return load_live(years), "live"
        except Exception as exc:  # network off, HTTP error, schema drift, etc.
            print(f"[data_loader] live fetch failed ({exc}); using sample data.")
    return generate_sample_data(years), "sample"


if __name__ == "__main__":
    df, src = get_employment_data(use_live=False)
    print(f"source={src} rows={len(df)}")
    print(df.head())
    print("\nTop skills (2024):")
    print(compute_skill_demand(df, year=2024).head(10).to_string(index=False))
