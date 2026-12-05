# %% FORECASTING PROJECT
# Purpose: explore quarterly Texas retail electricity consumption and compare
# five-year forecasts. Inputs: data/clean/Texas_Forecasting_Data.xlsx and certification CSV. Outputs: output/.

# Use the environment in requirements-tested.txt.
# Run cells from the top in Positron with Shift+Enter.

from pathlib import Path
import warnings

import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import statsmodels.api as sm
from statsmodels.graphics.tsaplots import plot_acf, plot_pacf
from statsmodels.stats.diagnostic import acorr_ljungbox
from statsmodels.tools.sm_exceptions import ConvergenceWarning, InterpolationWarning
from statsmodels.tsa.statespace.sarimax import SARIMAX
from statsmodels.tsa.stattools import adfuller, zivot_andrews


# %% Import data
ROOT = Path(__file__).resolve().parents[1]
path = ROOT / "data" / "clean"
output = ROOT / "output"
output.mkdir(exist_ok=True)

# Paper-ready data figures are also saved separately from analysis outputs.
figures = output / "figures"
figures.mkdir(exist_ok=True)

monthly_source = pd.read_excel(
    path / "Texas_Forecasting_Data.xlsx",
    sheet_name="Texas Monthly Data",
)

# %% Changes to data
monthly_data = monthly_source.rename(
    columns={"total_nonfarm_employment_thousands": "nonfarm_employment"}
)
monthly_data = monthly_data.dropna(subset=["nonfarm_employment"]).copy()

# Use monthly dates and retain any missing calendar months as missing rows.
monthly_data["date"] = pd.to_datetime(monthly_data["date"])
monthly_data = monthly_data.set_index("date").sort_index().asfreq("MS")


# %% Convert monthly data to quarterly data
# Add monthly totals; average temperature and employment across the quarter.
quarterly_rules = {
    "total_sales_mwh": "sum",
    "cooling_degree_days": "sum",
    "heating_degree_days": "sum",
    "mean_temperature_f": "mean",
    "nonfarm_employment": "mean",
}
quarterly_data = monthly_data.resample("QS").agg(quarterly_rules)

# Require three observed months for every variable; omit incomplete quarters.
complete_quarters = (
    monthly_data[list(quarterly_rules)].resample("QS").count().eq(3).all(axis=1)
)
data = quarterly_data.loc[complete_quarters].copy()
data.index.name = "quarter"
print("Quarterly sample:", data.index.min(), "to", data.index.max())
print("Number of quarters:", len(data))


# %% Add recorded data center tax certifications
# These measure certifications, not openings or operating facilities.
# The program began September 1, 2013 (HB 1223): zero certifications before
# 2013 Q3 is a structural zero, not a claim of zero operating data centers.
# Source: https://capitol.texas.gov/billlookup/BillSummary.aspx?Bill=HB1223&LegSess=83R
certifications = pd.read_csv(
    path / "Texas_Data_Center_Certifications_Quarterly.csv",
    parse_dates=["quarter"],
).set_index("quarter")
certification_columns = [
    "new_certified_projects", "cumulative_certified_projects"
]
# Drop existing copies so this cell can be rerun without duplicating columns.
data = data.drop(columns=certification_columns, errors="ignore").join(
    certifications[certification_columns], how="left", validate="one_to_one"
)

pre_program = data.index < pd.Timestamp("2013-07-01")
data.loc[pre_program, certification_columns] = 0
assert data[certification_columns].notna().all().all()

plt.figure()
plt.plot(data.index, data["cumulative_certified_projects"])
plt.title("Cumulative Recorded Data Center Tax Certifications")
plt.ylabel("Deduplicated registry projects")
plt.savefig(output / "data_center_certifications.png", dpi=160, bbox_inches="tight")
plt.show()
# Certification counts are a development indicator, not actual operations.
# The third model uses a fixed four-quarter lag as a timing assumption.
# Snapshot-based retrospective evaluation is not a true historical-vintage test.


# %% Training and test samples
forecast_horizon = 20

train = data.iloc[:-forecast_horizon].copy()
test = data.iloc[-forecast_horizon:].copy()

print("Training:", train.index.to_period("Q").min(),
      "to", train.index.to_period("Q").max())

print("Test:", test.index.to_period("Q").min(),
      "to", test.index.to_period("Q").max())

# Training transformations
train["ln_sales"] = np.log(train["total_sales_mwh"])
train["d4_ln_sales"] = train["ln_sales"].diff(4)


# %% Look at electricity consumption
plt.figure()
plt.plot(data.index, data["total_sales_mwh"] / 1e6)
plt.title("Quarterly Texas Retail Electricity Consumption")
plt.xlabel("Year")
plt.ylabel("Million MWh per quarter")
plt.savefig(output / "quarterly_consumption.png", dpi=160, bbox_inches="tight")
plt.savefig(figures / "quarterly_consumption.png", dpi=300, bbox_inches="tight")
plt.show()


