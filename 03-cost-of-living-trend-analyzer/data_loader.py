"""
data_loader.py - Cost-of-Living Trend Analyzer
==============================================

Pulls Consumer Price Index (CPI-U) data for several metro areas and spending
categories, then normalizes it so regions can be compared on equal footing.

Two data sources, chosen at runtime:

1. LIVE   - BLS public Timeseries API (see bls_api.py). No key needed for small
            pulls; set BLS_API_KEY for higher limits and longer ranges.

2. SAMPLE - a deterministic synthetic dataset shaped like the cleaned output, so
            the app runs with zero setup / no internet.

Normalization (the "Pandas for data normalization" part of the brief):
  * annual_average  - collapse monthly CPI to an annual mean per region/category.
  * rebase_index    - re-express CPI as an index where a chosen base year = 100,
                      so regions starting at different price levels are comparable.
  * add_yoy         - year-over-year % change.
  * region_ratio    - each region's index relative to a chosen base region.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

import bls_api

DEFAULT_REGIONS = ["U.S. city average", "New York metro", "Los Angeles metro", "Chicago metro"]
DEFAULT_CATEGORIES = ["All items", "Housing", "Food", "Transportation"]
DEFAULT_START_YEAR = 2015
DEFAULT_END_YEAR = 2024

# ----------------------------------------------------------------------------
# Sample data (offline, deterministic) -- shaped like the BLS tidy output.
# ----------------------------------------------------------------------------

# Approximate 2015 CPI level per category for the U.S. city average (index 1982-84=100).
_BASE_2015 = {"All items": 237.0, "Housing": 245.0, "Food": 246.0, "Transportation": 210.0}

# Relative price level by region (cost multiplier vs. U.S. average, applied to base).
_REGION_LEVEL = {
    "U.S. city average": 1.00, "New York metro": 1.18, "Los Angeles metro": 1.16,
    "Chicago metro": 1.05, "Philadelphia metro": 1.06, "Boston metro": 1.15,
    "Washington DC metro": 1.14, "Atlanta metro": 1.00, "Dallas metro": 1.01,
    "San Francisco metro": 1.27,
}

# National annual inflation by year & category (captures the 2021-22 surge).
_ANNUAL_INFLATION = {
    #             All items, Housing, Food, Transportation
    2015: (0.001, 0.030, 0.019, -0.090),
    2016: (0.013, 0.031, 0.003, -0.030),
    2017: (0.021, 0.032, 0.015,  0.030),
    2018: (0.024, 0.032, 0.018,  0.030),
    2019: (0.018, 0.032, 0.019,  0.005),
    2020: (0.012, 0.025, 0.039, -0.030),
    2021: (0.047, 0.040, 0.039,  0.090),
    2022: (0.080, 0.072, 0.099,  0.110),
    2023: (0.041, 0.060, 0.058, -0.010),
    2024: (0.029, 0.048, 0.025,  0.010),
    2025: (0.027, 0.043, 0.023,  0.012),
    2026: (0.026, 0.041, 0.022,  0.012),
}
_CAT_ORDER = ["All items", "Housing", "Food", "Transportation"]


def generate_sample_data(regions=None, categories=None,
                         start_year: int = DEFAULT_START_YEAR,
                         end_year: int = DEFAULT_END_YEAR, seed: int = 13) -> pd.DataFrame:
    """Monthly CPI per region/category with a realistic inflation path."""
    regions = list(regions or DEFAULT_REGIONS)
    categories = list(categories or DEFAULT_CATEGORIES)
    rng = np.random.default_rng(seed)
    rows: list[dict] = []

    for region in regions:
        level = _REGION_LEVEL.get(region, 1.0)
        for category in categories:
            cat_idx = _CAT_ORDER.index(category) if category in _CAT_ORDER else 0
            value = _BASE_2015.get(category, 230.0) * level  # level at Jan of start_year
            for year in range(start_year, end_year + 1):
                annual = _ANNUAL_INFLATION.get(year, (0.025, 0.04, 0.025, 0.01))[cat_idx]
                # Region-specific tilt so metros diverge a little over time.
                region_tilt = (level - 1.0) * 0.15
                monthly_rate = (1 + annual + region_tilt) ** (1 / 12) - 1
                for month in range(1, 13):
                    noise = rng.normal(0, 0.0010)
                    value *= (1 + monthly_rate + noise)
                    rows.append({
                        "region": region, "category": category,
                        "year": year, "month": month,
                        "date": pd.Timestamp(year=year, month=month, day=1),
                        "cpi": round(value, 3),
                    })
    df = pd.DataFrame(rows)
    return df.sort_values(["region", "category", "date"]).reset_index(drop=True)


# ----------------------------------------------------------------------------
# Public entry point
# ----------------------------------------------------------------------------

def get_costofliving_data(use_live: bool, regions=None, categories=None,
                          start_year: int = DEFAULT_START_YEAR,
                          end_year: int = DEFAULT_END_YEAR) -> tuple[pd.DataFrame, str]:
    regions = list(regions or DEFAULT_REGIONS)
    categories = list(categories or DEFAULT_CATEGORIES)
    if use_live:
        try:
            df = bls_api.fetch_cpi(regions, categories, start_year, end_year)
            if df.empty:
                raise RuntimeError("BLS API returned no usable rows.")
            return df, "live"
        except Exception as exc:
            print(f"[data_loader] live BLS fetch failed ({exc}); using sample data.")
    return generate_sample_data(regions, categories, start_year, end_year), "sample"


# ----------------------------------------------------------------------------
# Normalization helpers (pandas)
# ----------------------------------------------------------------------------

def annual_average(df: pd.DataFrame) -> pd.DataFrame:
    """Collapse monthly CPI to an annual mean per region/category/year."""
    out = (df.groupby(["region", "category", "year"], as_index=False)["cpi"]
             .mean()
             .rename(columns={"cpi": "cpi"}))
    out["cpi"] = out["cpi"].round(3)
    return out.sort_values(["region", "category", "year"]).reset_index(drop=True)


def rebase_index(df_annual: pd.DataFrame, base_year: int, value_col: str = "cpi") -> pd.DataFrame:
    """Add `index_value` so that `base_year` = 100 within each region+category.

    Lets regions that start at different absolute price levels be compared on the
    same scale (the core of cross-region normalization).
    """
    out = df_annual.sort_values(["region", "category", "year"]).copy()

    # Base value per (region, category): the base_year value if present,
    # otherwise that group's earliest available year (vectorized, no apply).
    at_base = out[out["year"] == base_year][["region", "category", value_col]] \
        .rename(columns={value_col: "_base"})
    earliest = out.groupby(["region", "category"], as_index=False).first()[
        ["region", "category", value_col]].rename(columns={value_col: "_base_fallback"})

    bases = earliest.merge(at_base, on=["region", "category"], how="left")
    bases["_base"] = bases["_base"].fillna(bases["_base_fallback"])
    bases = bases[["region", "category", "_base"]]

    out = out.merge(bases, on=["region", "category"], how="left")
    out["index_value"] = (out[value_col] / out["_base"] * 100).round(2)
    return out.drop(columns=["_base"]).reset_index(drop=True)


def add_yoy(df_annual: pd.DataFrame, value_col: str = "cpi") -> pd.DataFrame:
    """Add `yoy_pct` (year-over-year % change) within each region+category."""
    out = df_annual.sort_values(["region", "category", "year"]).copy()
    out["yoy_pct"] = (out.groupby(["region", "category"])[value_col]
                         .pct_change() * 100).round(2)
    return out.reset_index(drop=True)


def region_ratio(df_indexed: pd.DataFrame, base_region: str) -> pd.DataFrame:
    """Each region's index relative to a base region (per category & year).

    ratio > 1 means costs rose faster than the base region since the base year.
    Requires an `index_value` column (run rebase_index first).
    """
    if "index_value" not in df_indexed.columns:
        raise ValueError("region_ratio needs an 'index_value' column; call rebase_index first.")
    base = (df_indexed[df_indexed["region"] == base_region]
            [["category", "year", "index_value"]]
            .rename(columns={"index_value": "base_index"}))
    merged = df_indexed.merge(base, on=["category", "year"], how="left")
    merged["ratio_vs_base"] = (merged["index_value"] / merged["base_index"]).round(3)
    return merged.sort_values(["category", "region", "year"]).reset_index(drop=True)


if __name__ == "__main__":
    df, src = get_costofliving_data(use_live=False)
    print(f"source={src} rows={len(df)} regions={df['region'].nunique()} categories={df['category'].nunique()}")
    ann = annual_average(df)
    idx = rebase_index(ann, base_year=2015)
    yoy = add_yoy(ann)
    print("\nAll-items index (base 2015=100), latest year:")
    latest_year = ann["year"].max()
    print(idx[(idx["category"] == "All items") & (idx["year"] == latest_year)]
          [["region", "cpi", "index_value"]].to_string(index=False))
    print("\nAll-items YoY % (U.S. city average):")
    print(yoy[(yoy["category"] == "All items") & (yoy["region"] == "U.S. city average")]
          [["year", "cpi", "yoy_pct"]].to_string(index=False))
