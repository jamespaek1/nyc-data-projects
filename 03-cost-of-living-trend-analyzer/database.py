"""
database.py - Cost-of-Living Trend Analyzer
===========================================
Loads the cleaned/tidy CPI dataframe into SQLite. The `date` column is stored as
a 'YYYY-MM-DD' string so range filters compare cleanly.
"""

from __future__ import annotations

import sqlite3
import pandas as pd


def build_database(df: pd.DataFrame, db_path: str) -> str:
    out = df.copy()
    if "date" in out.columns:
        out["date"] = pd.to_datetime(out["date"], errors="coerce").dt.strftime("%Y-%m-%d")
    conn = sqlite3.connect(db_path)
    try:
        out.to_sql("cpi", conn, if_exists="replace", index=False)
        cur = conn.cursor()
        cur.execute("CREATE INDEX IF NOT EXISTS idx_cpi_region ON cpi(region)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_cpi_category ON cpi(category)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_cpi_year ON cpi(year)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_cpi_date ON cpi(date)")
        conn.commit()
    finally:
        conn.close()
    return db_path


def query(db_path: str, sql: str, params: tuple | list = ()) -> pd.DataFrame:
    conn = sqlite3.connect(db_path)
    try:
        return pd.read_sql_query(sql, conn, params=params)
    finally:
        conn.close()


def placeholders(values) -> str:
    return ", ".join("?" for _ in values)
