# 🏗️ Neighborhood Permit Timeline Explorer

A civic tool that makes **NYC building & business permit approval timelines** legible
for local residents and small business owners. Built with Python + pandas for the date
arithmetic, **SQLite/SQL** for the analytics layer, and **Streamlit + Plotly** for the UI.

> Runs out of the box on realistic **sample data** (no internet needed). Tick a box in
> the sidebar to pull the real **DOB Permit Issuance** dataset from NYC OpenData.

## The core idea
For every permit, **approval time = issuance date − filing date** (in days). The app
aggregates that across neighborhoods, boroughs, and permit types so you can see *where*
and *what kind of work* clears quickly vs. drags on.

## What it shows
- **Neighborhoods tab** — average approval time per neighborhood (ranked), plus a borough summary.
- **Permit types tab** — which kinds of work (New Building, Alteration, Plumbing, …) take longest.
- **Trend tab** — average approval time and permit volume by issuance month.
- **Distribution tab** — histogram of approval times (capped at 365 days for readability).
- **KPIs** — permits in view, average & median approval time, longest single wait, and the
  fastest / slowest neighborhoods by average.

## Data sources
| Source | Used for | Notes |
| --- | --- | --- |
| [DOB Permit Issuance (NYC OpenData)](https://data.cityofnewyork.us/Housing-Development/DOB-Permit-Issuance/ipu4-2q9a/about_data) | Filing & issuance dates, permit type, borough, community district | Socrata JSON API, dataset id `ipu4-2q9a`. **No key required** for modest volumes. |
| [DOB NOW: Build – Approved Permits](https://data.cityofnewyork.us/Housing-Development/DOB-NOW-Build-Approved-Permits/rbx6-tga4/about_data) | (Optional extension) newer DOB NOW filings | Different schema; would need its own cleaner. |
| [311 Service Requests](https://data.cityofnewyork.us/Social-Services/311-Service-Requests-from-2020-to-Present/erm2-nwe9/about_data) | (Optional extension) complaint → resolution timelines | Same approach (close date − created date). |

The live loader pages through the Socrata endpoint, newest issuance first:
```
https://data.cityofnewyork.us/resource/ipu4-2q9a.json
```
For higher rate limits, get a free Socrata app token and set it before running:
```bash
export SODA_APP_TOKEN="your_token_here"   # Windows: set SODA_APP_TOKEN=your_token_here
```

> **Neighborhoods:** NYC permits carry a **Community District** code, not a neighborhood
> name. `data_loader.py` maps the most recognizable districts to neighborhood names
> (`NEIGHBORHOODS`); unmapped codes fall back to "`<Borough> CD <n>`". Edit that map to
> taste. The **permit type** codes (EW, PL, NB, …) are likewise mapped to friendly labels
> via `PERMIT_TYPE_LABELS`.

> **Average vs. median:** the brief asks for *average* approval times, so the SQL uses
> `AVG(...)`. Because permit times are right-skewed (a few huge waits), the app also shows
> the **median** (computed in pandas, since SQLite has no `MEDIAN()`), which is often the
> more honest "typical" number.

## Run it
```bash
cd 02-neighborhood-permit-timeline-explorer
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```
Then open the URL Streamlit prints (usually http://localhost:8501).

## Files
- `data_loader.py` — DOB Socrata fetch + cleaning, approval-day math, neighborhood/type maps, sample-data generator.
- `database.py` — loads the dataframe into SQLite (dates stored as `YYYY-MM-DD` strings) and runs parameterised SQL.
- `queries.py` — all analytics as SQL (by neighborhood, borough, permit type, monthly trend, distribution).
- `app.py` — the Streamlit UI (sidebar filters for borough, permit type, date range, and min-permits threshold).

## Ideas to extend
- Add a choropleth map of average approval time by community district (NYC CD GeoJSON).
- Join 311 data to compare permit vs. complaint resolution times.
- Break out filing→issuance into sub-stages if a dataset with intermediate timestamps is used.
