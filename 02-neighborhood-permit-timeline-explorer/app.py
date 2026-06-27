"""
app.py - Neighborhood Permit Timeline Explorer
==============================================
Interactive Streamlit dashboard that makes NYC building-permit approval times
legible per neighborhood, built on NYC OpenData's DOB Permit Issuance dataset
(with an offline sample fallback). Run with:  streamlit run app.py
"""

from __future__ import annotations

import datetime as dt
import os

import pandas as pd
import plotly.express as px
import streamlit as st

import data_loader as dl
import database as db
import queries as q

DATA_DIR = os.path.join(os.path.dirname(__file__), "data")

st.set_page_config(page_title="NYC Permit Timeline Explorer", page_icon="🏗️", layout="wide")


@st.cache_resource(show_spinner=False)
def load_everything(use_live: bool, max_rows: int):
    """Load + clean permits, build the SQLite DB, return (df, source, db_path).
    Cached so the (slow) live fetch only runs once per source."""
    os.makedirs(DATA_DIR, exist_ok=True)
    df, source = dl.get_permit_data(use_live=use_live, max_rows=max_rows)
    db_path = os.path.join(DATA_DIR, f"permits_{source}.db")
    db.build_database(df, db_path)
    return df, source, db_path


def _to_date(s: str) -> dt.date:
    return pd.to_datetime(s).date()


# --------------------------------------------------------------------------- #
# Sidebar controls
# --------------------------------------------------------------------------- #
st.sidebar.title("⚙️ Controls")
use_live = st.sidebar.checkbox(
    "Use live DOB data (needs internet)",
    value=False,
    help="Pulls the NYC OpenData DOB Permit Issuance dataset. Slower; falls back "
         "to sample data automatically if the request fails.",
)
max_rows = st.sidebar.slider(
    "Max permits to fetch (live only)", min_value=10_000, max_value=120_000,
    value=60_000, step=10_000,
    help="Higher = more complete but slower. Ignored when using sample data.",
)

with st.spinner("Loading permits and building the database…"):
    df, source, db_path = load_everything(use_live, max_rows)

all_boroughs = q.all_boroughs(db_path)
all_types = q.all_permit_types(db_path)
lo, hi = q.date_bounds(db_path)
lo_d, hi_d = _to_date(lo), _to_date(hi)

selected_boroughs = st.sidebar.multiselect("Boroughs", all_boroughs, default=all_boroughs)
if not selected_boroughs:
    selected_boroughs = all_boroughs

selected_types = st.sidebar.multiselect(
    "Permit types", all_types, default=all_types,
    help="Filter by the kind of work the permit covers.",
)
if not selected_types:
    selected_types = all_types

date_range = st.sidebar.date_input(
    "Issuance date range", value=(lo_d, hi_d), min_value=lo_d, max_value=hi_d,
)
if isinstance(date_range, (tuple, list)) and len(date_range) == 2:
    start, end = str(date_range[0]), str(date_range[1])
else:  # user mid-selection (single date picked)
    start, end = str(lo_d), str(hi_d)

min_count = st.sidebar.slider(
    "Min permits per neighborhood", min_value=5, max_value=100, value=20, step=5,
    help="Neighborhoods with fewer permits than this are hidden from the "
         "neighborhood chart so small samples don't skew the averages.",
)

filters = dict(
    boroughs=selected_boroughs, permit_types=selected_types, start=start, end=end,
)

# --------------------------------------------------------------------------- #
# Header + data-source banner
# --------------------------------------------------------------------------- #
st.title("🏗️ Neighborhood Permit Timeline Explorer")
st.caption("How long do NYC building & business permits take to get approved? Compare across neighborhoods, boroughs, and permit types.")

if source == "live":
    st.success("Showing **live** DOB Permit Issuance data from NYC OpenData.")
else:
    st.info("Showing **sample** data so the app runs offline. Tick *Use live DOB data* in the sidebar to pull the real dataset.")

# --------------------------------------------------------------------------- #
# KPI row
# --------------------------------------------------------------------------- #
kpis = q.summary_kpis(db_path, **filters)
c1, c2, c3, c4 = st.columns(4)
c1.metric("Permits in view", f"{kpis['n']:,}")
c2.metric("Avg approval time", f"{kpis['avg_days']:.0f} days")
c3.metric("Median approval time", f"{kpis['median_days']:.0f} days")
c4.metric("Longest single wait", f"{kpis['max_days']:,} days")

