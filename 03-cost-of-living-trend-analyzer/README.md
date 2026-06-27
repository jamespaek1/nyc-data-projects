# 📈 Cost-of-Living Trend Analyzer

A comparison tool for **renters and policymakers** to track shifts in **housing,
food, and transportation** costs over time, and compare regions on an equal
footing. Built with Python + pandas for normalization, **SQLite/SQL** for the
analytics layer, and **Streamlit + Plotly** for the UI.

> Runs out of the box on realistic **sample data** (no internet needed). Tick a box in
> the sidebar to pull the real **BLS Consumer Price Index (CPI-U)** data.

## The core idea
Different cities start at very different absolute price levels, so comparing raw
CPI numbers is misleading. This tool **rebases** every region's CPI to an index
where a chosen base year = 100, so you compare *relative* cost growth. It also
computes **year-over-year** change and **region-vs-region ratios**.

## What it shows
- **Indexed trend** — each region's cost index over time for a chosen category (base year = 100).
- **Year-over-year** — % change per year (the 2021–22 inflation surge stands out).
- **Region comparison** — every region's index relative to a baseline region (e.g. "is NY housing rising faster than the U.S. average?").
- **Category mix** — within one region, how housing vs. food vs. transportation have moved.
- **KPIs** — biggest and smallest cumulative riser for the focus category.

## Data sources
| Source | Used for | Notes |
| --- | --- | --- |
| [BLS Consumer Price Index (CPI-U)](https://www.bls.gov/cpi/) via the [BLS public API](https://www.bls.gov/developers/api_signature_v2.htm) | Cost index by metro area & spending category | Open API. Works keyless for small pulls; set `BLS_API_KEY` for higher limits. |
| [HUD Fair Market Rents](https://www.huduser.gov/portal/datasets/fmr.html) | (Optional extension) rent levels by area | Good for an absolute-rent companion view. |
| [NYC Housing & Vacancy Survey](https://www.nyc.gov/site/hpd/about/research.page) | (Optional extension) NYC-specific housing detail | |

CPI series IDs follow the pattern `CUUR{area}{item}` (e.g. `CUUR0000SA0` =
U.S. city average, all items). The area/item codes are in `bls_api.py`.

> ⚠️ **Verify live series before trusting them.** BLS periodically revises its
> geographic-area sampling, and **not every metro publishes every category every
> month**. The codes in `bls_api.py` are the commonly used ones, but confirm
> availability for your regions/years using the BLS series-ID lookup:
> <https://data.bls.gov/cgi-bin/surveymost?cu>. Series that BLS doesn't publish are
> simply skipped. The **sample-data mode does not depend on any of this** and always works.

> To use the live path with a key:
> ```bash
> export BLS_API_KEY="your_key_here"   # Windows: set BLS_API_KEY=your_key_here
> ```
> Get a free key at <https://data.bls.gov/registrationEngine/>.

## Run it
```bash
cd 03-cost-of-living-trend-analyzer
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```
Then open the URL Streamlit prints (usually http://localhost:8501).

## Files
- `bls_api.py` — BLS API client (v2 with key / v1 without), region & category code catalog.
- `data_loader.py` — live fetch + sample generator, **plus the pandas normalization** (`annual_average`, `rebase_index`, `add_yoy`, `region_ratio`).
- `database.py` — loads the tidy CPI frame into SQLite and runs parameterised SQL.
- `queries.py` — SQL aggregations (annual averages, latest values, cumulative change).
- `app.py` — the Streamlit UI (region/category/year/base-year controls).

## A note on the sample data
The offline sample reproduces the *shape* of recent U.S. inflation (including the
2021–22 surge) and applies region cost-level multipliers, so the demo looks
realistic. The exact divergence between metros is illustrative, not a forecast —
switch to live BLS data for real figures.

## Ideas to extend
- Add HUD Fair Market Rents for an absolute-dollar rent view alongside the index.
- Add a "salary needed to keep pace" calculator from a base year and income.
- Pull more metros and let users build custom region baskets.
