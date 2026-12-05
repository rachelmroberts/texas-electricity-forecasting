# Forecasting Texas retail electricity consumption

**Rachel Roberts — ECON 5371, Fall 2026**

Do recorded data center tax certifications improve five-year forecasts of Texas
retail electricity consumption beyond seasonality, weather, and employment?

- [Interactive Quarto dashboard](https://rachelmroberts.github.io/texas-electricity-forecasting/)
- [Final paper](paper/Texas_Electricity_Forecasting.pdf)
- [Presentation](paper/Presentation.pdf)

The dashboard URL is the intended publishing destination; deployment is pending.

## Main findings

The quarterly sample covers 2001 Q1–2026 Q2 (102 quarters). All three models
use log consumption and SARIMA(0,0,0)(0,1,1,4) errors with drift. Model 1 uses
past consumption; Model 2 adds weather and employment; Model 3 also adds cumulative
recorded certifications lagged four quarters.

Model 3 was selected for the final 2026 Q3–2031 Q2 forecast because it had the
lowest recent five-year holdout RMSE: 7.869 million MWh, versus 10.534 for Model 2
and 11.266 for Model 1. This is a 25.3% improvement relative to Model 2.
Annually updated four-quarter forecasts also favored Model 3. Earlier validation
favored Model 1 and used only three overlapping origins. The holdout informed
selection, so it is not an independent final test. Model 3's nominal 95% intervals
covered only 20% of holdout observations; the forecast ranges remain unreliable.
Certifications measure development activity, not operating facilities or a causal
effect of AI. Sales measure energy consumption, not peak demand.

## Folder structure

| Folder | Contents |
| --- | --- |
| `data/raw/` | Available original downloads and supplied registry workbook |
| `data/clean/` | Prepared inputs used in estimation |
| `code/` | Annotated forecasting script |
| `output/` | Saved tables, figures, diagnostics, and forecasts |
| `paper/` | Final paper and presentation PDFs |
| `dashboard/` | Quarto source, browser charts, and rendered HTML |
| `docs/` | Self-contained dashboard for GitHub Pages |

## Software

Analysis environment: Python 3.12.16. Core tested packages:
pandas 3.1.0, NumPy 2.5.4, matplotlib 3.11.2, statsmodels 0.15.0,
SciPy 1.18.1, and openpyxl 3.1.5. `requirements.txt` records all tested Python
package versions. Quarto 1.10.18 renders the dashboard. Dashboard source generation
uses only Python's standard library; viewing the dashboard requires only a browser.

## Replication

Run the following from the repository root, in order. Keep the included historical
inputs unchanged to reproduce the submitted results.

```powershell
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements.txt
$env:MPLBACKEND = "Agg"
.venv/Scripts/python.exe code/texas_forecasting.py
.venv/Scripts/python.exe dashboard/build_dashboard.py
quarto render dashboard
Copy-Item dashboard/index.html docs/index.html
```

On macOS/Linux, use `.venv/bin/python` and set `MPLBACKEND=Agg` before the
analysis command. Copy with `cp dashboard/index.html docs/index.html`.

The analysis script aggregates monthly data, estimates the three models, evaluates
earlier validation and recent holdout accuracy, and writes all results to `output/`.
It may take several minutes. Read `output/model_failures.csv` and
`output/REVIEW_NOTES.txt` after running. The dashboard builder reads those saved
CSVs; rendering embeds the data, scripts, and styles into `dashboard/index.html`.
No Jupyter installation or running application server is needed.

Replication starts from the prepared data included in `data/clean/`; raw-to-clean
workbook assembly and certification deduplication are not automated by the current
scripts. See [data provenance](data/README.md) for the available raw files and gaps.

## Data sources

- [EIA monthly electricity sales](https://www.eia.gov/electricity/data/eia861m/):
  Texas retail sales, MWh, including historical and current workbooks.
- [BLS State and Area Employment](https://www.bls.gov/sae/): Texas total nonfarm
  employment, not seasonally adjusted, series SMU48000000000000001, thousands.
  Original API responses are included in `data/raw/`.
- [NOAA Climate at a Glance](https://www.ncei.noaa.gov/access/monitoring/climate-at-a-glance/):
  statewide Texas temperature and heating/cooling degree days.
- [Texas Comptroller certification registry](https://comptroller.texas.gov/taxes/data-centers/data-center-lists.php):
  supplied snapshot of data center tax certification records.

Monthly electricity and degree days are summed into quarters; employment and
temperature are averaged. Incomplete quarters are excluded. Certification counts
before 2013 Q3 are structural program zeros. The current registry may differ from
information available at past forecast dates. Predictor paths and the four-quarter
lag are assumptions; intervals omit predictor and parameter uncertainty.

## GitHub Pages

In repository **Settings → Pages**, choose **Deploy from a branch**, branch
**main**, folder **/docs**, then save. The publishing folder contains only the
rendered dashboard. Refresh it using the final copy command after every render.

## AI assistance

AI assisted with organization, code review, formatting, the dashboard, and checks
against saved analysis results. The paper contains an AI assistance disclosure.
