"""
database.py - NYC Job Market Skills Dashboard
=============================================
Loads the tidy employment dataframe into a local SQLite database and exposes a
small helper to run parameterised SQL. Using a real SQL store (not just pandas)
is part of the project brief; all analytics in queries.py run as SQL.
"""

from __future__ import annotations

import sqlite3
import pandas as pd


def build_database(df: pd.DataFrame, db_path: str) -> str:
    """(Re)create the SQLite DB from the employment dataframe and index it."""
    conn = sqlite3.connect(db_path)
    try:
        df.to_sql("employment", conn, if_exists="replace", index=False)
        cur = conn.cursor()
        cur.execute("CREATE INDEX IF NOT EXISTS idx_emp_borough ON employment(borough)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_emp_year ON employment(year)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_emp_industry ON employment(industry)")
        conn.commit()
    finally:
        conn.close()
    return db_path


def query(db_path: str, sql: str, params: tuple | list = ()) -> pd.DataFrame:
    """Run a read-only SQL query and return a DataFrame. One short-lived
    connection per call keeps this safe under Streamlit's reruns/threads."""
    conn = sqlite3.connect(db_path)
    try:
        return pd.read_sql_query(sql, conn, params=params)
    finally:
        conn.close()


def placeholders(values) -> str:
    """Return '?, ?, ?' sized to `values` for safe IN (...) clauses."""
    return ", ".join("?" for _ in values)