# %% Log electricity consumption
data["ln_sales"] = np.log(data["total_sales_mwh"])

plt.figure()
plt.plot(data.index, data["ln_sales"])
plt.title("Log Quarterly Texas Retail Electricity Consumption")
plt.xlabel("Year")
plt.ylabel("Natural log of consumption (MWh)")
plt.savefig(output / "log_quarterly_consumption.png", dpi=160, bbox_inches="tight")
plt.savefig(figures / "log_quarterly_consumption.png", dpi=300, bbox_inches="tight")
plt.show()


# %% Check for a possible broken trend in training data
break_series = train["ln_sales"].dropna()

# Remove fixed quarter effects while controlling for a linear trend.
# This adjustment is only for this diagnostic; ln_sales stays unchanged.
quarter_dummies = pd.get_dummies(
    break_series.index.quarter, prefix="q", drop_first=True, dtype=float
)
quarter_dummies.index = break_series.index
seasonal_model = quarter_dummies.copy()
seasonal_model["trend"] = np.arange(len(break_series))
seasonal_model = sm.add_constant(seasonal_model)
seasonal_fit = sm.OLS(break_series, seasonal_model).fit()
break_adjusted = break_series - quarter_dummies @ seasonal_fit.params[quarter_dummies.columns]

# Allow a level and trend break; search excludes the first/last 15%.
# Four quarterly lags is an initial choice, not a finalized specification.
za = zivot_andrews(
    break_adjusted, trim=0.15, maxlag=4, regression="ct", autolag=None
)
candidate_date = break_adjusted.index[za[4]]
print("Zivot-Andrews statistic:", za[0])
print("p-value:", za[1])
print("Critical values:", za[2])
print("Lags:", za[3])
print("Candidate break quarter:", candidate_date.to_period("Q"))
print("The candidate date alone does not establish a structural break.")

plt.figure()
plt.plot(break_adjusted.index, break_adjusted)
plt.axvline(candidate_date, color="red", linestyle="--", label="Candidate break")
plt.title("Training Log Consumption: Exploratory Broken-Trend Check")
plt.legend()
plt.show()


# %% Autocorrelation of log consumption
plot_acf(data["ln_sales"].dropna(), lags=12)
plt.title("ACF of Log Quarterly Consumption")
plt.show()


# %% Seasonal difference: this quarter minus the same quarter last year
data["d4_ln_sales"] = data["ln_sales"].diff(4)
plt.figure()
plt.plot(data.index, data["d4_ln_sales"])
plt.title("Year-over-Year Change in Log Quarterly Consumption")
plt.xlabel("Year")
plt.ylabel("Seasonal log difference")
plt.axhline(0, color="gray", linewidth=0.8, linestyle="--")
plt.savefig(output / "seasonal_difference.png", dpi=160, bbox_inches="tight")
plt.savefig(figures / "seasonal_difference.png", dpi=300, bbox_inches="tight")
plt.show()


# %% ACF and PACF of the seasonal difference
series = data["d4_ln_sales"].dropna()

plot_acf(series, lags=12)
plt.title("ACF of Seasonally Differenced Quarterly Log Consumption")
plt.show()

plot_pacf(series, lags=12, method="ywm")
plt.title("PACF of Seasonally Differenced Quarterly Log Consumption")
plt.show()


# %% Augmented Dickey-Fuller test with four quarterly lags and a constant
# Initial lag choice; reassess when selecting the model.
adf = adfuller(
    data["d4_ln_sales"].dropna(), maxlag=4, regression="c",
    autolag=None, result_object=False
)

print("ADF statistic:", adf[0])
print("p-value:", adf[1])
print("Lags:", adf[2])
print("Observations:", adf[3])
print("Critical values:", adf[4])


# %% KPSS stationarity test
from statsmodels.tsa.stattools import kpss

with warnings.catch_warnings():
    # Report the lookup-table bound directly instead of printing the warning.
    warnings.simplefilter("ignore", InterpolationWarning)
    kpss_result = kpss(
        data["d4_ln_sales"].dropna(), regression="c", nlags="auto",
        result_object=False,
    )

print("KPSS statistic:", kpss_result[0])
if kpss_result[0] < kpss_result[3]["10%"]:
    print("KPSS p-value: > 0.10")
elif kpss_result[0] > kpss_result[3]["1%"]:
    print("KPSS p-value: < 0.01")
else:
    print("KPSS p-value:", kpss_result[1])
print("Lags:", kpss_result[2])
print("Critical values:", kpss_result[3])


# %% Training stationarity checks
from statsmodels.tsa.stattools import adfuller, kpss

series = train["d4_ln_sales"].dropna()

