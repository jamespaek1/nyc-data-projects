"""
database.py - Neighborhood Permit Timeline Explorer
===================================================
Loads the cleaned permits dataframe into SQLite. Date columns are stored as
'YYYY-MM-DD' strings so SQL range filters compare cleanly and inclusively.
"""

from __future__ import annotations

import sqlite3
import pandas as pd

_DATE_COLS = ("filing_date", "issuance_date")


def build_database(df: pd.DataFrame, db_path: str) -> str:
    out = df.copy()
    for col in _DATE_COLS:
        if col in out.columns:
            out[col] = pd.to_datetime(out[col], errors="coerce").dt.strftime("%Y-%m-%d")
    conn = sqlite3.connect(db_path)
    try:
        out.to_sql("permits", conn, if_exists="replace", index=False)
        cur = conn.cursor()
        cur.execute("CREATE INDEX IF NOT EXISTS idx_p_borough ON permits(borough)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_p_type ON permits(permit_type)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_p_neigh ON permits(neighborhood)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_p_issue ON permits(issuance_date)")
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
