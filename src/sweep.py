"""Elasticity and optional price-delta sweeps."""

from __future__ import annotations

import numpy as np
import pandas as pd

from src.config import Config
from src.simulate import LatentDraws, make_prices, simulate_pair, summarize_pair
from src.survey import RetentionModel


def run_sweep(
    lambda0: np.ndarray,
    flat_prices: np.ndarray,
    dynamic_prices: np.ndarray,
    config: Config,
    distribution: str,
    alpha_disp: float,
    price_matched_flat_price: float | None = None,
    retention_model: RetentionModel | None = None,
) -> pd.DataFrame:
    """Run all beta scenarios and compare daily contribution profit."""
    rng = np.random.default_rng(config.seed)
    latent: LatentDraws | None = None
    rows = []
    for beta in config.get_beta_values():
        result, latent = simulate_pair(
            lambda0, flat_prices, dynamic_prices, config.p0, config.cost_per_serving,
            beta, config.n_runs, rng, distribution, alpha_disp,
            latent=latent,
            price_matched_flat_price=price_matched_flat_price,
            retention_model=retention_model,
        )
        row = {"beta": beta, **summarize_pair(result)}
        if "price_matched_flat_profit" in result:
            row["price_matched_flat_profit_mean"] = float(np.mean(result["price_matched_flat_profit"]))
            row["dynamic_minus_price_matched_profit"] = float(np.mean(result["dynamic_profit"] - result["price_matched_flat_profit"]))
        rows.append(row)
    return pd.DataFrame(rows).sort_values("beta").reset_index(drop=True)


def run_delta_sweep(
    lambda0: np.ndarray,
    flat_prices: np.ndarray,
    hours: list[int],
    config: Config,
    distribution: str,
    alpha_disp: float,
    retention_model: RetentionModel | None = None,
) -> pd.DataFrame:
    """Evaluate equal peak/off-peak delta adjustments across beta and delta."""
    deltas = config.delta_values or []
    latent_rng = np.random.default_rng(config.seed)
    latent = None
    rows = []
    for beta in config.get_beta_values():
        for delta in deltas:
            _, dynamic = make_prices(lambda0, hours, config, delta_peak=delta, delta_off=delta)
            result, latent = simulate_pair(
                lambda0, flat_prices, dynamic, config.p0, config.cost_per_serving, beta, config.n_runs, latent_rng,
                distribution, alpha_disp, latent=latent, retention_model=retention_model,
            )
            rows.append({"beta": beta, "delta": delta, **summarize_pair(result)})
    return pd.DataFrame(rows)
