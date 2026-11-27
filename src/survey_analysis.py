"""Privacy-safe descriptive analysis, uncertainty summaries, and plots for survey data."""

from __future__ import annotations

import math
import re
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.stats import chi2_contingency, spearmanr

from src.survey import (
    PREMIUM_COLUMN,
    PRICE_COLUMN,
    SurveyElasticity,
    _base_price,
    _premium,
    estimate_survey_elasticity,
)

TIME_COLUMN = "What time of the day do you usually drink coffee?"
DISCOUNT_COLUMN = "At a time of day when you usually don't drink coffee, how much cheaper would the coffee have to be for you to purchase it?"
REQUIRED_COLUMNS = [PRICE_COLUMN, PREMIUM_COLUMN, TIME_COLUMN, DISCOUNT_COLUMN]


def _discount(answer: str) -> float:
    if "same price" in answer.casefold():
        return 0.0
    values = [float(value) for value in re.findall(r"\d+(?:\.\d+)?", answer)]
    if not values:
        raise ValueError(f"Could not parse a discount threshold from {answer!r}.")
    return float(np.mean(values))


def prepare_responses(responses: pd.DataFrame) -> pd.DataFrame:
    """Create an anonymous analytical table; never include email or timestamps."""
    missing = set(REQUIRED_COLUMNS) - set(responses.columns)
    if missing:
        raise ValueError(f"Survey is missing required column(s): {', '.join(sorted(missing))}.")

    frame = responses[REQUIRED_COLUMNS].copy()
    frame["base_price"] = frame[PRICE_COLUMN].map(lambda answer: _base_price(str(answer)) or 0.0)
    frame["self_made"] = frame["base_price"].eq(0)
    frame["premium_rupees"] = frame[PREMIUM_COLUMN].map(lambda answer: _premium(str(answer)))
    frame["discount_rupees"] = frame[DISCOUNT_COLUMN].map(lambda answer: _discount(str(answer)))
    frame["premium_share"] = np.divide(
        frame["premium_rupees"],
        frame["base_price"],
        out=np.full(len(frame), np.nan),
        where=frame["base_price"].to_numpy() > 0,
    )
    parsed_time = pd.to_datetime(frame[TIME_COLUMN], format="%I:%M:%S %p", errors="coerce")
    if parsed_time.isna().any():
        bad_count = int(parsed_time.isna().sum())
        raise ValueError(f"{bad_count} survey response(s) contain an invalid coffee time.")
    frame["usual_hour"] = parsed_time.dt.hour + parsed_time.dt.minute / 60
    frame["time_period"] = pd.cut(
        frame["usual_hour"],
        bins=[0, 12, 17, 24],
        labels=["Morning (before noon)", "Afternoon (noon–5pm)", "Evening (5pm onward)"],
        right=False,
        include_lowest=True,
    ).astype(str)
    frame.loc[frame["usual_hour"].eq(0), "time_period"] = "Late night (midnight)"
    frame["premium_category"] = frame["premium_rupees"].map(
        lambda value: "Any amount" if math.isinf(value)
        else "No extra" if value == 0
        else "Rs 0–10" if value <= 10
        else "Rs 10–20" if value <= 20
        else "Over Rs 20"
    )
    frame["discount_category"] = frame["discount_rupees"].map(
        lambda value: "Same price" if value == 0
        else "Rs 1–5" if value <= 5
        else "Rs 5–10" if value <= 10
        else "Over Rs 10"
    )
    frame["base_price_band"] = pd.cut(
        frame["base_price"],
        bins=[-0.01, 0, 50, 100, 150, np.inf],
        labels=["Self-made (Rs 0)", "Under Rs 50", "Rs 50–99", "Rs 100–149", "Rs 150+"],
        include_lowest=True,
    ).astype(str)
    return frame


def _describe(values: pd.Series, name: str) -> dict[str, Any]:
    numeric = pd.to_numeric(values, errors="coerce").replace([np.inf, -np.inf], np.nan).dropna()
    if numeric.empty:
        return {"measure": name, "n": 0}
    return {
        "measure": name,
        "n": int(numeric.count()),
        "mean": float(numeric.mean()),
        "std": float(numeric.std(ddof=1)) if len(numeric) > 1 else 0.0,
        "min": float(numeric.min()),
        "q25": float(numeric.quantile(0.25)),
        "median": float(numeric.median()),
        "q75": float(numeric.quantile(0.75)),
        "max": float(numeric.max()),
        "skew": float(numeric.skew()) if len(numeric) > 2 else 0.0,
    }


