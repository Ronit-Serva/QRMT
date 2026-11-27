"""Command-line entry point for the coffee pricing simulation."""

from __future__ import annotations

import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

from src.config import load_config
from src.data import load_hourly_counts
from src.fit import fit_demand, scale_demand_to_target
from src.plots import create_plots
from src.simulate import (
    break_even_beta,
    break_even_betas,
    expected_profit_decomposition,
    expected_profit,
    make_prices,
    simulate_pair,
    summarize_pair,
    weighted_average_price,
)
from src.sweep import run_delta_sweep, run_sweep
from src.survey import RetentionModel, estimate_survey_elasticity
from src.survey_analysis import REQUIRED_COLUMNS as SURVEY_COLUMNS, analyze_survey


def _write_summary(
    path: Path,
    synthetic: bool,
    base_beta: float,
    summary: dict[str, float],
    break_even: float | list[float] | None,
    break_even_statement: str,
    pooled_ratio: float,
    distribution: str,
    alpha_disp: float,
    serving_comparison: pd.DataFrame,
    data_path: str | None,
    n_days: int,
    total_observations: int,
    profit_decomposition: pd.DataFrame,
    survey_elasticity_ci: tuple[float, float] | None,
    delta_sweep_insight: str | None,
    reference_price: float,
    cost_per_serving: float,
    demand_scale: float,
) -> None:
    crossings = break_even if isinstance(break_even, list) else [break_even] if break_even is not None else []
    break_even_text = ", ".join(f"{value:.3f}" for value in crossings) if crossings else "no crossing in range"
    provenance = "SYNTHETIC illustrative profile" if synthetic else f"observed dataset `{data_path}`"
    fitted_total = summary.get("fitted_total", 0)
    if synthetic:
        panel_description = f"The fitted panel contains {n_days:,} synthetic calendar days and {total_observations:,} date-hour observations."
        dataset_note = "The synthetic profile is illustrative only."
    else:
        panel_description = (
            f"The fitted panel contains {n_days:,} calendar days, {total_observations:,} date-hour observations, "
            f"and {int(fitted_total):,} source coffee servings pooled across three locations. "
            f"Demand means were scaled by {demand_scale:.4f} to an average source outlet. "
            "The sales source supplies an hourly shape only; it is not India-specific demand data."
        )
        dataset_note = "Maven Roasters is a fictional New York business; these are transaction-like records, not an Indian cafe. Servings are used as a proxy for demand."
    volume_effect = float(profit_decomposition["volume_effect_at_flat_contribution"].sum())
    contribution_effect = float(profit_decomposition["unit_contribution_effect_at_dynamic_quantity"].sum())
    driver_interpretation = (
        f"At these settings, the modeled quantity/serving response adds ₹{volume_effect:.2f} per day, "
        f"but the unit contribution change contributes ₹{contribution_effect:.2f}; the latter is the larger effect, "
        "so dynamic pricing lowers expected contribution profit at the configured deltas."
        if volume_effect >= 0 and contribution_effect < 0 and volume_effect + contribution_effect < 0
        else "Read the two components as model-based accounting drivers, not isolated causal effects."
    )
    survey_note = ""
    if survey_elasticity_ci is not None:
        beta_interval = (-survey_elasticity_ci[1], -survey_elasticity_ci[0])
        includes_break_even = any(beta_interval[0] <= crossing <= beta_interval[1] for crossing in crossings)
        uncertainty_note = (
            " This interval spans at least one estimated break-even crossing, so uncertainty in the discount-side proxy can change the pricing conclusion."
            if includes_break_even
            else ""
        )
        survey_note = (
            f"The discount-side power-law beta proxy is {abs(base_beta):.3f} "
            f"(respondent-bootstrap 95% interval {survey_elasticity_ci[0]:.3f}–{survey_elasticity_ci[1]:.3f}); "
            "it is not a revealed-demand elasticity. Surcharge response uses the fitted hurdle-Weibull "
            "stated-WTP curve; its respondent-bootstrap parameter uncertainty is reported in the survey analysis "
            f"but not propagated through the simulation.{uncertainty_note}"
        )
    serving_row = serving_comparison.loc[
        np.isclose(serving_comparison["beta"], base_beta)
    ].iloc[0]
    serving_table = f"""| Summary statistic | Flat pricing (servings/day) | Dynamic pricing (servings/day) | Dynamic − flat |
|---|---:|---:|---:|
| Mean | {serving_row['flat_servings_mean']:.1f} | {serving_row['dynamic_servings_mean']:.1f} | {serving_row['servings_mean_difference']:+.1f} |
| Standard deviation | {serving_row['flat_servings_std']:.1f} | {serving_row['dynamic_servings_std']:.1f} | — |
| 5th percentile | {serving_row['flat_servings_p05']:.1f} | {serving_row['dynamic_servings_p05']:.1f} | — |
| 95th percentile | {serving_row['flat_servings_p95']:.1f} | {serving_row['dynamic_servings_p95']:.1f} | — |
| Mean difference 95% CI | — | — | {serving_row['servings_ci_lower']:+.1f} to {serving_row['servings_ci_upper']:+.1f} |"""
    text = f"""# Coffee pricing simulation summary

Data source: **{provenance}**.

{panel_description}

{dataset_note}

The simulation uses INR throughout, with a reference coffee price P0 of ₹{reference_price:.2f}. Surcharge response uses the fitted hurdle-Weibull stated-WTP curve; discount response uses a power law with beta = {base_beta:g}. The model subtracts a variable cost of **₹{cost_per_serving:.2f} per serving** from each sale. Flat pricing sold an average of {summary['flat_servings_mean']:.1f} servings/day and produced mean daily contribution profit of ₹{summary['flat_profit_mean']:.2f}; dynamic pricing sold {summary['dynamic_servings_mean']:.1f} servings/day and produced ₹{summary['dynamic_profit_mean']:.2f}. The paired mean profit difference (dynamic minus flat) was ₹{summary['mean_difference']:.2f} (95% CI ₹{summary['ci_lower']:.2f} to ₹{summary['ci_upper']:.2f}); dynamic pricing won on {summary['dynamic_profit_win_rate']:.1%} of simulated days. Per-run simulated totals are in `daily_profits.csv` under `flat_servings` and `dynamic_servings`.

## Servings comparison at the base discount-response beta

The table summarizes total servings sold per simulated day across {int(summary.get('n_runs', 0)):,} runs. Counts represent servings, not necessarily unique customers.

{serving_table}

See `serving_comparison.csv` for statistics across the full beta sweep, `daily_profits.csv` for each simulated run, and `daily_servings_distribution.png` / `mean_servings_by_beta.png` for visual comparisons.

{"With the optional price-matched flat baseline, its mean daily contribution profit was " + f"₹{summary['price_matched_flat_profit_mean']:.2f} and dynamic minus price-matched-flat mean contribution profit was ₹{summary['dynamic_minus_price_matched_profit']:.2f}." if "price_matched_flat_profit_mean" in summary else ""}

Estimated contribution-profit break-even discount-response beta crossing(s): **{break_even_text}**. {break_even_statement} The pooled variance-to-mean ratio was {pooled_ratio:.3f}; simulation used **{distribution}** sampling (NB2 alpha = {alpha_disp:.5g}).

## Contribution-profit drivers at the base discount-response beta

The model's expected dynamic-minus-flat contribution-profit change decomposes into **₹{volume_effect:.2f}** from the quantity/serving response (valued at the flat contribution per serving) and **₹{contribution_effect:.2f}** from the unit-contribution change (valued at dynamic expected quantity). The sum is **₹{volume_effect + contribution_effect:.2f}** per day. {driver_interpretation} This accounting decomposition explains the model result conditional on its demand assumptions; it is not causal evidence from an experiment.

{survey_note}

{delta_sweep_insight or ""}

## Limitations

- Surcharge response uses the fitted stated-WTP survival curve; discount response uses a power-law proxy. Neither is revealed-demand elasticity, and neither is estimated from randomized purchases.
- Observed sales understate true peak demand if the cafe was capacity-limited.
- One shared beta is assumed across all hours; peak customers may be less price-sensitive.
- Profit includes only the assumed per-serving coffee cost; fixed costs, labor, rent, tax, waste, and other variable costs are not modeled.
"""
    path.write_text(text, encoding="utf-8")


