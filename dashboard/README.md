# Quarto dashboard

The dashboard displays the raw and transformed electricity series, model accuracy,
Model 3 forecasts and certification scenarios, and estimation diagnostics.
Selectors and chart tooltips work entirely in the browser. No server is needed.

## Rebuild

From the project root, after generating the analysis outputs:

```powershell
python dashboard/build_dashboard.py
quarto render dashboard
```

The builder requires Python 3.9 or newer and only its standard library. The dashboard
was rendered with Quarto 1.10.18. It reads the saved CSV files in `Output/` and
does not rerun estimation. Run `Data/texas_forecasting.py` first when refreshing
the underlying results. The rendered `dashboard/index.html` embeds its data,
styles, and scripts, so it can be opened locally or hosted on GitHub Pages.

## Deployment

The assignment requires a publicly accessible GitHub Pages URL linked from the
root README. Once the repository is connected, publish the rendered dashboard
using that repository's Pages setup and add its actual URL to the root README.
Live dashboard: https://rachelmroberts.github.io/texas-electricity-forecasting/
The repository publishes `docs/index.html` from `main`; copy the rendered dashboard
there after each update. The site is deployed and was verified publicly.

Do not upload private course documents or course slides with the public dashboard.