def _bootstrap(
    responses: pd.DataFrame,
    samples: int,
    seed: int,
) -> pd.DataFrame:
    """Resample respondents and recompute retention-model parameters and price."""
    rng = np.random.default_rng(seed)
    rows = []
    for iteration in range(samples):
        indexes = rng.integers(0, len(responses), size=len(responses))
        sample = responses.iloc[indexes].reset_index(drop=True)
        try:
            estimate = estimate_survey_elasticity(sample)
        except ValueError:
            continue
        rows.append(
            {
                "iteration": iteration,
                "discount_elasticity_proxy": estimate.discount_elasticity_proxy,
                "beta": estimate.beta,
                "mean_base_price": estimate.mean_base_price,
                "mean_finite_premium": estimate.mean_finite_premium,
                "zero_premium_share": estimate.zero_premium_share,
                "retention_at_3_percent": float(
                    estimate.retention_model.retention_probability(0.03).item()
                ),
            }
        )
    if len(rows) < max(100, samples // 2):
        raise RuntimeError(f"Only {len(rows)} valid survey bootstrap samples were produced.")
    return pd.DataFrame(rows)


def _category_counts(frame: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for variable, column in (
        ("coffee_time_period", "time_period"),
        ("usual_coffee_hour", "usual_hour"),
        ("base_price_band", "base_price_band"),
        ("willingness_to_pay", "premium_category"),
        ("off_hour_discount", "discount_category"),
    ):
        counts = frame[column].value_counts(dropna=False, sort=False)
        for category, count in counts.items():
            rows.append(
                {
                    "variable": variable,
                    "category": str(category),
                    "count": int(count),
                    "share": float(count / len(frame)),
                }
            )
    return pd.DataFrame(rows)


def _time_cross_tabs(frame: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    premium = pd.crosstab(frame["time_period"], frame["premium_category"], dropna=False)
    discount = pd.crosstab(frame["time_period"], frame["discount_category"], dropna=False)
    premium.index.name = "time_period"
    discount.index.name = "time_period"
    return premium, discount


def _make_plots(
    frame: pd.DataFrame,
    elasticity: SurveyElasticity,
    bootstrap: pd.DataFrame,
    output_dir: Path,
) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({"font.size": 10, "axes.titlesize": 12, "figure.figsize": (8, 5)})

    fig, ax = plt.subplots()
    paid = frame.loc[~frame["self_made"], "base_price"]
    ax.hist(paid, bins="auto", color="tab:blue", alpha=0.8, edgecolor="white")
    ax.axvline(paid.mean(), color="tab:red", linestyle="--", label=f"Mean Rs {paid.mean():.1f}")
    ax.axvline(paid.median(), color="black", linestyle=":", label=f"Median Rs {paid.median():.1f}")
    ax.set(xlabel="Usual coffee price (Rs)", ylabel="Respondents", title="Reported usual coffee price")
    ax.legend()
    fig.tight_layout()
    fig.savefig(output_dir / "usual_price_distribution.png", dpi=200)
    plt.close(fig)

    for column, title, filename in (
        ("premium_category", "Willingness to pay extra at usual coffee time", "willingness_to_pay_pie.png"),
        ("discount_category", "Discount needed at an unusual coffee time", "off_hour_discount_pie.png"),
        ("time_period", "Usual time for coffee", "usual_time_pie.png"),
    ):
        counts = frame[column].value_counts()
        fig, ax = plt.subplots()
        ax.pie(counts, labels=counts.index, autopct="%1.0f%%", startangle=90, textprops={"fontsize": 9})
        ax.set_title(title)
        fig.tight_layout()
        fig.savefig(output_dir / filename, dpi=200)
        plt.close(fig)

    fig, ax = plt.subplots()
    hourly = frame["usual_hour"].value_counts().sort_index()
    ax.bar(hourly.index, hourly.values, width=0.65, color="tab:purple")
    ax.set(xticks=hourly.index, xlabel="Usual coffee time (hour)", ylabel="Respondents", title="Usual coffee time by hour")
    ax.tick_params(axis="x", rotation=45)
    fig.tight_layout()
    fig.savefig(output_dir / "usual_time_by_hour.png", dpi=200)
    plt.close(fig)

    cross = pd.crosstab(frame["time_period"], frame["premium_category"], normalize="index")
    fig, ax = plt.subplots()
    cross.plot(kind="bar", stacked=True, ax=ax, colormap="viridis")
    ax.set(xlabel="Usual coffee time", ylabel="Share within time period", title="Extra-price willingness by usual coffee time")
    ax.legend(title="Willingness category", bbox_to_anchor=(1.02, 1), loc="upper left")
    fig.tight_layout()
    fig.savefig(output_dir / "willingness_by_time_period.png", dpi=200)
    plt.close(fig)

    finite = frame.loc[np.isfinite(frame["premium_share"]) & ~frame["self_made"]]
    fig, ax = plt.subplots()
    ax.scatter(finite["base_price"], finite["premium_share"] * 100, alpha=0.75, color="tab:green")
    ax.set(xlabel="Usual coffee price (Rs)", ylabel="Finite extra willingness (% of base price)", title="Price and stated premium thresholds")
    fig.tight_layout()
    fig.savefig(output_dir / "base_price_vs_premium_share.png", dpi=200)
    plt.close(fig)

    curve = elasticity.retention_curve
    fig, ax = plt.subplots()
    ax.scatter(
        curve["price_increase_share"] * 100,
        curve["retention_share"] * 100,
        label="Observed stated-retention curve",
    )
    fitted_x = [0.0]
    fitted_y = [1.0]
    current_share = 1 - elasticity.zero_premium_share
    for threshold, after_threshold in zip(
        elasticity.retention_model.thresholds,
        elasticity.retention_model.retention_after_threshold,
    ):
        fitted_x.extend([float(threshold), float(np.nextafter(threshold, np.inf))])
        fitted_y.extend([current_share, float(after_threshold)])
        current_share = float(after_threshold)
    ax.plot(
        np.asarray(fitted_x) * 100,
        np.asarray(fitted_y) * 100,
        color="tab:red",
        label="Hurdle Kaplan-Meier survival fit",
    )
    ax.set(xlabel="Price increase threshold (% of usual price)", ylabel="Retained respondents (%)", title="Survey-implied retention curve")
    ax.legend()
    fig.tight_layout()
    fig.savefig(output_dir / "survey_retention_curve.png", dpi=200)
    plt.close(fig)

    fig, ax = plt.subplots()
    ax.hist(
        bootstrap["discount_elasticity_proxy"],
        bins=30,
        color="tab:orange",
        alpha=0.85,
        edgecolor="white",
    )
    ax.axvline(
        elasticity.discount_elasticity_proxy,
        color="black",
        linestyle="--",
        label=f"Point estimate {elasticity.discount_elasticity_proxy:.2f}",
    )
    ax.set(
        xlabel="Discount-response power-law proxy",
        ylabel="Bootstrap samples",
        title="Respondent-bootstrap discount-response proxy",
    )
    ax.legend()
    fig.tight_layout()
    fig.savefig(output_dir / "elasticity_bootstrap.png", dpi=200)
    plt.close(fig)


def analyze_survey(
    responses: pd.DataFrame,
    elasticity: SurveyElasticity,
    output_dir: Path,
    bootstrap_samples: int = 1000,
    seed: int = 42,
) -> dict[str, Any]:
    """Write privacy-safe summary tables, retention estimates, report, and plots."""
    output_dir.mkdir(parents=True, exist_ok=True)
    frame = prepare_responses(responses)
    paid = frame.loc[~frame["self_made"]]
    finite_premium = paid.loc[np.isfinite(paid["premium_rupees"])]
    finite_share = paid.loc[np.isfinite(paid["premium_share"])]
    descriptions = pd.DataFrame(
        [
            _describe(paid["base_price"], "paid_base_price_rupees"),
            _describe(frame["base_price"], "base_price_including_self_made"),
            _describe(finite_premium["premium_rupees"], "finite_premium_rupees"),
            _describe(finite_share["premium_share"] * 100, "finite_premium_percent_of_base"),
            _describe(frame["discount_rupees"], "off_hour_discount_rupees"),
            _describe(frame["usual_hour"], "usual_coffee_hour"),
        ]
    )
    category_counts = _category_counts(frame)
    time_premium, time_discount = _time_cross_tabs(frame)
    time_group = frame.groupby("time_period", observed=True).agg(
        respondents=("time_period", "size"),
        mean_usual_hour=("usual_hour", "mean"),
        mean_base_price_including_self_made=("base_price", "mean"),
        median_base_price_including_self_made=("base_price", "median"),
        mean_stated_extra=("premium_rupees", lambda values: values[np.isfinite(values)].mean()),
        mean_off_hour_discount=("discount_rupees", "mean"),
    ).reset_index()
    hourly_summary = frame.groupby("usual_hour", as_index=False).agg(
        respondents=("usual_hour", "size"),
        mean_base_price=("base_price", "mean"),
        median_base_price=("base_price", "median"),
        mean_off_hour_discount=("discount_rupees", "mean"),
    )
    bootstrap = _bootstrap(responses[REQUIRED_COLUMNS], bootstrap_samples, seed)
    elasticity_ci = bootstrap["discount_elasticity_proxy"].quantile([0.025, 0.975]).to_numpy()
    base_price_ci = bootstrap["mean_base_price"].quantile([0.025, 0.975]).to_numpy()
    retention_3pct_ci = bootstrap["retention_at_3_percent"].quantile([0.025, 0.975]).to_numpy()
    zero_premium_ci = bootstrap["zero_premium_share"].quantile([0.025, 0.975]).to_numpy()

    finite_pair = paid.loc[np.isfinite(paid["premium_rupees"])]
    correlation = spearmanr(finite_pair["base_price"], finite_pair["premium_rupees"])
    association = {
        "test": "Spearman correlation: base price vs finite rupee premium",
        "n": len(finite_pair),
        "statistic": float(correlation.statistic),
        "p_value": float(correlation.pvalue),
        "interpretation_note": "Exploratory association only; this is not causal and the sample is small.",
    }
    try:
        chi2, p_value, dof, expected = chi2_contingency(time_premium)
        association_rows = [
            association,
            {
                "test": "Chi-square association: usual time period vs willingness category",
                "n": int(time_premium.to_numpy().sum()),
                "statistic": float(chi2),
                "p_value": float(p_value),
                "interpretation_note": f"df={dof}; minimum expected cell count={expected.min():.3f}; small cells make this exploratory only.",
            },
        ]
    except ValueError:
        association_rows = [association]

    elasticity.retention_curve.to_csv(output_dir / "survey_retention_curve.csv", index=False)
    descriptions.to_csv(output_dir / "survey_numeric_summary.csv", index=False)
    category_counts.to_csv(output_dir / "survey_category_counts.csv", index=False)
    time_premium.to_csv(output_dir / "survey_time_by_willingness.csv")
    time_discount.to_csv(output_dir / "survey_time_by_discount.csv")
    time_group.to_csv(output_dir / "survey_time_period_summary.csv", index=False)
    hourly_summary.to_csv(output_dir / "survey_hourly_summary.csv", index=False)
    bootstrap.to_csv(output_dir / "survey_bootstrap_estimates.csv", index=False)
    pd.DataFrame(association_rows).to_csv(output_dir / "survey_associations.csv", index=False)
    _make_plots(frame, elasticity, bootstrap, output_dir / "survey_figures")

    top_time = frame["time_period"].value_counts().idxmax()
    mean_base = paid["base_price"].mean()
    mean_discount = frame["discount_rupees"].mean()
    report = f"""# Survey analysis report

## Snapshot

- Responses: **{len(frame)}**; paid-price respondents: **{len(paid)}**; self-made responses excluded from price/elasticity estimates: **{int(frame['self_made'].sum())}**.
- Mean usual paid price: **Rs {mean_base:.2f}** (median Rs {paid['base_price'].median():.2f}; respondent-bootstrap 95% CI for mean Rs {base_price_ci[0]:.2f}–{base_price_ci[1]:.2f}).
- Mean finite stated extra willingness: **Rs {finite_premium['premium_rupees'].mean():.2f}** among {len(finite_premium)} numeric answers; mean discount requested off usual hours: **Rs {mean_discount:.2f}**.
- Most commonly selected time period: **{top_time}** ({frame['time_period'].value_counts(normalize=True).loc[top_time]:.1%}).
- Zero-premium hurdle: **{elasticity.zero_premium_share:.1%}** (respondent-bootstrap 95% interval {zero_premium_ci[0]:.1%}–{zero_premium_ci[1]:.1%}).
- At the first observed 3% threshold, retention is **{elasticity.retention_curve.iloc[0]['retention_share']:.1%} observed** and **{elasticity.retention_curve.iloc[0]['fitted_retention_share']:.1%} fitted**; bootstrap 95% interval for fitted retention at 3% is {retention_3pct_ci[0]:.1%}–{retention_3pct_ci[1]:.1%}.
- Discount-side power-law proxy: **{elasticity.discount_elasticity_proxy:.3f}** (respondent-bootstrap 95% interval {elasticity_ci[0]:.3f}–{elasticity_ci[1]:.3f}); this proxy is used only for modeled demand response to price discounts, not for the fitted surcharge-retention curve.
- Right-censored “any amount” answers: **{elasticity.censored_any_amount}**; they are censored at the maximum finite observed threshold.

## Tables and charts

Numeric summaries, categorical distributions, time-period/hour summaries, time-period cross-tabs, association diagnostics, respondent-bootstrap estimates, and the empirical retention curve are saved as CSV tables beside this report. PNG charts are in `survey_figures/`: price distribution, willingness/discount/time pie charts, time-by-hour, willingness by time, premium-share scatter, empirical versus fitted retention, and bootstrap elasticity uncertainty.

## What these responses can and cannot explain

The responses describe stated prices, usual coffee times, price premiums respondents say they would tolerate, and discounts they report needing at unusual times. They can suggest which customer segments or time periods merit testing. They do **not** show actual purchase decisions at randomized prices, so they cannot establish causal price effects or identify revealed-demand elasticity. Cross-tabs and rank correlations are descriptive; small-sample tests are exploratory, not proof of relationships or causes.

The retention curve uses a two-part Kaplan-Meier survival estimate: a point mass for respondents unwilling to pay any premium, followed by a nonparametric step curve for positive premium thresholds. “Any amount” answers are right-censored at the largest finite observed threshold. Range answers use midpoints, so this is not a full interval-censored likelihood. The separate power-law proxy for the discount side is retained for simulation compatibility; the survey does not identify additional purchase quantities when prices fall. All outputs omit personal identifiers. The survey is self-selected and has only {len(frame)} responses.
"""
    (output_dir / "survey_analysis.md").write_text(report, encoding="utf-8")
    (output_dir / "survey_elasticity.md").write_text(
        f"""# Survey retention fit and discount-response proxy

The current survey refresh gives a **{elasticity.zero_premium_share:.1%} zero-premium hurdle**, followed by a nonparametric Kaplan-Meier survival step curve. The simulation uses this fitted curve for price increases. Its separate discount-side power-law proxy is **{elasticity.discount_elasticity_proxy:.4f}**, with **beta = {elasticity.beta:.4f}**.

- Eligible paid-price responses: {elasticity.eligible_responses}/{elasticity.total_responses}; self-made responses excluded: {elasticity.self_made_excluded}.
- Mean paid base price: Rs {elasticity.mean_base_price:.2f} (respondent-bootstrap 95% CI for mean: Rs {base_price_ci[0]:.2f}–{base_price_ci[1]:.2f}).
- Respondent-bootstrap 95% interval for the discount-side proxy: {elasticity_ci[0]:.4f}–{elasticity_ci[1]:.4f}.
- At a 3% increase, observed retention is {elasticity.retention_curve.iloc[0]['retention_share']:.1%}; fitted retention is {elasticity.retention_curve.iloc[0]['fitted_retention_share']:.1%} (respondent-bootstrap 95% interval {retention_3pct_ci[0]:.1%}–{retention_3pct_ci[1]:.1%}).
- “Any amount” premium answers are right-censored at the maximum finite observed threshold; numeric price and premium ranges use their midpoint.

Each respondent's premium midpoint is divided by their base price. The observed retention curve uses the Kaplan-Meier product-limit estimator, with the observed zero-premium share as an immediate hurdle at any positive increase. “Any amount” answers are right-censored at the largest finite threshold. The simulation applies this nonparametric step curve to surcharges. It retains a separate power-law response for discounts, using the old through-origin curve slope as a scenario proxy; the WTP answers do not identify that discount response or actual purchase quantities.

This is stated willingness-to-pay, not an elasticity estimated from actual quantities or randomized prices. The sample is self-selected and small. Survey prices are in rupees while the Maven sales data is from a fictional NYC chain, so the transfer is an unvalidated scenario assumption.

See [survey_analysis.md](survey_analysis.md), [survey_retention_curve.csv](survey_retention_curve.csv), and [survey_bootstrap_estimates.csv](survey_bootstrap_estimates.csv) for supporting statistics.
""",
        encoding="utf-8",
    )
    return {
        "response_count": len(frame),
        "mean_base_price": float(mean_base),
        "base_price_ci": (float(base_price_ci[0]), float(base_price_ci[1])),
        "mean_discount": float(mean_discount),
        "elasticity_ci": (float(elasticity_ci[0]), float(elasticity_ci[1])),
        "retention_3pct_ci": (float(retention_3pct_ci[0]), float(retention_3pct_ci[1])),
        "zero_premium_share_ci": (float(zero_premium_ci[0]), float(zero_premium_ci[1])),
        "associations": association_rows,
        "frame": frame,
    }
