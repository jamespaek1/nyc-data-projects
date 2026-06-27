"""
app.py - NYC Job Market Skills Dashboard
========================================
Interactive Streamlit dashboard that surfaces high-demand industries, skills, and
wage patterns across NYC's five boroughs, built on BLS QCEW data (with an offline
sample fallback). Run with:  streamlit run app.py
"""

from __future__ import annotations

import os

import pandas as pd
import plotly.express as px
import streamlit as st

import data_loader as dl
import database as db
import queries as q

DATA_DIR = os.path.join(os.path.dirname(__file__), "data")
DEFAULT_YEARS = tuple(range(2019, 2025))

st.set_page_config(page_title="NYC Job Market Skills Dashboard", page_icon="📊", layout="wide")


@st.cache_resource(show_spinner=False)
def load_everything(use_live: bool, years_key: tuple):
    """Load + clean data, build the SQLite DB, and return (df, source, db_path).
    Cached so the (slow) live fetch only runs once per source."""
    os.makedirs(DATA_DIR, exist_ok=True)
    df, source = dl.get_employment_data(use_live=use_live, years=list(years_key))
    db_path = os.path.join(DATA_DIR, f"jobs_{source}.db")
    db.build_database(df, db_path)
    return df, source, db_path


# --------------------------------------------------------------------------- #
# Sidebar controls
# --------------------------------------------------------------------------- #
st.sidebar.title("⚙️ Controls")
use_live = st.sidebar.checkbox(
    "Use live BLS data (needs internet)",
    value=False,
    help="Pulls QCEW annual data for all five boroughs. Slower; falls back to "
         "sample data automatically if the request fails.",
)

with st.spinner("Loading data and building the database…"):
    df, source, db_path = load_everything(use_live, DEFAULT_YEARS)

years = q.available_years(db_path)
all_boroughs = q.boroughs(db_path)

year = st.sidebar.selectbox("Year", years, index=len(years) - 1)
selected_boroughs = st.sidebar.multiselect("Boroughs", all_boroughs, default=all_boroughs)
if not selected_boroughs:
    selected_boroughs = all_boroughs

# --------------------------------------------------------------------------- #
# Header + data-source banner
# --------------------------------------------------------------------------- #
st.title("📊 NYC Job Market Skills Dashboard")
st.caption("High-demand skills, industries, and wages across NYC industries and boroughs.")

if source == "live":
    st.success("Showing **live** BLS QCEW data.")
else:
    st.info("Showing **sample** data so the app runs offline. Tick *Use live BLS data* in the sidebar to pull the real dataset.")

# --------------------------------------------------------------------------- #
# KPI row
# --------------------------------------------------------------------------- #
kpis = q.summary_kpis(db_path, year, selected_boroughs)
c1, c2, c3, c4 = st.columns(4)
c1.metric("Total private employment", f"{kpis['total_employment']:,}")
c2.metric("Industries tracked", kpis["industries"])
c3.metric("Avg weekly wage", f"${kpis['avg_weekly_wage']:,}")
c4.metric("Top industry", kpis["top_industry"])

st.divider()

# --------------------------------------------------------------------------- #
# Tabs
# --------------------------------------------------------------------------- #
tab_ind, tab_boro, tab_skills, tab_growth = st.tabs(
    ["🏭 Industries", "🗺️ Boroughs", "🧠 Skills", "📈 Growth"]
)

with tab_ind:
    st.subheader(f"Top industries by employment — {year}")
    top = q.top_industries(db_path, year, selected_boroughs, limit=12)
    fig = px.bar(
        top.sort_values("employment"),
        x="employment", y="industry", orientation="h",
        color="avg_weekly_wage", color_continuous_scale="Viridis",
        labels={"employment": "Employment", "industry": "", "avg_weekly_wage": "Avg weekly wage ($)"},
    )
    fig.update_layout(height=480, margin=dict(l=10, r=10, t=10, b=10))
    st.plotly_chart(fig, use_container_width=True)

    st.subheader("Wage vs. employment")
    st.caption("Bubble size = employment. Top-right = large, high-paying sectors.")
    wve = q.wage_vs_employment(db_path, year, selected_boroughs)
    fig2 = px.scatter(
        wve, x="employment", y="avg_weekly_wage", size="employment",
        color="industry", hover_name="industry", size_max=55,
        labels={"employment": "Employment", "avg_weekly_wage": "Avg weekly wage ($)"},
    )
    fig2.update_layout(height=460, showlegend=False, margin=dict(l=10, r=10, t=10, b=10))
    st.plotly_chart(fig2, use_container_width=True)

with tab_boro:
    st.subheader(f"Employment by borough — {year}")
    bb = q.borough_breakdown(db_path, year)
    fig = px.bar(bb, x="borough", y="employment", color="borough",
                 labels={"employment": "Employment", "borough": ""})
    fig.update_layout(height=420, showlegend=False, margin=dict(l=10, r=10, t=10, b=10))
    st.plotly_chart(fig, use_container_width=True)

    st.subheader("Employment trend over time")
    industries_all = sorted(df["industry"].unique())
    default_inds = q.top_industries(db_path, year, selected_boroughs, limit=4)["industry"].tolist()
    chosen = st.multiselect("Industries to plot", industries_all, default=default_inds)
    trend = q.employment_trend(db_path, selected_boroughs, chosen or default_inds)
    # Re-query per industry for a multi-line view:
    rows = []
    for ind in (chosen or default_inds):
        t = q.employment_trend(db_path, selected_boroughs, [ind])
        t["industry"] = ind
        rows.append(t)
    trend_long = pd.concat(rows, ignore_index=True) if rows else trend
    fig2 = px.line(trend_long, x="year", y="employment", color="industry", markers=True,
                   labels={"employment": "Employment", "year": "Year"})
    fig2.update_layout(height=440, margin=dict(l=10, r=10, t=10, b=10))
    st.plotly_chart(fig2, use_container_width=True)

with tab_skills:
    st.subheader(f"Most in-demand skills — {year}")
    st.caption(
        "Demand index = employment of the industries that hire for each skill, "
        "weighted by how heavily they use it (curated industry→skill crosswalk; "
        "see README for methodology)."
    )
    skills = dl.compute_skill_demand(df, year=year, boroughs=selected_boroughs)
    fig = px.bar(
        skills.sort_values("demand_index"),
        x="demand_index", y="skill", orientation="h", color="category",
        labels={"demand_index": "Demand index (0–100)", "skill": "", "category": "Category"},
    )
    fig.update_layout(height=620, margin=dict(l=10, r=10, t=10, b=10))
    st.plotly_chart(fig, use_container_width=True)
    st.dataframe(skills, use_container_width=True, hide_index=True)

with tab_growth:
    st.subheader(f"Industry employment growth — {years[0]} → {years[-1]}")
    growth = q.industry_growth(db_path, years[0], years[-1], selected_boroughs)
    fig = px.bar(
        growth.sort_values("pct_change"),
        x="pct_change", y="industry", orientation="h",
        color="pct_change", color_continuous_scale="RdYlGn", color_continuous_midpoint=0,
        labels={"pct_change": "% change in employment", "industry": ""},
    )
    fig.update_layout(height=520, margin=dict(l=10, r=10, t=10, b=10))
    st.plotly_chart(fig, use_container_width=True)
    st.dataframe(growth, use_container_width=True, hide_index=True)

st.divider()
with st.expander("📄 View / download the underlying data"):
    st.dataframe(df, use_container_width=True, hide_index=True)
    st.download_button(
        "Download CSV", df.to_csv(index=False).encode("utf-8"),
        file_name="nyc_employment.csv", mime="text/csv",
    )