def run(config_path: str = "config.yaml", cli_args: list[str] | None = None) -> pd.DataFrame:
    """Run the full estimation, simulation, sweep, plotting, and reporting pipeline."""
    config = load_config(config_path, cli_args)
    output_dir = Path(config.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    survey_ci: tuple[float, float] | None = None
    retention_model: RetentionModel | None = None
    has_beta_override = any(
        argument == "--base_beta" or argument.startswith("--base_beta=")
        for argument in (cli_args or [])
    )
    has_price_override = any(
        argument == "--p0" or argument.startswith("--p0=")
        for argument in (cli_args or [])
    )
    if config.survey_path:
        survey_path = Path(config.survey_path)
        if not survey_path.is_file():
            raise FileNotFoundError(f"Configured survey_path does not exist: {survey_path}")
        survey_responses = pd.read_csv(survey_path, usecols=SURVEY_COLUMNS)
        survey_estimate = estimate_survey_elasticity(survey_responses)
        retention_model = RetentionModel(
            survey_estimate.zero_premium_share,
            survey_estimate.weibull_shape,
            survey_estimate.weibull_scale,
            survey_estimate.censor_limit,
        )
        survey_stats = analyze_survey(
            survey_responses,
            survey_estimate,
            output_dir,
            bootstrap_samples=config.survey_bootstrap_samples,
            seed=config.seed,
        )
        survey_ci = survey_stats["elasticity_ci"]
        if config.use_survey_base_price and not has_price_override:
            config.p0 = survey_estimate.mean_base_price
            config.validate()
            print(f"Refreshed INR reference price from paid survey responses: ₹{config.p0:.2f}.")
        if config.use_survey_elasticity and not has_beta_override:
            config.base_beta = survey_estimate.beta
            beta_values = config.get_beta_values()
            beta_values.extend([-survey_ci[1], -survey_ci[0]])
            config.beta_values = sorted(set(round(value, 10) for value in beta_values))
            config.validate()
            print(
                f"Refreshed discount-response beta proxy from {survey_path}: {config.base_beta:.4f} "
                f"(bootstrap interval {survey_ci[0]:.4f}–{survey_ci[1]:.4f}); "
                f"surcharge retention fit: zero-premium hurdle={retention_model.zero_premium_share:.1%}, "
                f"Weibull shape={retention_model.weibull_shape:.3f}, scale={retention_model.weibull_scale:.4f}."
            )
        else:
            print(f"Survey analysis refreshed; simulation beta remains configured at {config.base_beta:.4f}.")
    elif config.use_survey_elasticity:
        raise ValueError("use_survey_elasticity is true but survey_path is not configured.")

    counts, synthetic = load_hourly_counts(config)
    fitted, pooled_ratio, distribution, alpha_disp = fit_demand(
        counts, config, summary_path=output_dir / "glm_summary.txt"
    )
    fitted = scale_demand_to_target(fitted, config.demand_scale)
    fitted.to_csv(output_dir / "fitted_params.csv", index=False)

    hours = fitted["hour"].astype(int).tolist()
    lambda0 = fitted["lambda0"].to_numpy(dtype=float)
    flat_prices, dynamic_prices = make_prices(lambda0, hours, config)
    flat_avg = weighted_average_price(flat_prices, lambda0)
    dynamic_avg = weighted_average_price(dynamic_prices, lambda0)
    print(f"Demand-weighted average price at beta=0: flat=₹{flat_avg:.2f}; dynamic=₹{dynamic_avg:.2f}")
    profit_decomposition = expected_profit_decomposition(
        lambda0, flat_prices, dynamic_prices, config.p0, config.base_beta,
        config.cost_per_serving, hours, retention_model,
    )
    profit_decomposition["currency"] = config.currency
    profit_decomposition.to_csv(output_dir / "profit_decomposition.csv", index=False)

    price_matched_flat_price = dynamic_avg if config.price_matched_flat_baseline else None
    sweep = run_sweep(
        lambda0,
        flat_prices,
        dynamic_prices,
        config,
        distribution,
        alpha_disp,
        price_matched_flat_price,
        retention_model,
    )
    break_evens = break_even_betas(sweep)
    break_even = break_evens
    if not break_evens:
        break_even_statement = "There is no break-even crossing in the configured sweep range."
    elif len(break_evens) > 1:
        break_even_statement = (
            "The mean difference crosses zero more than once, so the win/loss relationship is non-monotonic; "
            "do not summarize this sweep with a single 'wins below/above' discount-response beta cutoff."
        )
    else:
        ordered_sweep = sweep.sort_values("beta")
        if ordered_sweep.iloc[-1]["mean_difference"] > 0:
            break_even_statement = f"Within the sweep range, dynamic pricing wins for discount-response beta values greater than {break_even:.3f} (less responsive discount-side demand)."
        elif ordered_sweep.iloc[0]["mean_difference"] > 0:
            break_even_statement = f"Within the sweep range, dynamic pricing wins for discount-response beta values less than {break_even:.3f} (more responsive discount-side demand)."
        else:
            break_even_statement = "The sweep crosses break-even, but dynamic pricing does not win consistently on either side."
    sweep["currency"] = config.currency
    sweep.to_csv(output_dir / "sweep_results.csv", index=False)
    serving_columns = [
        "beta",
        "flat_servings_mean",
        "flat_servings_std",
        "flat_servings_p05",
        "flat_servings_p95",
        "dynamic_servings_mean",
        "dynamic_servings_std",
        "dynamic_servings_p05",
        "dynamic_servings_p95",
        "servings_mean_difference",
        "servings_difference_std_error",
        "servings_ci_lower",
        "servings_ci_upper",
        "dynamic_servings_win_rate",
    ]
    serving_comparison = sweep[serving_columns].copy()
    serving_comparison.to_csv(output_dir / "serving_comparison.csv", index=False)
    base_results, _ = simulate_pair(
        lambda0,
        flat_prices,
        dynamic_prices,
        config.p0,
        config.cost_per_serving,
        config.base_beta,
        config.n_runs,
        np.random.default_rng(config.seed),
        distribution,
        alpha_disp,
        price_matched_flat_price=price_matched_flat_price,
        retention_model=retention_model,
    )
    base_summary = summarize_pair(base_results)
    base_summary["fitted_total"] = float(counts["count"].sum())
    base_summary["n_runs"] = config.n_runs
    if "price_matched_flat_profit" in base_results:
        base_summary["price_matched_flat_profit_mean"] = float(np.mean(base_results["price_matched_flat_profit"]))
        base_summary["dynamic_minus_price_matched_profit"] = float(np.mean(base_results["dynamic_profit"] - base_results["price_matched_flat_profit"]))
    daily = pd.DataFrame(
        {
            "day": np.arange(1, config.n_runs + 1),
            "beta": config.base_beta,
            "currency": config.currency,
            **base_results,
            "profit_difference": base_results["dynamic_profit"] - base_results["flat_profit"],
        }
    )
    daily.to_csv(output_dir / "daily_profits.csv", index=False)

    delta_sweep = None
    delta_sweep_insight = None
    best_delta = None
    if config.run_delta_sweep:
        delta_sweep = run_delta_sweep(
            lambda0, flat_prices, hours, config, distribution, alpha_disp, retention_model
        )
        delta_sweep["currency"] = config.currency
        delta_sweep.to_csv(output_dir / "delta_sweep_results.csv", index=False)
        best_delta = (
            delta_sweep.sort_values(["beta", "mean_difference"], ascending=[True, False])
            .groupby("beta", as_index=False)
            .first()
        )
        best_delta.to_csv(output_dir / "best_delta_by_beta.csv", index=False)
        best_at_base = best_delta.loc[np.isclose(best_delta["beta"], config.base_beta)]
        if not best_at_base.empty:
            best_row = best_at_base.iloc[0]
            boundary = np.isclose(best_row["delta"], min(config.delta_values or [best_row["delta"]])) or np.isclose(
                best_row["delta"], max(config.delta_values or [best_row["delta"]])
            )
            boundary_note = " This is at the edge of the tested delta range, so it is not evidence of a true optimum." if boundary else ""
            delta_sweep_insight = (
                f"The best tested symmetric peak/off-peak delta at base beta was {best_row['delta']:.1%} "
                    f"(simulated mean dynamic-minus-flat contribution profit ₹{best_row['mean_difference']:.2f}/day).{boundary_note} "
                "The result is highly conditional on the stated-WTP surcharge curve and assumed discount-response form."
            )
    if config.plot:
        create_plots(
            output_dir, fitted, sweep, daily, config.base_beta, break_even,
            delta_sweep, profit_decomposition,
        )

    base_row = sweep.loc[np.isclose(sweep["beta"], config.base_beta)].iloc[0].to_dict()
    analytic_flat = expected_profit(
        lambda0, flat_prices, config.p0, config.base_beta, config.cost_per_serving, retention_model
    )
    analytic_dynamic = expected_profit(
        lambda0, dynamic_prices, config.p0, config.base_beta, config.cost_per_serving, retention_model
    )
    for key, analytic in (("flat_profit_mean", analytic_flat), ("dynamic_profit_mean", analytic_dynamic)):
        std_key = "flat_profit_std" if key == "flat_profit_mean" else "dynamic_profit_std"
        tolerance = max(4 * float(base_row[std_key]) / np.sqrt(config.n_runs), 1e-8)
        if abs(float(base_row[key]) - analytic) > tolerance:
            warnings.warn(f"Monte Carlo {key} differs from analytic expected contribution profit by more than 4 standard errors.", RuntimeWarning)
    zero_results, _ = simulate_pair(
        lambda0, flat_prices, dynamic_prices, config.p0, config.cost_per_serving,
        0.0, config.n_runs,
        np.random.default_rng(config.seed + 1), distribution, alpha_disp,
        retention_model=retention_model,
    )
    zero_summary = summarize_pair(zero_results)
    zero_dynamic_expected = expected_profit(
        lambda0, dynamic_prices, config.p0, 0.0, config.cost_per_serving, retention_model
    )
    zero_tolerance = max(4 * zero_summary["dynamic_profit_std"] / np.sqrt(config.n_runs), 1e-8)
    if abs(zero_summary["dynamic_profit_mean"] - zero_dynamic_expected) > zero_tolerance:
        warnings.warn("Discount-beta=0 dynamic profit differs from its analytic expectation by more than 4 standard errors.", RuntimeWarning)
    print(f"Distribution: {distribution}; pooled variance/mean ratio={pooled_ratio:.3f}; NB alpha={alpha_disp:.5g}")
    print(f"Expected base-case contribution-profit drivers: volume effect=₹{profit_decomposition['volume_effect_at_flat_contribution'].sum():.2f}; unit contribution effect=₹{profit_decomposition['unit_contribution_effect_at_dynamic_quantity'].sum():.2f}; net=₹{profit_decomposition['total_profit_difference'].sum():.2f}.")
    if best_delta is not None:
        best_at_base = best_delta.loc[np.isclose(best_delta["beta"], config.base_beta)]
        if not best_at_base.empty:
            print(f"Best tested symmetric peak/off-peak delta at base beta: {best_at_base.iloc[0]['delta']:.1%} (mean difference ₹{best_at_base.iloc[0]['mean_difference']:.2f}).")
    print(f"Training panel: {counts['date'].nunique():,} days x {counts['hour'].nunique()} hours; {len(counts):,} date-hour rows; {int(counts['count'].sum()):,} coffee servings.")
    print("\nFitted expected hourly coffee servings (weekday-weighted):")
    print(fitted[["hour", "observed_mean", "lambda0", "variance_mean_ratio"]].to_string(index=False, float_format=lambda value: f"{value:.2f}"))
    print(f"Base discount-response beta={config.base_beta:g}: flat contribution profit=₹{base_summary['flat_profit_mean']:.2f}, dynamic contribution profit=₹{base_summary['dynamic_profit_mean']:.2f}, difference=₹{base_summary['mean_difference']:.2f} (95% CI ₹{base_summary['ci_lower']:.2f}, ₹{base_summary['ci_upper']:.2f}), win rate={base_summary['dynamic_profit_win_rate']:.1%}")
    print(f"Discount beta=0 check (surcharge retention remains fitted): dynamic contribution profit=₹{zero_summary['dynamic_profit_mean']:.2f}, analytic expectation=₹{zero_dynamic_expected:.2f}; flat expectation=₹{expected_profit(lambda0, flat_prices, config.p0, 0.0, config.cost_per_serving, retention_model):.2f}")
    if "price_matched_flat_profit_mean" in base_summary:
        print(f"Price-matched flat baseline at base beta: flat contribution profit=₹{base_summary['price_matched_flat_profit_mean']:.2f}, dynamic minus baseline=₹{base_summary['dynamic_minus_price_matched_profit']:.2f}")
    print("\nDiscount-response beta sweep (contribution-profit values are INR/day):")
    print(sweep[["beta", "flat_profit_mean", "dynamic_profit_mean", "mean_difference", "ci_lower", "ci_upper", "dynamic_profit_win_rate"]].to_string(index=False, float_format=lambda value: f"{value:.3f}"))
    if len(break_evens) > 1:
        print(f"\nBreak-even discount-response beta crossings: {', '.join(f'{value:.3f}' for value in break_evens)}. {break_even_statement}")
    elif break_evens:
        print(f"\nBreak-even discount-response beta: {break_evens[0]:.3f}. {break_even_statement}")
    else:
        print("\nBreak-even discount-response beta: no crossing in range")
    _write_summary(
        output_dir / "summary.md", synthetic, config.base_beta, base_summary,
        break_even, break_even_statement, pooled_ratio, distribution, alpha_disp,
        serving_comparison, config.data_path, counts["date"].nunique(), len(counts),
        profit_decomposition, survey_ci, delta_sweep_insight, config.p0,
        config.cost_per_serving, config.demand_scale,
    )
    return sweep


if __name__ == "__main__":
    run(sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("--") else "config.yaml", sys.argv[1:] if len(sys.argv) > 1 and sys.argv[1].startswith("--") else sys.argv[2:])
