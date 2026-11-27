"""Poisson demand estimation and dispersion diagnostics."""

from __future__ import annotations

import numpy as np
import pandas as pd
import statsmodels.api as sm
import statsmodels.formula.api as smf
from pathlib import Path
from statsmodels.discrete.discrete_model import NegativeBinomial

from src.config import Config


def scale_demand_to_target(hourly: pd.DataFrame, scale: float) -> pd.DataFrame:
    """Retain source estimates and scale fitted hourly means to target-cafe servings."""
    if scale <= 0:
        raise ValueError("Demand scale must be greater than zero.")
    result = hourly.copy()
    result["lambda0_source_chain"] = result["lambda0"]
    result["observed_mean_source_chain"] = result["observed_mean"]
    result["lambda0"] = result["lambda0_source_chain"] * scale
    result["observed_mean"] = result["observed_mean_source_chain"] * scale
    result["demand_scale"] = scale
    return result


def fit_demand(
    counts: pd.DataFrame,
    config: Config,
    summary_path: Path | None = None,
) -> tuple[pd.DataFrame, float, str, float]:
    """Fit hourly Poisson means and estimate dispersion from the filled panel."""
    frame = counts.copy()
    frame["hour"] = frame["hour"].astype("category")
    formula = "count ~ C(hour)"
    if config.use_weekday:
        formula += " + C(weekday)"
    poisson = smf.glm(formula, data=frame, family=sm.families.Poisson()).fit()
    if summary_path is not None:
        summary_path.parent.mkdir(parents=True, exist_ok=True)
        summary_path.write_text(poisson.summary().as_text(), encoding="utf-8")
    hours = sorted(int(hour) for hour in counts["hour"].unique())
    prediction_rows = pd.DataFrame({"hour": hours})
    prediction_rows["hour"] = prediction_rows["hour"].astype("category")
    if config.use_weekday:
        frequencies = counts.groupby("weekday", observed=False).size()
        weekdays = sorted(int(day) for day in frequencies.index)
        prediction_rows = pd.DataFrame(
            [{"hour": hour, "weekday": day, "weight": frequencies.loc[day]} for hour in hours for day in weekdays]
        )
        prediction_rows["hour"] = pd.Categorical(prediction_rows["hour"], categories=frame["hour"].cat.categories)
        prediction_rows["weekday"] = pd.Categorical(prediction_rows["weekday"], categories=sorted(counts["weekday"].unique()))
        prediction_rows["lambda"] = poisson.predict(prediction_rows)
        prediction_rows["weighted_lambda"] = prediction_rows["lambda"] * prediction_rows["weight"]
        fitted = (
            prediction_rows.groupby("hour", observed=False)["weighted_lambda"].sum()
            / prediction_rows.groupby("hour", observed=False)["weight"].sum()
        )
    else:
        prediction_rows["lambda"] = poisson.predict(prediction_rows)
        fitted = prediction_rows.set_index("hour")["lambda"]
    hourly = counts.groupby("hour", as_index=False).agg(
        observed_mean=("count", "mean"), variance=("count", "var"), observations=("count", "size")
    )
    hourly["variance"] = hourly["variance"].fillna(0.0)
    hourly["lambda0"] = hourly["hour"].map(fitted)
    hourly["variance_mean_ratio"] = np.divide(
        hourly["variance"], hourly["observed_mean"], out=np.zeros(len(hourly), dtype=float), where=hourly["observed_mean"].to_numpy() > 0
    )
    pooled_numerator = ((hourly["observations"] - 1) * hourly["variance"]).sum()
    pooled_denominator = ((hourly["observations"] - 1) * hourly["observed_mean"]).sum()
    pooled_ratio = float(pooled_numerator / pooled_denominator) if pooled_denominator > 0 else 0.0

    alpha_disp = 0.0
    if config.dispersion_mode == "negbin" or (config.dispersion_mode == "auto" and pooled_ratio > config.dispersion_threshold):
        try:
            nb_result = NegativeBinomial.from_formula(formula, data=frame).fit(disp=False)
            alpha_disp = max(float(nb_result.params["alpha"]), 1e-9)
        except Exception as exc:
            raise RuntimeError(f"Could not estimate Negative Binomial dispersion: {exc}") from exc
    if config.dispersion_mode == "poisson":
        distribution = "poisson"
    elif config.dispersion_mode == "negbin":
        distribution = "negbin"
    else:
        distribution = "negbin" if pooled_ratio > config.dispersion_threshold else "poisson"
    hourly["pooled_dispersion_ratio"] = pooled_ratio
    hourly["alpha_disp"] = alpha_disp
    hourly["distribution"] = distribution
    return hourly, pooled_ratio, distribution, alpha_disp