train_adf = adfuller(
    series, maxlag=4, regression="c",
    autolag=None, result_object=False,
)

with warnings.catch_warnings():
    warnings.simplefilter("ignore", InterpolationWarning)
    train_kpss = kpss(
        series, regression="c", nlags="auto",
        result_object=False,
    )

print("ADF p-value:", train_adf[1])
print("KPSS statistic:", train_kpss[0])
if train_kpss[0] < train_kpss[3]["10%"]:
    print("KPSS p-value: > 0.10")
elif train_kpss[0] > train_kpss[3]["1%"]:
    print("KPSS p-value: < 0.01")
else:
    print("KPSS p-value:", train_kpss[1])


# %% Training ACF and PACF
series = train["d4_ln_sales"].dropna()

plot_acf(series, lags=12)
plt.title("Training ACF: Seasonal Difference of Log Consumption")
plt.show()

plot_pacf(series, lags=12, method="ywm")
plt.title("Training PACF: Seasonal Difference of Log Consumption")
plt.show()


# %% Seasonal naive benchmark
benchmark = pd.Series(
    np.tile(train["total_sales_mwh"].iloc[-4:].to_numpy(), 5),
    index=test.index,
)

errors = test["total_sales_mwh"] - benchmark

print("MAE:", errors.abs().mean())
print("RMSE:", np.sqrt((errors ** 2).mean()))

plt.figure()
plt.plot(test.index, test["total_sales_mwh"], label="Actual")
plt.plot(test.index, benchmark, label="Seasonal naive")
plt.title("Five-Year Holdout: Seasonal Naive Forecast")
plt.legend()
plt.show()


# %% SARIMA with drift
model = SARIMAX(
    train["ln_sales"],
    order=(0, 0, 0),
    seasonal_order=(0, 1, 1, 4),
    trend="c",
)

fit = model.fit(disp=False)

# Convert log forecasts to expected consumption in MWh.
forecast = fit.get_forecast(steps=len(test))
predicted = pd.Series(
    np.exp(forecast.predicted_mean.to_numpy()
           + 0.5 * forecast.var_pred_mean.to_numpy()),
    index=test.index,
)

errors = test["total_sales_mwh"] - predicted

print("Converged:", fit.mle_retvals["converged"])
print("MAE:", errors.abs().mean())
print("RMSE:", np.sqrt((errors ** 2).mean()))

plt.figure()
plt.plot(test.index, test["total_sales_mwh"], label="Actual")
plt.plot(test.index, benchmark, label="Seasonal naive")
plt.plot(test.index, predicted, label="SARIMA with drift")
plt.title("Five-Year Holdout: Forecast Comparison")
plt.legend()
plt.show()


# %% SARIMA residual checks
burn = max(4, fit.loglikelihood_burn)
residuals = pd.Series(
    fit.filter_results.standardized_forecasts_error[0],
    index=train.index,
).iloc[burn:].dropna()

plt.figure()
plt.plot(residuals.index, residuals)
plt.axhline(0, color="black", linestyle="--")
plt.title("SARIMA Standardized Training Residuals")
plt.show()

plot_acf(residuals, lags=12)
plt.title("ACF of SARIMA Training Residuals")
plt.show()

print(acorr_ljungbox(
    residuals, lags=[8, 12], model_df=1
))


# %% Save folders and check the quarterly sample
output = ROOT / "output"
output.mkdir(exist_ok=True)

assert data.index.is_unique
assert data.index.equals(pd.date_range(data.index[0], periods=len(data), freq="QS"))
assert (data["total_sales_mwh"] > 0).all()
assert len(test) == forecast_horizon

data.to_csv(output / "quarterly_data.csv", index_label="quarter")
data.describe().to_csv(output / "summary_statistics.csv")
monthly_data.isna().sum().to_csv(output / "monthly_missing_values.csv")
pd.DataFrame({"test": ["ADF", "KPSS", "Zivot-Andrews"],
              "statistic": [train_adf[0], train_kpss[0], za[0]],
              "pvalue_or_table_bound": [train_adf[1], train_kpss[1], za[1]]
             }).to_csv(output / "training_tests.csv", index=False)


# %% Forecast helpers
# A few functions keep model comparisons consistent without repeating cells.
from scipy.stats import norm, jarque_bera
import json
import importlib.metadata


