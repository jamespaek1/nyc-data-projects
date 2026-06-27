"""
app.py - Cost-of-Living Trend Analyzer
======================================
Interactive Streamlit dashboard for renters and policymakers to track shifts in
housing, food, and transportation costs over time and compare regions on an
equal footing, built on BLS CPI data (with an offline sample fallback).
Run with:  streamlit run app.py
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

st.set_page_config(page_title="Cost-of-Living Trend Analyzer", page_icon="📈", layout="wide")


@st.cache_resource(show_spinner=False)
def load_everything(use_live: bool, regions_key: tuple, categories_key: tuple,
                    start_year: int, end_year: int):
    """Load CPI data, build the SQLite DB, return (df, source, db_path).
    Cached so the (slow) live BLS fetch only runs once per selection."""
    os.makedirs(DATA_DIR, exist_ok=True)
    df, source = dl.get_costofliving_data(
        use_live=use_live, regions=list(regions_key),
        categories=list(categories_key), start_year=start_year, end_year=end_year,
    )
    db_path = os.path.join(DATA_DIR, f"cpi_{source}.db")
    db.build_database(df, db_path)
    return df, source, db_path


# --------------------------------------------------------------------------- #
# Sidebar controls
# --------------------------------------------------------------------------- #
st.sidebar.title("⚙️ Controls")
use_live = st.sidebar.checkbox(
    "Use live BLS data (needs internet)",
    value=False,
    help="Pulls CPI-U series from the BLS API. Set a BLS_API_KEY env var for "
         "higher limits. Falls back to sample data automatically if it fails.",
)

avail_regions = list(dl.REGIONS.keys())
avail_categories = list(dl.CATEGORIES.keys())

sel_regions = st.sidebar.multiselect(
    "Regions", avail_regions, default=dl.DEFAULT_REGIONS,
    help="Metro areas (plus the U.S. city average) to compare.",
)
if not sel_regions:
    sel_regions = dl.DEFAULT_REGIONS

sel_categories = st.sidebar.multiselect(
    "Spending categories", avail_categories, default=avail_categories,
)
if not sel_categories:
    sel_categories = avail_categories

year_lo, year_hi = st.sidebar.select_slider(
    "Year range", options=list(range(dl.DEFAULT_START_YEAR, dl.DEFAULT_END_YEAR + 1)),
    value=(dl.DEFAULT_START_YEAR, dl.DEFAULT_END_YEAR),
)

with st.spinner("Loading CPI data and building the database…"):
    df, source, db_path = load_everything(
        use_live, tuple(sel_regions), tuple(sel_categories), dl.DEFAULT_START_YEAR, dl.DEFAULT_END_YEAR,
    )

# Base year + focus category depend on what actually loaded.
base_year = st.sidebar.selectbox(
    "Index base year (= 100)", list(range(year_lo, year_hi + 1)),
    index=0,
    help="Re-expresses every region's CPI as an index where this year = 100, so "
         "regions starting at different price levels can be compared directly.",
)
loaded_categories = q.all_categories(db_path)
focus_category = st.sidebar.selectbox("Focus category (for trend & YoY)", loaded_categories)

filters = dict(regions=sel_regions, categories=sel_categories,
               start_year=year_lo, end_year=year_hi)

# --------------------------------------------------------------------------- #
# Header + data-source banner
# --------------------------------------------------------------------------- #
st.title("📈 Cost-of-Living Trend Analyzer")
st.caption("Track shifts in housing, food, and transportation costs over time, and compare regions on an equal footing.")

if source == "live":
    st.success("Showing **live** CPI-U data from the BLS API.")
else:
    st.info("Showing **sample** data so the app runs offline. Tick *Use live BLS data* in the sidebar to pull the real dataset.")

# --------------------------------------------------------------------------- #
# Shared computations (SQL aggregate -> pandas normalize)
# --------------------------------------------------------------------------- #
annual = q.annual_index(db_path, **filters)
indexed = dl.rebase_index(annual, base_year=base_year)
yoy = dl.add_yoy(annual)
cum = q.cumulative_change(db_path, **filters)

# --------------------------------------------------------------------------- #
# KPI row (focus category)
# --------------------------------------------------------------------------- #
cum_focus = cum[cum["category"] == focus_category].sort_values("pct_change", ascending=False)
c1, c2, c3, c4 = st.columns(4)
c1.metric("Regions compared", len(sel_regions))
c2.metric("Years covered", f"{year_lo}–{year_hi}")
if not cum_focus.empty:
    top = cum_focus.iloc[0]
    bot = cum_focus.iloc[-1]
    c3.metric(f"⬆️ Biggest {focus_category.lower()} rise",
              top["region"], f"+{top['pct_change']:.1f}%")
    c4.metric(f"⬇️ Smallest {focus_category.lower()} rise",
              bot["region"], f"+{bot['pct_change']:.1f}%")

st.divider()

# --------------------------------------------------------------------------- #
# Tabs
# --------------------------------------------------------------------------- #
tab_trend, tab_yoy, tab_compare, tab_cats, tab_data = st.tabs(
    ["📊 Indexed trend", "🔁 Year-over-year", "⚖️ Region comparison", "🧺 Category mix", "📄 Data"]
)

with tab_trend:
    st.subheader(f"{focus_category}: cost index over time (base {base_year} = 100)")
    st.caption("Each line is a region. Because everything is rebased to the base year, "
               "the lines show *relative* cost growth, not absolute price levels.")
    sub = indexed[indexed["category"] == focus_category]
    if sub.empty:
        st.warning("No data for this selection.")
    else:
        fig = px.line(sub, x="year", y="index_value", color="region", markers=True,
                      labels={"index_value": f"Cost index ({base_year}=100)", "year": "Year", "region": "Region"})
        fig.update_layout(height=480, margin=dict(l=10, r=10, t=10, b=10))
        st.plotly_chart(fig, use_container_width=True)

with tab_yoy:
    st.subheader(f"{focus_category}: year-over-year change (%)")
    st.caption("How fast costs rose each year. The 2021–2022 inflation surge is usually visible here.")
    sub = yoy[(yoy["category"] == focus_category) & yoy["yoy_pct"].notna()]
    if not sub.empty:
        fig = px.bar(sub, x="year", y="yoy_pct", color="region", barmode="group",
                     labels={"yoy_pct": "YoY change (%)", "year": "Year", "region": "Region"})
        fig.update_layout(height=460, margin=dict(l=10, r=10, t=10, b=10))
        st.plotly_chart(fig, use_container_width=True)

with tab_compare:
    st.subheader("Compare regions against a baseline")
    base_region = st.selectbox("Baseline region", sel_regions,
                               index=sel_regions.index("U.S. city average") if "U.S. city average" in sel_regions else 0)
    cmp_category = st.selectbox("Category to compare", loaded_categories,
                                index=loaded_categories.index(focus_category) if focus_category in loaded_categories else 0)
    ratio = dl.region_ratio(indexed, base_region=base_region)
    sub = ratio[ratio["category"] == cmp_category]
    if not sub.empty:
        st.caption(f"Cost index relative to **{base_region}** (base region = 1.0). "
                   f"Above 1.0 means {cmp_category.lower()} costs grew faster than {base_region} since {base_year}.")
        fig = px.line(sub, x="year", y="ratio_vs_base", color="region", markers=True,
                      labels={"ratio_vs_base": f"Ratio vs {base_region}", "year": "Year", "region": "Region"})
        fig.add_hline(y=1.0, line_dash="dash", line_color="gray")
        fig.update_layout(height=460, margin=dict(l=10, r=10, t=10, b=10))
        st.plotly_chart(fig, use_container_width=True)

        latest_yr = sub["year"].max()
        st.markdown(f"**Ratio in {latest_yr}:**")
        st.dataframe(
            sub[sub["year"] == latest_yr][["region", "index_value", "ratio_vs_base"]]
            .sort_values("ratio_vs_base", ascending=False),
            use_container_width=True, hide_index=True,
        )

with tab_cats:
    st.subheader("Category mix within a region")
    one_region = st.selectbox("Region", sel_regions)
    sub = indexed[indexed["region"] == one_region]
    if not sub.empty:
        st.caption(f"How each spending category's cost index has moved in {one_region} (base {base_year} = 100). "
                   "Useful for seeing whether housing, food, or transportation is driving the squeeze.")
        fig = px.line(sub, x="year", y="index_value", color="category", markers=True,
                      labels={"index_value": f"Cost index ({base_year}=100)", "year": "Year", "category": "Category"})
        fig.update_layout(height=460, margin=dict(l=10, r=10, t=10, b=10))
        st.plotly_chart(fig, use_container_width=True)

with tab_data:
    st.markdown("**Annual-average CPI with index & YoY**")
    table = indexed.merge(yoy[["region", "category", "year", "yoy_pct"]],
                          on=["region", "category", "year"], how="left")
    st.dataframe(table, use_container_width=True, hide_index=True)
    st.download_button(
        "Download CSV (monthly raw)", df.to_csv(index=False).encode("utf-8"),
        file_name="cost_of_living_cpi.csv", mime="text/csv",
    )