f1, f2 = st.columns(2)
f1.metric("⚡ Fastest neighborhood (avg)", kpis["fastest_neighborhood"])
f2.metric("🐌 Slowest neighborhood (avg)", kpis["slowest_neighborhood"])

st.divider()

# --------------------------------------------------------------------------- #
# Tabs
# --------------------------------------------------------------------------- #
tab_neigh, tab_type, tab_trend, tab_dist = st.tabs(
    ["🗺️ Neighborhoods", "📋 Permit types", "📈 Trend over time", "📊 Distribution"]
)

with tab_neigh:
    st.subheader("Average approval time by neighborhood")
    st.caption("Bars ranked slowest → fastest. Color encodes borough.")
    by_n = q.approval_by_neighborhood(db_path, min_count=min_count, **filters)
    if by_n.empty:
        st.warning("No neighborhoods meet the current filters and minimum-permit threshold. Try widening the filters or lowering the threshold.")
    else:
        fig = px.bar(
            by_n.sort_values("avg_days"),
            x="avg_days", y="neighborhood", orientation="h", color="borough",
            hover_data={"permits": True, "avg_days": ":.1f"},
            labels={"avg_days": "Avg approval time (days)", "neighborhood": "", "borough": "Borough"},
        )
        fig.update_layout(height=max(420, 22 * len(by_n)), margin=dict(l=10, r=10, t=10, b=10))
        st.plotly_chart(fig, use_container_width=True)

    st.subheader("Average approval time by borough")
    by_b = q.approval_by_borough(db_path, **filters)
    if not by_b.empty:
        fig2 = px.bar(
            by_b, x="borough", y="avg_days", color="borough",
            hover_data={"permits": True},
            labels={"avg_days": "Avg approval time (days)", "borough": ""},
        )
        fig2.update_layout(height=420, showlegend=False, margin=dict(l=10, r=10, t=10, b=10))
        st.plotly_chart(fig2, use_container_width=True)

with tab_type:
    st.subheader("Average approval time by permit type")
    st.caption("Which kinds of work clear quickly, and which drag on?")
    by_t = q.approval_by_permit_type(db_path, **filters)
    if not by_t.empty:
        fig = px.bar(
            by_t.sort_values("avg_days"),
            x="avg_days", y="permit_type", orientation="h",
            color="avg_days", color_continuous_scale="OrRd",
            hover_data={"permits": True},
            labels={"avg_days": "Avg approval time (days)", "permit_type": ""},
        )
        fig.update_layout(height=460, margin=dict(l=10, r=10, t=10, b=10))
        st.plotly_chart(fig, use_container_width=True)
        st.dataframe(by_t, use_container_width=True, hide_index=True)

with tab_trend:
    st.subheader("Approval time trend (by issuance month)")
    st.caption("Average approval time and permit volume over time.")
    trend = q.monthly_trend(db_path, **filters)
    if not trend.empty:
        fig = px.line(
            trend, x="issue_month", y="avg_days", markers=True,
            labels={"avg_days": "Avg approval time (days)", "issue_month": "Month"},
        )
        fig.update_layout(height=420, margin=dict(l=10, r=10, t=10, b=10))
        st.plotly_chart(fig, use_container_width=True)

        fig2 = px.bar(
            trend, x="issue_month", y="permits",
            labels={"permits": "Permits issued", "issue_month": "Month"},
        )
        fig2.update_layout(height=320, margin=dict(l=10, r=10, t=10, b=10))
        st.plotly_chart(fig2, use_container_width=True)

with tab_dist:
    st.subheader("Distribution of approval times")
    st.caption("How approval times are spread (capped at 365 days for readability).")
    dist = q.approval_distribution(db_path, **filters)
    if not dist.empty:
        fig = px.histogram(
            dist, x="approval_days", nbins=60,
            labels={"approval_days": "Approval time (days)"},
        )
        fig.update_layout(height=440, bargap=0.02, margin=dict(l=10, r=10, t=10, b=10))
        st.plotly_chart(fig, use_container_width=True)

st.divider()
with st.expander("📄 View / download the underlying data"):
    st.dataframe(df, use_container_width=True, hide_index=True)
    st.download_button(
        "Download CSV", df.to_csv(index=False).encode("utf-8"),
        file_name="nyc_permits.csv", mime="text/csv",
    )