def future_inputs(history, dates, certification_multiplier=1.0):
    """Construct predictor scenarios using only data available at the origin."""
    future = pd.DataFrame(index=dates)
    # Weather scenario: average each calendar quarter over the past ten years.
    for column in ["cooling_degree_days", "heating_degree_days"]:
        normal = history[column].iloc[-40:].groupby(
            history.index[-40:].quarter
        ).mean()
        future[column] = [normal.loc[q] for q in dates.quarter]

    # Employment scenario: extrapolate a log trend with fixed quarter effects.
    emp = history["nonfarm_employment"]
    t = np.arange(len(history) + len(dates)) / 4
    all_dates = history.index.append(dates)
    design = pd.DataFrame({"constant": 1.0, "trend": t}, index=all_dates)
    for q in [2, 3, 4]:
        design[f"q{q}"] = (all_dates.quarter == q).astype(float)
    emp_fit = sm.OLS(np.log(emp), design.iloc[:len(history)]).fit()
    future["nonfarm_employment"] = np.exp(
        emp_fit.predict(design.iloc[len(history):])
    )
    # Explicit scenario: future quarterly certifications equal the trailing
    # eight-quarter mean times a multiplier. Never use actual future counts.
    rate = history["new_certified_projects"].iloc[-8:].mean()
    future["new_certified_projects"] = rate * certification_multiplier
    future["cumulative_certified_projects"] = (
        history["cumulative_certified_projects"].iloc[-1]
        + future["new_certified_projects"].cumsum()
    )
    return future


def regression_inputs(frame, include_certifications=False):
    """Scale economic/weather regressors; seasonal errors handle seasonality."""
    x = pd.DataFrame(index=frame.index)
    x["cooling"] = frame["cooling_degree_days"] / 1000
    x["heating"] = frame["heating_degree_days"] / 1000
    x["log_employment"] = np.log(frame["nonfarm_employment"])
    if include_certifications:
        x["certifications_lag4"] = frame["certifications_lag4"] / 100
    return x


model_names = [
    "SARIMA with drift",
    "Weather employment SARIMAX",
    "Weather employment certifications SARIMAX",
]


def make_forecast(history, name, steps=20, certification_multiplier=1.0):
    """Fit at one origin and return MWh forecasts, intervals, and fitted model."""
    dates = pd.date_range(history.index[-1] + pd.offsets.QuarterBegin(
        startingMonth=1), periods=steps, freq="QS")
    result = pd.DataFrame(index=dates)
    if name == "Seasonal naive":
        result["mean"] = np.resize(history["total_sales_mwh"].iloc[-4:], steps)
        # Approximate normal intervals; assume independent annual innovations.
        sd = history["total_sales_mwh"].diff(4).dropna().std(ddof=1)
        se = sd * np.sqrt(np.ceil(np.arange(1, steps + 1) / 4))
        for level, z in [(80, norm.ppf(0.9)), (95, norm.ppf(0.975))]:
            result[f"lower{level}"] = np.maximum(0, result["mean"] - z * se)
            result[f"upper{level}"] = result["mean"] + z * se
        return result, None

    y = np.log(history["total_sales_mwh"])
    x = future_x = None
    order, seasonal_order = (0, 0, 0), (0, 1, 1, 4)
    if name != "SARIMA with drift":
        include_certifications = name == "Weather employment certifications SARIMAX"
        future = future_inputs(history, dates, certification_multiplier)
        # Lag the combined historical/scenario path so the first forecast year
        # uses already observed certifications. Four quarters is an assumption,
        # not an estimated construction or opening delay.
        combined = pd.concat([history, future])
        combined["certifications_lag4"] = combined["cumulative_certified_projects"].shift(4)
        combined.loc[combined.index < pd.Timestamp("2013-07-01"), "certifications_lag4"] = 0
        x = regression_inputs(combined.loc[history.index], include_certifications)
        future_x = regression_inputs(combined.loc[dates], include_certifications)
        center, scale = x.mean(), x.std().replace(0, 1)
        x, future_x = (x - center) / scale, (future_x - center) / scale

    specification = SARIMAX(y, exog=x, order=order,
                            seasonal_order=seasonal_order, trend="c")
    with warnings.catch_warnings():
        # Check the first fit below and report a retry if needed.
        warnings.simplefilter("ignore", ConvergenceWarning)
        fitted = specification.fit(disp=False, maxiter=500)
    if not fitted.mle_retvals["converged"]:
        # Retry the same model with another optimizer, not another specification.
        print(f"Retrying {name} at {history.index[-1].to_period('Q')} with Powell.")
        fitted = specification.fit(method="powell", disp=False, maxiter=1000)
    if not fitted.mle_retvals["converged"]:
        raise RuntimeError(f"Model did not converge: {name}")
    forecast = fitted.get_forecast(steps=steps, exog=future_x)
    mu = np.asarray(forecast.predicted_mean)
    variance = np.asarray(forecast.var_pred_mean)
    result["mean"] = np.exp(mu + variance / 2)
    for level, alpha in [(80, 0.2), (95, 0.05)]:
        interval = np.exp(np.asarray(forecast.conf_int(alpha=alpha)))
        result[f"lower{level}"] = interval[:, 0]
        result[f"upper{level}"] = interval[:, 1]
    if not np.isfinite(result.to_numpy()).all():
        raise ValueError(f"Nonfinite forecasts: {name}")
    return result, fitted


