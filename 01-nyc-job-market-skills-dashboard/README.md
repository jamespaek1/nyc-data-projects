# 📊 NYC Job Market Skills Dashboard

An interactive dashboard that identifies high-demand **skills, industries, and wages**
across New York City's five boroughs. Built with Python + pandas for data aggregation,
**SQLite/SQL** for the analytics layer, and **Streamlit + Plotly** for the UI.

> Runs out of the box on realistic **sample data** (no internet needed). Tick a box in
> the sidebar to pull the real **BLS QCEW** dataset.

## What it shows
- **Industries tab** — top industries by employment, and a wage-vs-employment bubble chart.
- **Boroughs tab** — employment by borough and multi-industry trend lines over time.
- **Skills tab** — skills ranked by a demand index derived from the employment of the
  industries that hire for them.
- **Growth tab** — percent change in employment per industry across the year range.

## Data sources
| Source | Used for | Notes |
| --- | --- | --- |
| [BLS Quarterly Census of Employment and Wages (QCEW)](https://www.bls.gov/cew/) | Borough-level (county) industry employment & wages | Open API, **no key required**. Pulled per county FIPS for the 5 boroughs. |
| [Occupational Employment & Wage Statistics (OEWS)](https://catalog.data.gov/dataset/occupational-employment-statistics) | (Optional extension) occupation-level detail | Metro-level; see "Skills methodology" below. |
| [NY Fed Early Benchmarked Employment](https://www.newyorkfed.org/research/regional_economy/early-benchmarked-employment) | (Optional extension) recent NY State employment | |

The live loader hits the QCEW open endpoint, one CSV per borough per year:
```
https://data.bls.gov/cew/data/api/{year}/a/area/{county_fips}.csv
```
FIPS codes: Bronx `36005`, Brooklyn `36047`, Manhattan `36061`, Queens `36081`, Staten Island `36085`.

> **QCEW note:** the cleaner filters to *private ownership* (`own_code = 5`) at the
> NAICS-sector aggregation level (`agglvl_code = 74`). If a future data vintage changes
> these codes, adjust `SECTOR_AGGLVL` / `PRIVATE_OWN_CODE` in `data_loader.py`. The
> sample-data path is unaffected.

## Skills methodology (read this!)
There is no single public dataset of "skills in demand by borough." This project uses a
**curated industry → skill crosswalk** (`SKILLS_CROSSWALK` in `data_loader.py`): each
skill is tagged with the industries that hire for it and an intensity weight, and its
**demand index** is the employment of those industries × the weights, scaled 0–100.
A production version would join [O*NET](https://www.onetcenter.org/database.html)
occupation→skill data with OEWS staffing patterns. The crosswalk is intentionally
transparent and editable.

## Run it
```bash
cd 01-nyc-job-market-skills-dashboard
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```
Then open the URL Streamlit prints (usually http://localhost:8501).

## Files
- `data_loader.py` — QCEW fetch + cleaning, sample-data generator, skills crosswalk.
- `database.py` — loads the dataframe into SQLite and runs parameterised SQL.
- `queries.py` — all analytics as SQL (top industries, trends, growth, wage-vs-employment).
- `app.py` — the Streamlit UI.

## Ideas to extend
- Add OEWS occupation data and replace the curated crosswalk with O*NET skills.
- Add a borough map (Plotly choropleth) using NYC borough GeoJSON.
- Pull quarterly (not just annual) data for finer trends.
