import numpy as np
import pandas as pd

from src.config import Config, load_config
from src.data import load_hourly_counts
from src.fit import fit_demand, scale_demand_to_target
from scripts.prepare_coffee_dataset import aggregate_coffee_transactions
from src.survey import PREMIUM_COLUMN, PRICE_COLUMN, RetentionModel, estimate_survey_elasticity
from src.survey_analysis import analyze_survey, prepare_responses
from src.simulate import (
    break_even_beta,
    break_even_betas,
    create_latent_draws,
    demand_means,
    expected_profit,
    expected_profit_decomposition,
    sample_counts,
    simulate_pair,
    summarize_pair,
)


def test_analytic_profit_and_beta_zero():
    lam = np.array([4.0, 12.0, 7.0])
    prices = np.array([100.0, 110.0, 90.0])
    cost = 50.0
    assert expected_profit(lam, prices, 100.0, 0, cost) == np.sum(lam * (prices - cost))
    assert np.allclose(demand_means(lam, prices, 100.0, 0), lam)
    simulated, _ = simulate_pair(
        lam, np.full(3, 100.0), prices, 100.0, cost, 0, 20_000, np.random.default_rng(11)
    )
    estimate = simulated["dynamic_profit"].mean()
    standard_error = simulated["dynamic_profit"].std(ddof=1) / np.sqrt(len(simulated["dynamic_profit"]))
    assert abs(estimate - expected_profit(lam, prices, 100.0, 0, cost)) <= 4 * standard_error


def test_hurdle_weibull_retention_models_surcharge_and_discount_separately():
    model = RetentionModel(
        zero_premium_share=0.4,
        weibull_shape=1.2,
        weibull_scale=0.25,
        censor_limit=0.5,
    )
    prices = np.array([100.0, 103.0, 85.0])
    means = demand_means(np.ones(3), prices, 100.0, -2.0, model)
    assert means[0] == 1.0
    assert np.isclose(means[1], model.retention_probability(0.03))
    assert np.isclose(means[2], 0.85 ** -2.0)


def test_profit_decomposition_sums_to_dynamic_minus_flat():
    lam = np.array([4.0, 12.0, 7.0])
    flat = np.full(3, 100.0)
    dynamic = np.array([110.0, 90.0, 100.0])
    cost = 50.0
    result = expected_profit_decomposition(lam, flat, dynamic, 100.0, -1.2, cost, [8, 9, 10])
    assert np.allclose(
        result["volume_effect_at_flat_contribution"] + result["unit_contribution_effect_at_dynamic_quantity"],
        result["total_profit_difference"],
    )
    assert np.allclose(result["total_profit_difference"], result["dynamic_expected_profit"] - result["flat_expected_profit"])


def test_reproducibility_and_shared_random_numbers():
    lam = np.array([4.0, 12.0, 7.0])
    flat = np.full(3, 100.0)
    dynamic = np.array([110.0, 90.0, 100.0])
    first, _ = simulate_pair(lam, flat, dynamic, 100.0, 50.0, -1.1, 500, np.random.default_rng(7))
    second, _ = simulate_pair(lam, flat, dynamic, 100.0, 50.0, -1.1, 500, np.random.default_rng(7))
    assert np.array_equal(first["flat_profit"], second["flat_profit"])
    assert np.array_equal(first["dynamic_profit"], second["dynamic_profit"])
    stats = summarize_pair(first)
    assert "flat_servings_p05" in stats
    assert "dynamic_servings_p95" in stats
    assert stats["servings_mean_difference"] == np.mean(first["dynamic_servings"] - first["flat_servings"])
    assert first["flat_servings"].shape == (500,)
    assert first["dynamic_servings"].shape == (500,)
    assert stats["flat_servings_mean"] == np.mean(first["flat_servings"])


def test_price_matched_flat_baseline_uses_contribution_profit():
    lam = np.array([4.0, 12.0])
    flat = np.full(2, 100.0)
    dynamic = np.array([110.0, 90.0])
    results, _ = simulate_pair(
        lam, flat, dynamic, 100.0, 50.0, 0, 10, np.random.default_rng(13),
        price_matched_flat_price=100.0,
    )
    np.testing.assert_array_equal(results["price_matched_flat_profit"], results["flat_profit"])