def forecast_scores(actual, prediction):
    """Score means and prediction intervals on the same observed MWh values."""
    actual = actual.reindex(prediction.index)
    assert actual.notna().all()
    error = actual - prediction["mean"]
    return {
        "MAE": error.abs().mean(),
        "RMSE": np.sqrt((error ** 2).mean()),
        "mean_error_actual_minus_forecast": error.mean(),
        "coverage80": ((actual >= prediction["lower80"]) &
                       (actual <= prediction["upper80"])).mean(),
        "coverage95": ((actual >= prediction["lower95"]) &
                       (actual <= prediction["upper95"])).mean(),
    }


# %% Rolling-origin validation inside the training sample
# Use expanding windows; keep the 20-quarter holdout out of selection.
# These overlapping errors are descriptive, not independent observations.
# A certification model cannot be estimated before the program has history.
# Use the same origins for all models; require at least four different lagged
# count values and six quarters with a positive lagged count at each origin.
origins = []
for origin in range(48, len(train) - forecast_horizon + 1):
    lagged_counts = train["cumulative_certified_projects"].iloc[:origin].shift(4).fillna(0)
    if lagged_counts.nunique() >= 4 and (lagged_counts > 0).sum() >= 6:
        origins.append(origin)
if not origins:
    raise RuntimeError("Insufficient certification history for five-year validation.")
print("Common five-year validation origins:", len(origins), flush=True)
print("Few overlapping origins: model ranking is preliminary, not conclusive.")

validation_rows, failures = [], []
for name in model_names:
    print("Validating:", name, flush=True)
    for origin in origins:
        history = train.iloc[:origin]
        try:
            prediction, _ = make_forecast(history, name, forecast_horizon)
            actual = train["total_sales_mwh"].reindex(prediction.index)
            for h in range(1, forecast_horizon + 1):
                validation_rows.append({
                    "model": name, "origin": history.index[-1], "horizon": h,
                    "actual": actual.iloc[h-1], "forecast": prediction["mean"].iloc[h-1],
                    "error": actual.iloc[h-1] - prediction["mean"].iloc[h-1],
                })
        except (ValueError, RuntimeError, np.linalg.LinAlgError) as exc:
            failures.append({"stage": "validation", "model": name,
                             "origin": str(history.index[-1]), "error": str(exc)})

validation = pd.DataFrame(validation_rows)
validation.to_csv(output / "validation_forecasts.csv", index=False)
cv_rows = []
for name in model_names:
    rows = validation.loc[validation["model"] == name]
    if len(rows) != len(origins) * forecast_horizon:
        continue  # Never reward a model for failing on difficult origins.
    for h in [1, 4, 8, 20]:
        errors_h = rows.loc[rows["horizon"] == h, "error"]
        cv_rows.append({"model": name, "horizon": h,
                        "origins": len(errors_h), "MAE": errors_h.abs().mean(),
                        "RMSE": np.sqrt((errors_h ** 2).mean())})

cv_scores = pd.DataFrame(cv_rows)
cv_scores.to_csv(output / "validation_scores.csv", index=False)
# Preserve the earlier training-validation ranking for comparison.
eligible = cv_scores["model"].unique()
ranking = validation.loc[validation["model"].isin(eligible)].groupby("model")[
    "error"].agg(lambda e: np.sqrt((e ** 2).mean())).sort_values()
if ranking.empty:
    pd.DataFrame(failures).to_csv(output / "model_failures.csv", index=False)
    raise RuntimeError("No model completed validation. Review model_failures.csv.")
validation_winner = ranking.index[0]
ranking.rename("pooled_RMSE").to_csv(output / "validation_ranking.csv")
print("Earlier training-validation winner:", validation_winner)
print(ranking)


# %% Compare all candidates on the same five-year holdout
# We have already inspected this holdout during development: it is not a pristine
# final test. Do not tune models repeatedly to these results.
holdout_predictions, holdout_fits, score_rows = {}, {}, []
for name in model_names:
    try:
        prediction, fitted = make_forecast(train, name, len(test))
        holdout_predictions[name], holdout_fits[name] = prediction, fitted
        prediction.to_csv(output / ("holdout_" + name.replace(" ", "_") + ".csv"))
        score_rows.append({"model": name, **forecast_scores(test["total_sales_mwh"], prediction)})
    except (ValueError, RuntimeError, np.linalg.LinAlgError) as exc:
        failures.append({"stage": "holdout", "model": name, "error": str(exc)})

pd.DataFrame(failures, columns=["stage", "model", "origin", "error"]).to_csv(
    output / "model_failures.csv", index=False)
