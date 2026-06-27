# NYC Civic Data Projects

Three interactive data dashboards exploring New York City public data. Each is a
self-contained app that follows the same recipe from the project brief:

> **Python + pandas** to aggregate/clean data → **SQL (SQLite)** for the analytics
> layer → an **interactive visualization UI**.

The UI here is built with **Streamlit + Plotly** (Python-only, runs locally, easy
to push to GitHub). If you'd prefer a React/no-code front end, **Lovable** is a
fine alternative — the pandas + SQL layers in each project would feed it the same way.

| # | Project | What it answers | Primary data |
| --- | --- | --- | --- |
| 1 | [**NYC Job Market Skills Dashboard**](./01-nyc-job-market-skills-dashboard) | Which industries, skills, and wages are in demand across the five boroughs? | [BLS QCEW](https://www.bls.gov/cew/) |
| 2 | [**Neighborhood Permit Timeline Explorer**](./02-neighborhood-permit-timeline-explorer) | How long do building/business permits take to approve, by neighborhood? | [DOB Permit Issuance](https://data.cityofnewyork.us/Housing-Development/DOB-Permit-Issuance/ipu4-2q9a/about_data) |
| 3 | [**Cost-of-Living Trend Analyzer**](./03-cost-of-living-trend-analyzer) | How are housing, food, and transportation costs shifting over time and across regions? | [BLS CPI](https://www.bls.gov/cpi/) |

## Run any project

Every project works **offline out of the box** on realistic sample data, and has a
sidebar toggle to pull the **real live dataset** instead.

```bash
cd 01-nyc-job-market-skills-dashboard      # or 02-… / 03-…
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

Each project shares the same file layout:

```
data_loader.py   # fetch live data (real public API) + deterministic sample fallback + cleaning
database.py      # load the cleaned dataframe into SQLite, run parameterised SQL
queries.py       # the analytics, written as SQL
app.py           # the Streamlit + Plotly dashboard
README.md        # project-specific docs, data sources, and caveats
data/            # local DB / CSV cache (git-ignored)
```

## Design notes
- **Real APIs + offline fallback.** Each `data_loader` hits a genuine public API
  (BLS QCEW, NYC Socrata, BLS CPI). If there's no internet or a request fails, it
  falls back to a seeded synthetic dataset so the app always runs and demos cleanly.
- **Genuine SQL.** The cleaned data is loaded into SQLite and the analytics run as
  parameterised SQL (`pd.read_sql_query`), per the brief — not just pandas groupbys.
  A couple of inherently-relative calculations (median, index rebasing) are done in
  pandas where SQLite lacks the function; this is called out in each project's README.
- **Honest sample data.** Synthetic data is shaped to look realistic but is clearly
  labeled as sample in the UI; switch on the live toggle for real numbers.

## Tech
Python 3 · pandas · SQLite · Streamlit · Plotly · requests

---
*Project topics from The Knowledge House. Data from the U.S. Bureau of Labor
Statistics and NYC OpenData.*
