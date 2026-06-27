"""
queries.py - Cost-of-Living Trend Analyzer
==========================================
SQL aggregations against the SQLite `cpi` table. The relative-index math
(rebasing to a base year, YoY, region ratios) lives in data_loader.py as pandas
helpers, since those transforms are inherently relative and awkward in SQLite.
The flow is: SQL here returns annual/​latest aggregates -> pandas normalizes them.
"""

from __future__ import annotations

import pandas as pd

from database import placeholders, query


def _where(regions=None, categories=None, start_year=None, end_year=None):
    clauses = ["1 = 1"]
    params: list = []
    if regions:
        clauses.append(f"region IN ({placeholders(regions)})")
        params += list(regions)
    if categories:
        clauses.append(f"category IN ({placeholders(categories)})")
        params += list(categories)
    if start_year:
        clauses.append("year >= ?")
        params.append(int(start_year))
    if end_year:
        clauses.append("year <= ?")
        params.append(int(end_year))
    return " AND ".join(clauses), params


# --- filter option helpers -------------------------------------------------- #

def all_regions(db_path: str) -> list[str]:
    return query(db_path, "SELECT DISTINCT region FROM cpi ORDER BY region")["region"].tolist()


def all_categories(db_path: str) -> list[str]:
    return query(db_path, "SELECT DISTINCT category FROM cpi ORDER BY category")["category"].tolist()


def year_bounds(db_path: str) -> tuple[int, int]:
    row = query(db_path, "SELECT MIN(year) AS lo, MAX(year) AS hi FROM cpi").iloc[0]
    return int(row["lo"]), int(row["hi"])


# --- aggregations ----------------------------------------------------------- #

def annual_index(db_path: str, **filters) -> pd.DataFrame:
    """Annual-average CPI per region/category/year (SQL AVG over the 12 months)."""
    where, params = _where(**filters)
    return query(db_path, f"""
        SELECT region, category, year,
               ROUND(AVG(cpi), 3) AS cpi
        FROM cpi WHERE {where}
        GROUP BY region, category, year
        ORDER BY region, category, year
    """, params)


def monthly_series(db_path: str, **filters) -> pd.DataFrame:
    """Monthly CPI points (for a finer trend line)."""
    where, params = _where(**filters)
    return query(db_path, f"""
        SELECT region, category, date, cpi
        FROM cpi WHERE {where}
        ORDER BY region, category, date
    """, params)


def latest_values(db_path: str, **filters) -> pd.DataFrame:
    """Most recent monthly CPI value per region/category."""
    where, params = _where(**filters)
    return query(db_path, f"""
        WITH latest AS (
            SELECT region, category, MAX(date) AS max_date
            FROM cpi WHERE {where}
            GROUP BY region, category
        )
        SELECT c.region, c.category, c.date, c.cpi
        FROM cpi c
        JOIN latest l
          ON c.region = l.region AND c.category = l.category AND c.date = l.max_date
        ORDER BY c.region, c.category
    """, params)


def cumulative_change(db_path: str, **filters) -> pd.DataFrame:
    """% change from each region/category's first to last annual-average value."""
    ann = annual_index(db_path, **filters)
    if ann.empty:
        return ann.assign(start_cpi=[], end_cpi=[], pct_change=[])
    first = ann.sort_values("year").groupby(["region", "category"]).first().reset_index()
    last = ann.sort_values("year").groupby(["region", "category"]).last().reset_index()
    merged = first.merge(last, on=["region", "category"], suffixes=("_start", "_end"))
    merged["pct_change"] = ((merged["cpi_end"] - merged["cpi_start"])
                            / merged["cpi_start"] * 100).round(2)
    return merged.rename(columns={"cpi_start": "start_cpi", "cpi_end": "end_cpi"})[
        ["region", "category", "year_start", "year_end", "start_cpi", "end_cpi", "pct_change"]
    ]