scores = pd.DataFrame(score_rows).set_index("model")
scores.to_csv(output / "holdout_scores.csv")
print(scores.sort_values("RMSE"))
# Final selection prioritizes recent five-year holdout RMSE, as requested.
# These observations now inform selection and are not an independent final test.
selected_name = scores["RMSE"].idxmin()
print("Final model selected using recent five-year holdout RMSE:", selected_name)
if selected_name in scores.index and scores.loc[selected_name, "coverage95"] < 0.8:
    print("REVIEW REQUIRED: selected model's nominal 95% intervals cover fewer "
          "than 80% of holdout observations. Do not treat intervals as calibrated.")

plt.figure(figsize=(11, 6))
plt.plot(test.index, test["total_sales_mwh"] / 1e6, color="black", label="Actual")
for name, prediction in holdout_predictions.items():
    plt.plot(prediction.index, prediction["mean"] / 1e6, label=name)
plt.title("Five-Year Holdout: All Forecast Candidates")
plt.ylabel("Million MWh per quarter")
plt.legend(fontsize=8)
plt.tight_layout()
plt.savefig(output / "holdout_comparison.png", dpi=160)
plt.show()


# %% Recent-period rolling one-year forecasts
# Refit annually as new observations become available. This is a different
# forecasting task from one fixed five-year forecast, so report it separately.
# Models/scenarios stay fixed; future actual predictors never enter a fit.
recent_rows = []
for name in model_names:
    for origin in range(len(train), len(data) - 3, 4):
        history = data.iloc[:origin]
        prediction, _ = make_forecast(history, name, 4)
        actual = data["total_sales_mwh"].reindex(prediction.index)
        for h in range(4):
            recent_rows.append({
                "model": name, "origin": history.index[-1],
                "quarter": prediction.index[h], "horizon": h + 1,
                "actual": actual.iloc[h], "forecast": prediction["mean"].iloc[h],
                "error": actual.iloc[h] - prediction["mean"].iloc[h],
            })
recent = pd.DataFrame(recent_rows)
recent.to_csv(output / "recent_rolling_forecasts.csv", index=False)
recent_summary = recent.groupby("model")["error"].agg(
    MAE=lambda e: e.abs().mean(), RMSE=lambda e: np.sqrt((e ** 2).mean()),
    mean_error=lambda e: e.mean(), observations="count",
).sort_values("RMSE")
recent_summary.to_csv(output / "recent_rolling_scores.csv")
print("Recent rolling one-year forecasts (separate task):")
print(recent_summary)


# %% Residual diagnostics for every fitted candidate
diagnostic_rows = []
for name, fitted in holdout_fits.items():
    if fitted is None:
        continue
    burn = max(4, fitted.loglikelihood_burn)
    residual = fitted.filter_results.standardized_forecasts_error[0, burn:]
    residual = residual[np.isfinite(residual)]
    # AR/MA parameters only; exclude deterministic terms and variance.
    df = sum(p.startswith(("ar.", "ma.")) for p in fitted.param_names)
    lb = acorr_ljungbox(residual, lags=[8, 12], model_df=df)
    jb = jarque_bera(residual)
    diagnostic_rows.append({"model": name, "converged": True,
                            "AIC": fitted.aic, "BIC": fitted.bic,
                            "LB_p8": lb["lb_pvalue"].iloc[0],
                            "LB_p12": lb["lb_pvalue"].iloc[1],
                            "normality_p": jb.pvalue})
    (output / ("summary_" + name.replace(" ", "_") + ".txt")).write_text(
        str(fitted.summary()), encoding="utf-8")
diagnostics = pd.DataFrame(diagnostic_rows).set_index("model")
diagnostics.to_csv(output / "model_diagnostics.csv")
print(diagnostics)
# AIC/BIC across seasonal-differenced and undifferenced models are not the primary
# comparison: use validation forecast errors and residual evidence.


# %% Selected model's training residual plots
selected_fit = holdout_fits.get(selected_name)
if selected_fit is not None:
    burn = max(4, selected_fit.loglikelihood_burn)
    selected_residuals = pd.Series(
        selected_fit.filter_results.standardized_forecasts_error[0],
        index=train.index,
    ).iloc[burn:].dropna()
    fig, axes = plt.subplots(3, 1, figsize=(10, 10))
    axes[0].plot(selected_residuals.index, selected_residuals)
    axes[0].axhline(0, color="black", linestyle="--")
    axes[0].set_title("Selected Model: Standardized Training Residuals")
    plot_acf(selected_residuals, lags=12, ax=axes[1])
    axes[1].set_title("Selected Model: Residual Autocorrelation")
    sm.qqplot(selected_residuals, line="s", ax=axes[2])
    axes[2].set_title("Selected Model: Normal Quantile Comparison")
    plt.tight_layout()
    plt.savefig(output / "selected_residuals.png", dpi=160)
    plt.show()


# %% Selected model: holdout forecast and prediction intervals
if selected_name not in holdout_predictions:
    raise RuntimeError("Selected model failed on the holdout fit; inspect failures.")
