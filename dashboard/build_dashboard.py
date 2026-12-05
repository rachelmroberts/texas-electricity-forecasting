"""Build the Quarto dashboard source from saved analysis results.

Inputs: ../Output CSV tables. Outputs: index.qmd and charts.html here.
Run after Data/texas_forecasting.py, then run `quarto render dashboard`.
Uses Python's standard library; it does not refit or alter any models.
"""
from pathlib import Path
import csv
import html
import json

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / 'output'


def read(name):
    """Read a saved CSV and convert numeric fields for browser charts."""
    with (OUT / name).open(encoding='utf-8-sig', newline='') as file:
        rows = list(csv.DictReader(file))
    for row in rows:
        for key, value in row.items():
            try:
                row[key] = float(value) if value else None
            except (ValueError, TypeError):
                pass
    return rows


def table(headers, rows):
    """Produce an accessible HTML table with escaped cell values."""
    esc = lambda value: html.escape(str(value))
    return '<div class="table-wrap"><table><thead><tr>' + ''.join(
        '<th scope="col">' + esc(x) + '</th>' for x in headers
    ) + '</tr></thead><tbody>' + ''.join(
        '<tr>' + ''.join('<td>' + esc(x) + '</td>' for x in row) + '</tr>'
        for row in rows
    ) + '</tbody></table></div>'


data = {name: read(file) for name, file in {
    'quarterly': 'quarterly_data.csv', 'forecast': 'final_forecast.csv',
    'scenarios': 'data_center_scenario_forecasts.csv', 'holdout': 'holdout_scores.csv',
    'rolling': 'recent_rolling_scores.csv', 'validation': 'validation_ranking.csv',
    'diagnostics': 'model_diagnostics.csv', 'coefficients': 'final_coefficients.csv',
}.items()}
names = ['SARIMA with drift', 'Weather employment SARIMAX',
         'Weather employment certifications SARIMAX']
label = {name: f'Model {i+1}' for i, name in enumerate(names)}
h = {r['model']: r for r in data['holdout']}
r = {r['model']: r for r in data['rolling']}
gain = 100 * (1 - h[names[2]]['RMSE'] / h[names[1]]['RMSE'])
recent_gain = 100 * (1 - r[names[2]]['RMSE'] / r[names[1]]['RMSE'])
scores = table(['Model', 'MAE (million MWh)', 'RMSE (million MWh)',
                'Mean error (million MWh)', '95% coverage'], [
    [label[x], f"{h[x]['MAE']/1e6:.3f}", f"{h[x]['RMSE']/1e6:.3f}",
     f"{h[x]['mean_error_actual_minus_forecast']/1e6:.3f}", f"{h[x]['coverage95']:.0%}"] for x in names])
diagnostics = table(['Training fit', 'Converged', 'Ljung–Box p (lag 8)',
                     'Ljung–Box p (lag 12)', 'Jarque–Bera p'], [
    [label[x['model']], x['converged'], f"{x['LB_p8']:.3f}", f"{x['LB_p12']:.3f}",
     f"{x['normality_p']:.3f}"] for x in data['diagnostics']])
param_names = ['Drift / intercept', 'Cooling degree days', 'Heating degree days',
               'Log employment', 'Certifications, lagged four quarters',
               'Seasonal MA (lag 4)', 'Innovation variance']
coefficients = table(['Full-sample Model 3 parameter', 'Estimate', 'Standard error'], [
    [name, f"{x['coefficient']:.5f}", f"{x['standard_error']:.5f}"]
    for name, x in zip(param_names, data['coefficients'])])

