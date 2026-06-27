"""
queries.py - NYC Job Market Skills Dashboard
============================================
All analytics are expressed as SQL against the SQLite `employment` table.
Each function builds parameterised SQL (safe IN-clauses) and returns a DataFrame.
"""

from __future__ import annotations

import pandas as pd

from database import placeholders, query


def _borough_filter(boroughs):
    """Return (sql_fragment, params) for an optional borough IN-clause."""
    if boroughs:
        return f"AND borough IN ({placeholders(boroughs)})", list(boroughs)
    return "", []


def available_years(db_path: str) -> list[int]:
    df = query(db_path, "SELECT DISTINCT year FROM employment ORDER BY year")
    return df["year"].tolist()


def boroughs(db_path: str) -> list[str]:
    df = query(db_path, "SELECT DISTINCT borough FROM employment ORDER BY borough")
    return df["borough"].tolist()


def summary_kpis(db_path: str, year: int, boroughs_sel=None) -> dict:
    frag, params = _borough_filter(boroughs_sel)
    sql = f"""
        SELECT SUM(employment)                AS total_employment,
               COUNT(DISTINCT industry)       AS industries,
               ROUND(AVG(avg_weekly_wage))    AS avg_weekly_wage,
               SUM(establishments)            AS establishments
        FROM employment
        WHERE year = ? {frag}
    """
    row = query(db_path, sql, [year, *params]).iloc[0]
    top = top_industries(db_path, year, boroughs_sel, limit=1)
    return {
        "total_employment": int(row["total_employment"] or 0),
        "industries": int(row["industries"] or 0),
        "avg_weekly_wage": int(row["avg_weekly_wage"] or 0),
        "establishments": int(row["establishments"] or 0),
        "top_industry": top["industry"].iloc[0] if not top.empty else "-",
    }


def top_industries(db_path: str, year: int, boroughs_sel=None, limit: int = 10) -> pd.DataFrame:
    frag, params = _borough_filter(boroughs_sel)
    sql = f"""
        SELECT industry,
               SUM(employment)             AS employment,
               ROUND(AVG(avg_weekly_wage)) AS avg_weekly_wage
        FROM employment
        WHERE year = ? {frag}
        GROUP BY industry
        ORDER BY employment DESC
        LIMIT ?
    """
    return query(db_path, sql, [year, *params, limit])


def borough_breakdown(db_path: str, year: int) -> pd.DataFrame:
    sql = """
        SELECT borough, SUM(employment) AS employment
        FROM employment
        WHERE year = ?
        GROUP BY borough
        ORDER BY employment DESC
    """
    return query(db_path, sql, [year])


def employment_trend(db_path: str, boroughs_sel=None, industries=None) -> pd.DataFrame:
    where = ["1 = 1"]
    params: list = []
    if boroughs_sel:
        where.append(f"borough IN ({placeholders(boroughs_sel)})")
        params += list(boroughs_sel)
    if industries:
        where.append(f"industry IN ({placeholders(industries)})")
        params += list(industries)
    sql = f"""
        SELECT year, SUM(employment) AS employment
        FROM employment
        WHERE {' AND '.join(where)}
        GROUP BY year
        ORDER BY year
    """
    return query(db_path, sql, params)


def wage_vs_employment(db_path: str, year: int, boroughs_sel=None) -> pd.DataFrame:
    frag, params = _borough_filter(boroughs_sel)
    sql = f"""
        SELECT industry,
               SUM(employment)             AS employment,
               ROUND(AVG(avg_weekly_wage)) AS avg_weekly_wage
        FROM employment
        WHERE year = ? {frag}
        GROUP BY industry
        ORDER BY employment DESC
    """
    return query(db_path, sql, [year, *params])


def industry_growth(db_path: str, start_year: int, end_year: int, boroughs_sel=None) -> pd.DataFrame:
    """Percent change in employment per industry between two years (SQL self-join)."""
    frag, params = _borough_filter(boroughs_sel)
    sql = f"""
        WITH start AS (
            SELECT industry, SUM(employment) AS emp
            FROM employment WHERE year = ? {frag}
            GROUP BY industry
        ),
        finish AS (
            SELECT industry, SUM(employment) AS emp
            FROM employment WHERE year = ? {frag}
            GROUP BY industry
        )
        SELECT f.industry,
               s.emp AS start_employment,
               f.emp AS end_employment,
               ROUND(100.0 * (f.emp - s.emp) / s.emp, 1) AS pct_change
        FROM finish f
        JOIN start s ON s.industry = f.industry
        ORDER BY pct_change DESC
    """
    return query(db_path, sql, [start_year, *params, end_year, *params])