selected_holdout = holdout_predictions[selected_name]
plt.figure(figsize=(10, 5))
plt.fill_between(test.index, selected_holdout["lower95"] / 1e6,
                 selected_holdout["upper95"] / 1e6, alpha=0.15, label="95% interval")
plt.fill_between(test.index, selected_holdout["lower80"] / 1e6,
                 selected_holdout["upper80"] / 1e6, alpha=0.25, label="80% interval")
plt.plot(test.index, test["total_sales_mwh"] / 1e6, label="Actual", color="black")
plt.plot(test.index, selected_holdout["mean"] / 1e6, label="Forecast")
plt.title("Holdout Prediction Intervals: " + selected_name)
plt.ylabel("Million MWh per quarter")
plt.legend()
plt.tight_layout()
plt.savefig(output / "holdout_intervals.png", dpi=160)
plt.show()


# %% Refit using all observed quarters and forecast five years
# Refit the recent-holdout-selected model on all available observations.
final_forecast, final_fit = make_forecast(data, selected_name, forecast_horizon)
final_forecast.index.name = "quarter"
final_forecast.to_csv(output / "final_forecast.csv")
if final_fit is not None:
    (output / "final_model_summary.txt").write_text(str(final_fit.summary()), encoding="utf-8")
    pd.DataFrame({"coefficient": final_fit.params,
                  "standard_error": final_fit.bse}).to_csv(output / "final_coefficients.csv")
print("Final model:", selected_name)
print(final_forecast)

plt.figure(figsize=(11, 5))
plt.plot(data.index[-40:], data["total_sales_mwh"].iloc[-40:] / 1e6,
         label="Observed", color="black")
plt.fill_between(final_forecast.index, final_forecast["lower95"] / 1e6,
                 final_forecast["upper95"] / 1e6, alpha=0.15, label="95% interval")
plt.fill_between(final_forecast.index, final_forecast["lower80"] / 1e6,
                 final_forecast["upper80"] / 1e6, alpha=0.25, label="80% interval")
plt.plot(final_forecast.index, final_forecast["mean"] / 1e6, label="Forecast")
plt.title("Texas Quarterly Electricity Consumption: Five-Year Forecast\n" + selected_name)
plt.ylabel("Million MWh per quarter")
plt.legend()
plt.tight_layout()
plt.savefig(output / "final_forecast.png", dpi=160)
plt.show()


# %% Data center development scenarios for the augmented model
# Compare scenarios within one fitted specification; these are conditional paths.
scenario_predictions = {}
scenario_rows = []
for label, multiplier in [("No new certifications", 0.0),
                          ("Recent certification pace", 1.0),
                          ("Twice recent certification pace", 2.0)]:
    scenario_forecast, scenario_fit = make_forecast(
        data, model_names[2], forecast_horizon, multiplier
    )
    scenario_predictions[label] = scenario_forecast
    scenario_inputs = future_inputs(data, scenario_forecast.index, multiplier)
    scenario_inputs.to_csv(output / ("scenario_inputs_" + str(int(multiplier)) + ".csv"))
    frame = scenario_forecast.copy()
    frame["scenario"] = label
    scenario_rows.append(frame)
pd.concat(scenario_rows).to_csv(output / "data_center_scenario_forecasts.csv",
                                index_label="quarter")
plt.figure(figsize=(11, 5))
for label, frame in scenario_predictions.items():
    plt.plot(frame.index, frame["mean"] / 1e6, label=label)
plt.title("Conditional Forecasts under Data Center Certification Scenarios")
plt.ylabel("Million MWh per quarter")
plt.legend()
plt.tight_layout()
plt.savefig(output / "data_center_scenarios.png", dpi=160)
plt.show()

# Incremental forecast value of adding certifications to the SAME baseline.
base_name, augmented_name = model_names[1], model_names[2]
incremental = pd.DataFrame({
    "model": [base_name, augmented_name],
    "validation_RMSE": [ranking.get(base_name, np.nan), ranking.get(augmented_name, np.nan)],
    "holdout_RMSE": [scores.loc[base_name, "RMSE"], scores.loc[augmented_name, "RMSE"]],
    "holdout_MAE": [scores.loc[base_name, "MAE"], scores.loc[augmented_name, "MAE"]],
})
incremental.to_csv(output / "certification_incremental_value.csv", index=False)
print("Certification comparison (lower forecast errors are better):")
print(incremental)
certification_fit = holdout_fits[augmented_name]
print("Training certification coefficient (scaled regressor):",
      certification_fit.params.get("certifications_lag4"))
print("Do not interpret this coefficient as causal or as an effect per operating facility.")