qmd = '''---
title: "Forecasting Texas Electricity Consumption"
author: "Rachel Roberts | ECON 5371 | Fall 2026"
---

# Data

## Row

::: {.card title="The research question"}
Can recorded data center tax certifications improve five-year forecasts of Texas retail electricity consumption beyond seasonality, weather, and employment?

<div class="metrics"><div class="metric"><strong>102 quarters</strong><span>2001 Q1–2026 Q2</span></div><div class="metric"><strong>Model 3</strong><span>Selected for the final forecast</span></div><div class="metric"><strong>GAIN%</strong><span>Lower recent five-year RMSE than Model 2</span></div></div>

Retail sales measure energy consumption in MWh, rather than peak demand. Certifications represent recorded development activity; they do not measure operating facilities or AI electricity use.
:::

## Row

::: {.card title="Raw and transformed electricity series"}
<div class="chart-controls"><label for="series-choice">Show series</label><select id="series-choice"><option value="total_sales_mwh">Retail consumption (million MWh)</option><option value="ln_sales">Natural log of consumption</option><option value="d4_ln_sales">Seasonal log difference</option><option value="cumulative_certified_projects">Cumulative recorded certifications</option></select></div>
<div id="series-chart" class="interactive-chart"></div>

Hover over a chart to inspect a quarter. Seasonal log differences compare each quarter with the same quarter one year earlier; multiply by 100 for an approximate annual percentage change. The first four differences are unavailable.

Monthly sales and degree days were summed within each quarter; employment and temperature were averaged. Only complete quarters were retained. Pre-2013 Q3 certification counts are program-related zeros, not evidence that Texas had no data centers.
:::

# Model comparison

## Row

::: {.card title="Why Model 3 was selected"}
Model 1 uses past consumption. Model 2 adds weather and employment. **Model 3 adds cumulative certifications lagged four quarters.** All share SARIMA(0,0,0)(0,1,1,4) errors with drift and use log consumption.

Model 3 has the lowest recent five-year holdout RMSE: **7.869 million MWh**, versus 10.534 for Model 2 and 11.266 for Model 1. The five-year horizon matches the final forecasting task. It also has the lowest annually updated four-quarter RMSE, improving on Model 2 by RECENT_GAIN%.

<div class="dashboard-note caution">Model 1 won the earlier validation comparison. Only three overlapping validation origins were available. The recent holdout informed model selection and was inspected during development, so it is not an independent final test. The annually updated exercise covers the same recent years and a different horizon.</div>
:::

## Row

::: {.card title="Compare forecast accuracy"}
<div class="chart-controls"><label for="evaluation-choice">Evaluation</label><select id="evaluation-choice"><option value="holdout">Fixed-origin five-year holdout</option><option value="rolling">Annually updated four-quarter forecasts</option><option value="validation">Earlier training validation</option></select></div>
<div id="comparison-chart" class="interactive-chart"></div>
<p id="evaluation-note"></p>

Lower RMSE indicates more accurate point forecasts. These exercises use different forecast horizons and information sets; compare models within an exercise.
:::

## Row

::: {.card title="Five-year holdout: 2021 Q3–2026 Q2"}
SCORES_TABLE

Each model was fitted through 2021 Q2 and forecast 20 quarters. Positive mean error (actual minus forecast) indicates underprediction. Model 3 reduced the average shortfall but did not eliminate it.
:::

# Forecasts

## Row

::: {.card title="Model 3: the next five years"}
Model 3 was refitted on all 102 quarters through 2026 Q2 to forecast **2026 Q3–2031 Q2**. Its central scenario continues the recent certification pace.

<div class="chart-controls"><label for="scenario-choice">Certification path</label><select id="scenario-choice"><option value="Recent certification pace">Recent pace (central forecast)</option><option value="No new certifications">No new certifications</option><option value="Twice recent certification pace">Twice the recent pace</option><option value="all">Compare all three paths</option></select><label><input type="checkbox" id="show-interval" checked> Show conditional 95% interval</label></div>
<div id="forecast-chart" class="interactive-chart"></div>
<p id="scenario-note"></p>

<div class="dashboard-note caution"><strong>Point forecasts improved; uncertainty ranges remain unreliable.</strong> Model 3's nominal 95% intervals covered only 4 of 20 recent holdout observations (20%). Displayed intervals condition on assumed predictor paths and estimated parameters; they omit predictor uncertainty, parameter uncertainty, and unexpected future breaks.</div>
:::

## Row

::: {.card title="What the scenarios assume"}
- Weather repeats quarterly averages from the preceding ten years.
- Employment follows an estimated log trend and quarterly pattern.
- Recent certification pace is the trailing-eight-quarter average of new certifications. The other paths use zero or twice this pace.
- Cumulative counts are lagged four quarters. The first forecast year therefore uses already observed counts; the four-quarter lag is an assumption about timing.

No new certifications retains the existing cumulative count; it does not mean facilities close. Scenario probabilities have not been estimated. Higher certification forecasts describe a predictive association, not a causal effect of AI or data centers.
:::

# Diagnostics & sources

## Row

::: {.card title="Residual checks on the training sample"}
DIAGNOSTICS_TABLE

At the 5% level, these tests did not reject absence of autocorrelation at lags 8 and 12 or residual normality. Passing these checks does not establish future forecast accuracy or reliable prediction intervals. All three training fits converged.
:::

## Row

::: {.card title="Selected Model 3 parameters: full sample"}
COEFFICIENTS_TABLE

Predictors were centered and standardized within each estimation sample. Their estimates refer to a one-standard-deviation change in the predictor, in log consumption units; the certification coefficient is not an effect per facility. Cooling and heating degree days were initially divided by 1,000 and certifications by 100 before standardization. The intercept is the seasonal-difference drift term.

The full-sample lag-one Ljung–Box p-value was about 0.06. This uses a different sample and lag from the training table above.
:::

## Row

::: {.card title="Data sources and limitations"}
- [EIA: retail electricity sales](https://www.eia.gov/electricity/data/eia861m/) — monthly Texas sales, MWh.
- [BLS: State and Area Employment](https://www.bls.gov/sae/) — Texas total nonfarm employment, not seasonally adjusted, series SMU48000000000000001, thousands.
- [NOAA: Climate at a Glance](https://www.ncei.noaa.gov/access/monitoring/climate-at-a-glance/) — Texas statewide heating and cooling degree days and temperature.
- [Texas Comptroller: data center registry](https://comptroller.texas.gov/taxes/data-centers/data-center-lists.php) — supplied certification records; four documented duplicate pairs merged, retaining 172 projects, of which 146 were certified by 2026 Q2.

The current registry snapshot may differ from information available at historical forecast dates. Facility capacity, opening dates, and measured data center electricity use are unavailable. Results do not identify a causal AI effect.

<p class="source-note">Charts and tables read the saved project outputs. No models are fitted in the browser. Analysis sample ends in 2026 Q2. AI assisted with code, formatting, and review; results were checked against saved outputs.</p>
:::
'''
for key, value in {'RECENT_GAIN': f'{recent_gain:.1f}', 'GAIN': f'{gain:.1f}',
                   'SCORES_TABLE': scores, 'DIAGNOSTICS_TABLE': diagnostics,
                   'COEFFICIENTS_TABLE': coefficients}.items():
    qmd = qmd.replace(key, value)
qmd = qmd.replace('## Row\n', '## Row {.flow}\n')
(HERE / 'index.qmd').write_text(qmd, encoding='utf-8')
js = (HERE / 'charts.js').read_text(encoding='utf-8')
(HERE / 'charts.html').write_text('<script>\nconst DATA = ' + json.dumps(data, allow_nan=False)
                                  + ';\n' + js + '\n</script>', encoding='utf-8')
print('Built index.qmd and charts.html from saved output tables.')
