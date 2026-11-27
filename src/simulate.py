"""Pricing construction and paired Monte Carlo simulation."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy.stats import nbinom, poisson

from src.config import Config
from src.survey import RetentionModel


@dataclass
class LatentDraws:
    """Random variates shared by both schemes to implement common random numbers."""

    uniforms: np.ndarray
    gamma_multipliers: np.ndarray | None = None


def make_prices(
    lambda0: np.ndarray,
    hours: list[int],
    config: Config,
    delta_peak: float | None = None,
    delta_off: float | None = None,
) -> tuple[np.ndarray, np.ndarray]:
    """Build flat and hour-specific dynamic prices, optionally deriving hour classes."""
    peak_delta = config.delta_peak if delta_peak is None else delta_peak
    off_delta = config.delta_off if delta_off is None else delta_off
    if config.derive_hours:
        peak_cutoff = np.quantile(lambda0, config.peak_quantile)
        off_cutoff = np.quantile(lambda0, config.off_peak_quantile)
        peak = {hour for hour, value in zip(hours, lambda0) if value >= peak_cutoff}
        off = {hour for hour, value in zip(hours, lambda0) if value <= off_cutoff}
        off -= peak
    else:
        peak, off = set(config.peak_hours or []), set(config.off_peak_hours or [])
    dynamic = np.array(
        [config.p0 * (1 + peak_delta) if h in peak else config.p0 * (1 - off_delta) if h in off else config.p0 for h in hours],
        dtype=float,
    )
    return np.full(len(hours), config.p0, dtype=float), dynamic


def demand_means(
    lambda0: np.ndarray,
    prices: np.ndarray,
    p0: float,
    beta: float,
    retention_model: RetentionModel | None = None,
) -> np.ndarray:
    """Apply WTP retention to surcharges and power-law response to discounts."""
    if beta > 0:
        raise ValueError("beta must be <= 0.")
    price_ratios = prices / p0
    response = np.power(price_ratios, beta)
    if retention_model is not None:
        surcharge = price_ratios > 1
        response[surcharge] = retention_model.retention_probability(price_ratios[surcharge] - 1)
    return lambda0 * response


def create_latent_draws(n_runs: int, n_hours: int, rng: np.random.Generator, alpha_disp: float = 0.0) -> LatentDraws:
    """Create latent variates reused for each pricing scheme and elasticity."""
    uniforms = rng.random((n_runs, n_hours))
    gamma_multipliers = None
    if alpha_disp > 0:
        gamma_multipliers = rng.gamma(shape=1 / alpha_disp, scale=alpha_disp, size=(n_runs, n_hours))
    return LatentDraws(uniforms=uniforms, gamma_multipliers=gamma_multipliers)


def sample_counts(means: np.ndarray, latent: LatentDraws, distribution: str, alpha_disp: float) -> np.ndarray:
    """Sample counts with fixed means, using shared gamma multipliers for NB2 draws."""
    if distribution == "poisson":
        return poisson.ppf(latent.uniforms, means).astype(np.int64)
    if distribution != "negbin" or alpha_disp <= 0 or latent.gamma_multipliers is None:
        raise ValueError("Negative Binomial sampling requires distribution='negbin', positive alpha_disp, and gamma draws.")
    mixed_means = means * latent.gamma_multipliers
    # Shared uniforms and Gamma multipliers couple both schemes while preserving each marginal NB2 distribution.
    return poisson.ppf(latent.uniforms, mixed_means).astype(np.int64)


def simulate_pair(
    lambda0: np.ndarray,
    flat_prices: np.ndarray,
    dynamic_prices: np.ndarray,
    p0: float,
    cost_per_serving: float,
    beta: float,
    n_runs: int,
    rng: np.random.Generator,
    distribution: str = "poisson",
    alpha_disp: float = 0.0,
    latent: LatentDraws | None = None,
    price_matched_flat_price: float | None = None,
    retention_model: RetentionModel | None = None,
) -> tuple[dict[str, np.ndarray], LatentDraws]:
    """Simulate paired daily contribution profit under flat and dynamic prices."""
    if latent is None:
        latent = create_latent_draws(n_runs, len(lambda0), rng, alpha_disp if distribution == "negbin" else 0.0)
    flat_means = demand_means(lambda0, flat_prices, p0, beta, retention_model)
    dynamic_means = demand_means(lambda0, dynamic_prices, p0, beta, retention_model)
    flat_counts = sample_counts(flat_means, latent, distribution, alpha_disp)
    dynamic_counts = sample_counts(dynamic_means, latent, distribution, alpha_disp)
    results = {
        "flat_servings": flat_counts.sum(axis=1),
        "dynamic_servings": dynamic_counts.sum(axis=1),
        "flat_profit": flat_counts @ (flat_prices - cost_per_serving),
        "dynamic_profit": dynamic_counts @ (dynamic_prices - cost_per_serving),
    }
    if price_matched_flat_price is not None:
        matched_prices = np.full(len(lambda0), price_matched_flat_price, dtype=float)
        matched_counts = sample_counts(
            demand_means(lambda0, matched_prices, p0, beta, retention_model),
            latent,
            distribution,
            alpha_disp,
        )
        results["price_matched_flat_servings"] = matched_counts.sum(axis=1)
        results["price_matched_flat_profit"] = matched_counts @ (matched_prices - cost_per_serving)
    return results, latent


def summarize_pair(results: dict[str, np.ndarray]) -> dict[str, float]:
    """Calculate contribution-profit summaries and paired-difference uncertainty."""
    flat = results["flat_profit"]
    dynamic = results["dynamic_profit"]
    diff = dynamic - flat
    standard_error = float(np.std(diff, ddof=1) / np.sqrt(len(diff))) if len(diff) > 1 else 0.0
    flat_servings = results["flat_servings"]
    dynamic_servings = results["dynamic_servings"]
    servings_diff = dynamic_servings - flat_servings
    servings_standard_error = (
        float(np.std(servings_diff, ddof=1) / np.sqrt(len(servings_diff)))
        if len(servings_diff) > 1
        else 0.0
    )
    return {
        "flat_servings_mean": float(np.mean(results["flat_servings"])),
        "flat_servings_std": float(np.std(flat_servings, ddof=1)) if len(flat_servings) > 1 else 0.0,
        "flat_servings_p05": float(np.quantile(flat_servings, 0.05)),
        "flat_servings_p95": float(np.quantile(flat_servings, 0.95)),
        "dynamic_servings_mean": float(np.mean(results["dynamic_servings"])),
        "dynamic_servings_std": float(np.std(dynamic_servings, ddof=1)) if len(dynamic_servings) > 1 else 0.0,
        "dynamic_servings_p05": float(np.quantile(dynamic_servings, 0.05)),
        "dynamic_servings_p95": float(np.quantile(dynamic_servings, 0.95)),
        "servings_mean_difference": float(np.mean(servings_diff)),
        "servings_difference_std_error": servings_standard_error,
        "servings_ci_lower": float(np.mean(servings_diff) - 1.96 * servings_standard_error),
        "servings_ci_upper": float(np.mean(servings_diff) + 1.96 * servings_standard_error),
        "dynamic_servings_win_rate": float(np.mean(servings_diff > 0)),
        "flat_profit_mean": float(np.mean(flat)),
        "flat_profit_std": float(np.std(flat, ddof=1)) if len(flat) > 1 else 0.0,
        "flat_profit_p05": float(np.quantile(flat, 0.05)),
        "flat_profit_p95": float(np.quantile(flat, 0.95)),
        "dynamic_profit_mean": float(np.mean(dynamic)),
        "dynamic_profit_std": float(np.std(dynamic, ddof=1)) if len(dynamic) > 1 else 0.0,
        "dynamic_profit_p05": float(np.quantile(dynamic, 0.05)),
        "dynamic_profit_p95": float(np.quantile(dynamic, 0.95)),
        "mean_difference": float(np.mean(diff)),
        "profit_difference_std_error": standard_error,
        "ci_lower": float(np.mean(diff) - 1.96 * standard_error),
        "ci_upper": float(np.mean(diff) + 1.96 * standard_error),
        "dynamic_profit_win_rate": float(np.mean(diff > 0)),
    }


def weighted_average_price(prices: np.ndarray, lambda0: np.ndarray) -> float:
    """Compute price averaged by expected customer volume at beta=0."""
    return float(np.average(prices, weights=lambda0))


def expected_profit(
    lambda0: np.ndarray,
    prices: np.ndarray,
    p0: float,
    beta: float,
    cost_per_serving: float,
    retention_model: RetentionModel | None = None,
) -> float:
    """Calculate expected daily contribution profit after per-serving variable cost."""
    return float(
        np.sum(demand_means(lambda0, prices, p0, beta, retention_model) * (prices - cost_per_serving))
    )


def expected_profit_decomposition(
    lambda0: np.ndarray,
    flat_prices: np.ndarray,
    dynamic_prices: np.ndarray,
    p0: float,
    beta: float,
    cost_per_serving: float,
    hours: list[int],
    retention_model: RetentionModel | None = None,
) -> pd.DataFrame:
    """Attribute profit change into volume and unit-contribution-margin effects."""
    flat_quantity = demand_means(lambda0, flat_prices, p0, beta, retention_model)
    dynamic_quantity = demand_means(lambda0, dynamic_prices, p0, beta, retention_model)
    flat_margin = flat_prices - cost_per_serving
    dynamic_margin = dynamic_prices - cost_per_serving
    flat_profit = flat_quantity * flat_margin
    dynamic_profit = dynamic_quantity * dynamic_margin
    quantity_effect = (dynamic_quantity - flat_quantity) * flat_margin
    margin_effect = dynamic_quantity * (dynamic_margin - flat_margin)
    return pd.DataFrame(
        {
            "hour": hours,
            "flat_expected_quantity": flat_quantity,
            "dynamic_expected_quantity": dynamic_quantity,
            "flat_price": flat_prices,
            "dynamic_price": dynamic_prices,
            "unit_cost": cost_per_serving,
            "flat_unit_contribution": flat_margin,
            "dynamic_unit_contribution": dynamic_margin,
            "flat_expected_profit": flat_profit,
            "dynamic_expected_profit": dynamic_profit,
            "volume_effect_at_flat_contribution": quantity_effect,
            "unit_contribution_effect_at_dynamic_quantity": margin_effect,
            "total_profit_difference": dynamic_profit - flat_profit,
        }
    )


def break_even_betas(sweep: pd.DataFrame) -> list[float]:
    """Interpolate every zero crossing of mean paired difference."""
    ordered = sweep.sort_values("beta")
    betas = ordered["beta"].to_numpy(dtype=float)
    diffs = ordered["mean_difference"].to_numpy(dtype=float)
    crossings: list[float] = []
    for index in range(len(diffs) - 1):
        if diffs[index] == 0:
            crossings.append(float(betas[index]))
        if diffs[index] * diffs[index + 1] < 0:
            crossings.append(
                float(betas[index] + (0 - diffs[index]) * (betas[index + 1] - betas[index]) / (diffs[index + 1] - diffs[index]))
            )
    if len(diffs) and diffs[-1] == 0:
        crossings.append(float(betas[-1]))
    return sorted(set(round(value, 12) for value in crossings))


def break_even_beta(sweep: pd.DataFrame) -> float | None:
    """Return the first crossing for callers that require a single marker."""
    crossings = break_even_betas(sweep)
    return crossings[0] if crossings else None