# %% Save assumptions and replication information
dates = final_forecast.index
future_inputs(data, dates).to_csv(output / "future_predictor_scenario.csv")
versions = {package: importlib.metadata.version(package) for package in
            ["pandas", "openpyxl", "numpy", "matplotlib", "statsmodels", "scipy"]}
(output / "package_versions.json").write_text(json.dumps(versions, indent=2))
review_notes = f"""PROVISIONAL FORECAST REVIEW
Earlier training-validation winner: {validation_winner}
Final selection by recent five-year holdout RMSE: {selected_name}
The holdout informs this selection and is not an independent final test.
Selected model's holdout 95% interval coverage: {scores.loc[selected_name, 'coverage95']:.1%}
Poor coverage or systematic underprediction requires further review before use.
Validation origins: {len(origins)}; horizons: 1-20 quarters. Origins overlap.
Holdout: 2021 Q3-2026 Q2. This holdout was inspected during development.
Final forecast: 2026 Q3-2031 Q2. Forecasts describe retail sales, not peak demand.
Review model_diagnostics.csv and model_failures.csv before accepting selection.
Weather/employment models use ten-year quarterly weather averages and an
extrapolated log employment trend, estimated separately at each origin.
The third model adds cumulative recorded tax certifications lagged four quarters.
This lag is a timing assumption; certifications do not measure opening or AI load.
Pre-2013 Q3 counts are zero because the exemption program did not exist yet.
Later counts describe a current registry snapshot, potentially missing revoked or
expired certificates. Historic information availability cannot be reconstructed.
Future certifications follow the origin's trailing-eight-quarter mean; scenario
multipliers 0, 1 and 2 are illustrative, not estimated probabilities.
The certification coefficient is predictive association, not a causal AI effect.
Recent-period rolling results refit annually for four-quarter forecasts and are
reported separately from the fixed-origin five-year comparison.
Only three overlapping five-year training-validation origins were available;
that ranking has limited precision. Do not select an AI narrative from p-values.
Those intervals are conditional on predictor paths and estimated parameters;
they omit predictor uncertainty, parameter uncertainty, and future regime changes.
Other model intervals also condition on estimated parameters. Naive intervals
use a normal annual-innovation approximation. Coverage uses just 20 holdout points.
Log models report lognormal mean forecasts; intervals transform log quantiles.
No causal effect of AI or data centers can be identified from these variables.
Full-sample plots/stationarity cells are exploratory; break checks and repeated
stationarity checks use training data. No automatic break dummy is added.
Next deliverables: review results, sensitivity checks, paper, Quarto dashboard,
presentation, and repository preparation. Nothing is published by this script.
"""
(output / "REVIEW_NOTES.txt").write_text(review_notes, encoding="utf-8")
print("Tables, forecasts, and figures saved in:", output)


# %% Build a local results page for review (no publishing)
# This is a review aid; the assignment's Quarto dashboard is a later deliverable.
report = f"""<!doctype html><html><head><meta charset="utf-8">
<title>Texas electricity forecast review</title>
<style>body{{font-family:Arial;max-width:1100px;margin:40px auto;padding:0 20px}}
img{{max-width:100%}}table{{border-collapse:collapse;font-size:14px}}
th,td{{padding:8px;border:1px solid #ddd}}pre{{white-space:pre-wrap}}</style>
</head><body><h1>Texas electricity forecasting: provisional results</h1>
<p>Research question: Does recorded data center tax-certification activity improve five-year forecasts
of Texas retail electricity consumption beyond seasonality, weather, and employment?</p>
<p>Training: 2001 Q1-2021 Q2. Holdout: 2021 Q3-2026 Q2.
Final forecast: 2026 Q3-2031 Q2. Selection by recent holdout RMSE: {selected_name}.
Earlier training-validation winner: {validation_winner}.
The holdout informs model selection and is not an independent final test.</p>
<h2>Observed consumption and transformations</h2>
<img src="quarterly_consumption.png"><img src="log_quarterly_consumption.png">
<img src="seasonal_difference.png">
<h2>Training-only validation ranking</h2>{ranking.to_frame('Pooled RMSE (MWh)').to_html()}
<h2>Validation by horizon</h2>{cv_scores.to_html(index=False)}
<h2>Holdout performance</h2>{scores.to_html()}
<img src="holdout_comparison.png"><img src="holdout_intervals.png">
<h2>Recent rolling one-year forecasting task</h2>{recent_summary.to_html()}
<h2>Training residual diagnostics</h2>{diagnostics.to_html()}
<h2>Final five-year forecast</h2><img src="final_forecast.png">
{final_forecast.to_html()}
<h2>Certification incremental value</h2>{incremental.to_html(index=False)}
<h2>Conditional development scenarios</h2><img src="data_center_scenarios.png">
<h2>Assumptions and limitations</h2><pre>{review_notes}</pre></body></html>"""
(output / "results_review.html").write_text(report, encoding="utf-8")