def test_negative_binomial_keeps_mean_and_increases_variance():
    rng = np.random.default_rng(5)
    latent = create_latent_draws(100_000, 1, rng, alpha_disp=0.8)
    means = np.full((100_000, 1), 8.0)
    nb = sample_counts(means, latent, "negbin", 0.8)
    poisson_latent = create_latent_draws(100_000, 1, np.random.default_rng(6))
    pois = sample_counts(means, poisson_latent, "poisson", 0.0)
    assert abs(nb.mean() - 8) < 0.15
    assert abs(pois.mean() - 8) < 0.15
    assert nb.var() > pois.var()


def test_zero_sales_hours_are_included(tmp_path):
    source = tmp_path / "hours.csv"
    pd.DataFrame({"date": ["2024-01-01"], "hour": [8], "count": [3]}).to_csv(source, index=False)
    config = Config(
        data_path=str(source),
        data_format="aggregated",
        opening_hours=[8, 9],
        date_column="date",
        hour_column="hour",
        count_column="count",
    )
    config.validate()
    counts, synthetic = load_hourly_counts(config)
    assert not synthetic
    assert counts.set_index("hour")["count"].to_dict() == {8: 3, 9: 0}


def test_break_even_interpolates():
    frame = pd.DataFrame({"beta": [-2.0, -1.0, 0.0], "mean_difference": [-4.0, 0.0, 2.0]})
    assert break_even_beta(frame) == -1.0
    multiple = pd.DataFrame({"beta": [-3.0, -2.0, -1.0, 0.0], "mean_difference": [1.0, -1.0, 1.0, -1.0]})
    assert break_even_betas(multiple) == [-2.5, -1.5, -0.5]


def test_invalid_configuration():
    config = Config(n_runs=0, opening_hours=[9])
    try:
        config.validate()
    except ValueError as exc:
        assert "n_runs" in str(exc)
    else:
        raise AssertionError("Invalid n_runs should be rejected.")


def test_cli_overrides_list_fields(tmp_path):
    config_file = tmp_path / "config.yaml"
    config_file.write_text("opening_hours: [7, 8]\nbeta_values: null\n", encoding="utf-8")
    config = load_config(config_file, ["--opening_hours", "9,10", "--beta_values", "-2,-1"])
    assert config.opening_hours == [9, 10]
    assert config.beta_values == [-2.0, -1.0]


def test_beta_sweep_deduplicates_base_case_precision():
    config = Config(
        opening_hours=[9],
        base_beta=-7.275772456451841,
        beta_values=[-7.27577246, -3.0],
    )
    config.validate()
    values = config.get_beta_values()
    assert values.count(-7.27577246) == 1


def test_fit_uses_hour_specific_zero_filled_counts():
    config = Config(opening_hours=[8, 9], dispersion_mode="poisson")
    config.validate()
    counts = pd.DataFrame(
        [{"date": pd.Timestamp("2024-01-01") + pd.Timedelta(days=day), "hour": hour, "count": count, "weekday": day % 7}
         for day in range(28)
         for hour, count in ((8, 10 + day % 3), (9, 4 + day % 2))]
    )
    fitted, ratio, distribution, alpha = fit_demand(counts, config)
    assert fitted["lambda0"].notna().all()
    assert fitted.loc[fitted["hour"] == 8, "lambda0"].iloc[0] > fitted.loc[fitted["hour"] == 9, "lambda0"].iloc[0]
    assert ratio > 0
    assert distribution == "poisson"
    assert alpha == 0


def test_demand_scaling_preserves_source_and_scales_mean():
    hourly = pd.DataFrame({"lambda0": [12.0, 30.0], "observed_mean": [12.0, 30.0]})
    scaled = scale_demand_to_target(hourly, 1 / 3)
    assert scaled["lambda0"].tolist() == [4.0, 10.0]
    assert scaled["lambda0_source_chain"].tolist() == [12.0, 30.0]
    assert scaled["demand_scale"].tolist() == [1 / 3, 1 / 3]


