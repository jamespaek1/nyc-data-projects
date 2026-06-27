"""
queries.py - Neighborhood Permit Timeline Explorer
==================================================
All analytics run as parameterised SQL against the SQLite `permits` table.
"approval time" = days between filing_date and issuance_date (computed upstream).
"""

from __future__ import annotations

import pandas as pd

from database import placeholders, query


def _build_where(boroughs=None, permit_types=None, start=None, end=None):
    """Shared filter -> (sql_fragment, params). Dates are 'YYYY-MM-DD' strings."""
    clauses = ["1 = 1"]
    params: list = []
    if boroughs:
        clauses.append(f"borough IN ({placeholders(boroughs)})")
        params += list(boroughs)
    if permit_types:
        clauses.append(f"permit_type IN ({placeholders(permit_types)})")
        params += list(permit_types)
    if start:
        clauses.append("issuance_date >= ?")
        params.append(str(start))
    if end:
        clauses.append("issuance_date <= ?")
        params.append(str(end))
    return " AND ".join(clauses), params


# --- filter option helpers -------------------------------------------------- #

def all_boroughs(db_path: str) -> list[str]:
    return query(db_path, "SELECT DISTINCT borough FROM permits ORDER BY borough")["borough"].tolist()


def all_permit_types(db_path: str) -> list[str]:
    df = query(db_path, """
        SELECT permit_type, COUNT(*) AS n FROM permits
        GROUP BY permit_type ORDER BY n DESC
    """)
    return df["permit_type"].tolist()


def date_bounds(db_path: str) -> tuple[str, str]:
    row = query(db_path, "SELECT MIN(issuance_date) AS lo, MAX(issuance_date) AS hi FROM permits").iloc[0]
    return row["lo"], row["hi"]


# --- KPIs ------------------------------------------------------------------- #

def summary_kpis(db_path: str, **filters) -> dict:
    where, params = _build_where(**filters)
    agg = query(db_path, f"""
        SELECT COUNT(*)                      AS n,
               ROUND(AVG(approval_days), 1)  AS avg_days,
               MIN(approval_days)            AS min_days,
               MAX(approval_days)            AS max_days
        FROM permits WHERE {where}
    """, params).iloc[0]

    # Median via pandas on the filtered series (SQLite has no MEDIAN()).
    series = query(db_path, f"SELECT approval_days FROM permits WHERE {where}", params)["approval_days"]
    median = float(series.median()) if not series.empty else 0.0

    by_n = approval_by_neighborhood(db_path, min_count=20, **filters)
    fastest = by_n.sort_values("avg_days").head(1)
    slowest = by_n.sort_values("avg_days", ascending=False).head(1)
    return {
        "n": int(agg["n"] or 0),
        "avg_days": float(agg["avg_days"] or 0),
        "median_days": round(median, 1),
        "max_days": int(agg["max_days"] or 0),
        "fastest_neighborhood": fastest["neighborhood"].iloc[0] if not fastest.empty else "-",
        "slowest_neighborhood": slowest["neighborhood"].iloc[0] if not slowest.empty else "-",
    }


# --- breakdowns ------------------------------------------------------------- #

def approval_by_neighborhood(db_path: str, min_count: int = 20, **filters) -> pd.DataFrame:
    where, params = _build_where(**filters)
    return query(db_path, f"""
        SELECT neighborhood,
               borough,
               COUNT(*)                     AS permits,
               ROUND(AVG(approval_days), 1) AS avg_days
        FROM permits WHERE {where}
        GROUP BY neighborhood, borough
        HAVING COUNT(*) >= ?
        ORDER BY avg_days DESC
    """, [*params, min_count])


def approval_by_borough(db_path: str, **filters) -> pd.DataFrame:
    where, params = _build_where(**filters)
    return query(db_path, f"""
        SELECT borough,
               COUNT(*)                     AS permits,
               ROUND(AVG(approval_days), 1) AS avg_days
        FROM permits WHERE {where}
        GROUP BY borough
        ORDER BY avg_days DESC
    """, params)


def approval_by_permit_type(db_path: str, **filters) -> pd.DataFrame:
    where, params = _build_where(**filters)
    return query(db_path, f"""
        SELECT permit_type,
               COUNT(*)                     AS permits,
               ROUND(AVG(approval_days), 1) AS avg_days
        FROM permits WHERE {where}
        GROUP BY permit_type
        ORDER BY avg_days DESC
    """, params)


def monthly_trend(db_path: str, **filters) -> pd.DataFrame:
    where, params = _build_where(**filters)
    return query(db_path, f"""
        SELECT issue_month,
               COUNT(*)                     AS permits,
               ROUND(AVG(approval_days), 1) AS avg_days
        FROM permits WHERE {where}
        GROUP BY issue_month
        ORDER BY issue_month
    """, params)


def approval_distribution(db_path: str, **filters) -> pd.DataFrame:
    """Raw approval_days for a histogram (capped for plotting sanity)."""
    where, params = _build_where(**filters)
    return query(db_path, f"""
        SELECT approval_days FROM permits
        WHERE {where} AND approval_days <= 365
    """, params)