def test_coffee_dataset_import_filters_and_sums_servings():
    transactions = pd.DataFrame(
        {
            "transaction_date": ["01/01/23", "01/01/23", "01/02/23"],
            "transaction_time": ["08:15:00", "08:40:00", "09:05:00"],
            "transaction_qty": [2, 1, 4],
            "product_category": ["Coffee", "Coffee", "Tea"],
        }
    )
    panel = aggregate_coffee_transactions(transactions, [8, 9])
    assert panel["count"].sum() == 3
    assert panel.loc[(panel["date"] == pd.Timestamp("2023-01-01")) & (panel["hour"] == 8), "count"].iloc[0] == 3
    assert panel.loc[(panel["date"] == pd.Timestamp("2023-01-01")) & (panel["hour"] == 9), "count"].iloc[0] == 0
    assert panel.loc[(panel["date"] == pd.Timestamp("2023-01-02")), "count"].sum() == 0


def test_survey_elasticity_excludes_self_made_and_uses_all_thresholds():
    survey = pd.DataFrame(
        {
            PRICE_COLUMN: ["100", "100", "I make it myself", "100"],
            PREMIUM_COLUMN: ["Not willing to pay extra", "+10 to 20 Rs", "+5 to 10 Rs", "I would pay any amount for my coffee"],
        }
    )
    estimate = estimate_survey_elasticity(survey)
    assert estimate.total_responses == 4
    assert estimate.eligible_responses == 3
    assert estimate.self_made_excluded == 1
    assert estimate.censored_any_amount == 1
    assert estimate.mean_base_price == 100
    assert estimate.beta == -estimate.discount_elasticity_proxy
    assert estimate.discount_elasticity_proxy > 0
    assert estimate.zero_premium_share == 1 / 3
    first_curve_row = estimate.retention_curve.iloc[0]
    assert np.isclose(first_curve_row["retention_share"], 2 / 3)
    assert np.isclose(
        first_curve_row["fitted_retention_share"],
        estimate.zero_premium_share
        + (1 - estimate.zero_premium_share)
        * np.exp(
            -np.power(
                first_curve_row["price_increase_share"] / estimate.weibull_scale,
                estimate.weibull_shape,
            )
        )
        - estimate.zero_premium_share,
    )


def test_survey_preparation_is_privacy_safe_and_segments_time():
    responses = pd.DataFrame(
        {
            PRICE_COLUMN: ["100", "I make it myself"],
            PREMIUM_COLUMN: ["+10 to 20 Rs", "Not willing to pay extra"],
            "What time of the day do you usually drink coffee?": ["10:00:00 AM", "5:30:00 PM"],
            "At a time of day when you usually don't drink coffee, how much cheaper would the coffee have to be for you to purchase it?": ["Same price", "-5 to 10 Rs"],
            "Email Address": ["private@example.com", "private2@example.com"],
            "Timestamp": ["private", "private"],
        }
    )
    prepared = prepare_responses(responses)
    assert "Email Address" not in prepared.columns
    assert "Timestamp" not in prepared.columns
    assert prepared["time_period"].tolist() == ["Morning (before noon)", "Evening (5pm onward)"]
    assert prepared["base_price"].tolist() == [100.0, 0.0]


def test_survey_analysis_writes_tables_and_charts_without_identifiers(tmp_path):
    responses = pd.DataFrame(
        {
            PRICE_COLUMN: ["100", "80-100", "65", "120"] * 5,
            PREMIUM_COLUMN: ["Not willing to pay extra", "+10 to 20 Rs", "+5 to 10 Rs", "I would pay any amount for my coffee"] * 5,
            "What time of the day do you usually drink coffee?": ["10:00:00 AM", "5:30:00 PM", "12:00:00 PM", "9:00:00 AM"] * 5,
            "At a time of day when you usually don't drink coffee, how much cheaper would the coffee have to be for you to purchase it?": ["Same price", "-5 to 10 Rs", "-0 to 5 Rs", "-15 to 20 Rs"] * 5,
        }
    )
    estimate = estimate_survey_elasticity(responses)
    stats = analyze_survey(responses, estimate, tmp_path, bootstrap_samples=100, seed=3)
    assert stats["response_count"] == 20
    assert (tmp_path / "survey_analysis.md").is_file()
    assert (tmp_path / "survey_time_period_summary.csv").is_file()
    assert (tmp_path / "survey_figures" / "willingness_to_pay_pie.png").is_file()
    assert "Email" not in "\n".join(pd.read_csv(tmp_path / "survey_numeric_summary.csv").columns)
