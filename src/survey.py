"""Estimate a stated-willingness-to-pay retention elasticity from survey responses."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import minimize

PRICE_COLUMN = "How much do you usually pay for your coffee? (In Rs)"
PREMIUM_COLUMN = "At this time of the day, how much more would you be willing to pay for your coffee?"


@dataclass(frozen=True)
class SurveyElasticity:
    """Survey retention fit and discount-response power-law proxy."""

    total_responses: int
    eligible_responses: int
    self_made_excluded: int
    censored_any_amount: int
    finite_premium_responses: int
    mean_base_price: float
    mean_finite_premium: float
    mean_finite_premium_share: float
    discount_elasticity_proxy: float
    beta: float
    zero_premium_share: float
    weibull_shape: float
    weibull_scale: float
    censor_limit: float
    retention_curve: pd.DataFrame


@dataclass(frozen=True)
class RetentionModel:
    """Hurdle-Weibull survival model for stated willingness-to-pay thresholds."""

    zero_premium_share: float
    weibull_shape: float
    weibull_scale: float
    censor_limit: float

    def retention_probability(self, price_increase_share: np.ndarray | float) -> np.ndarray:
        """Return stated retention at a proportional price increase."""
        increase = np.asarray(price_increase_share, dtype=float)
        if np.any(increase < 0):
            raise ValueError("price_increase_share must be non-negative.")
        positive_survival = np.exp(-np.power(increase / self.weibull_scale, self.weibull_shape))
        retained = (1 - self.zero_premium_share) * positive_survival
        return np.where(increase == 0, 1.0, retained)


def _fit_hurdle_weibull(premium_shares: np.ndarray) -> tuple[float, float, float, float]:
    """Fit a zero-premium hurdle and Weibull tail with right-censored answers."""
    censored = np.isinf(premium_shares)
    finite = premium_shares[~censored]
    zero_premium_share = float(np.count_nonzero(finite == 0) / len(premium_shares))
    positive_finite = finite[finite > 0]
    if not len(positive_finite):
        raise ValueError("A Weibull retention tail requires at least one positive finite premium threshold.")
    censor_limit = float(np.max(positive_finite))
    observed_times = np.concatenate((positive_finite, np.full(int(censored.sum()), censor_limit)))
    events = np.concatenate(
        (np.ones(len(positive_finite), dtype=bool), np.zeros(int(censored.sum()), dtype=bool))
    )

    def negative_log_likelihood(log_parameters: np.ndarray) -> float:
        shape, scale = np.exp(log_parameters)
        scaled = observed_times / scale
        log_density = (
            np.log(shape)
            - np.log(scale)
            + (shape - 1) * (np.log(observed_times) - np.log(scale))
            - np.power(scaled, shape)
        )
        log_survival = -np.power(scaled, shape)
        return float(-np.sum(np.where(events, log_density, log_survival)))

    initial = np.log([1.0, float(np.median(observed_times))])
    fit = minimize(
        negative_log_likelihood,
        initial,
        method="L-BFGS-B",
        bounds=[(np.log(0.1), np.log(10.0)), (np.log(1e-4), np.log(100.0))],
    )
    if not fit.success or not np.isfinite(fit.fun):
        raise RuntimeError(f"Weibull retention fit failed: {fit.message}")
    shape, scale = np.exp(fit.x)
    return zero_premium_share, float(shape), float(scale), censor_limit


def _numeric_values(answer: str) -> list[float]:
    return [float(value) for value in re.findall(r"\d+(?:\.\d+)?", answer)]


def _base_price(answer: str) -> float | None:
    if "make it myself" in answer.casefold():
        return None
    values = _numeric_values(answer)
    if not values:
        raise ValueError(f"Could not parse a base coffee price from {answer!r}.")
    price = float(np.mean(values))
    if price <= 0:
        raise ValueError(f"Base coffee price must be greater than zero: {answer!r}.")
    return price


def _premium(answer: str) -> float:
    lowered = answer.casefold()
    if "any amount" in lowered:
        return math.inf
    if "not willing" in lowered:
        return 0.0
    values = _numeric_values(answer)
    if not values:
        raise ValueError(f"Could not parse a willingness-to-pay premium from {answer!r}.")
    return float(np.mean(values))


def estimate_survey_elasticity(responses: pd.DataFrame) -> SurveyElasticity:
    """Fit a hurdle-Weibull retention curve and a power-law discount proxy.

    Ranged answers use their midpoint. "Any amount" is right-censored and remains
    in the retention share at all finite observed price increases; for Weibull
    fitting it is censored at the largest finite observed threshold.
    """
    missing = {PRICE_COLUMN, PREMIUM_COLUMN} - set(responses.columns)
    if missing:
        raise ValueError(f"Survey is missing required column(s): {', '.join(sorted(missing))}.")

    prices: list[float] = []
    premiums: list[float] = []
    for price_answer, premium_answer in zip(responses[PRICE_COLUMN], responses[PREMIUM_COLUMN]):
        price = _base_price(str(price_answer))
        if price is None:
            continue
        prices.append(price)
        premiums.append(_premium(str(premium_answer)))

    if not prices:
        raise ValueError("No paid-price survey responses are available for elasticity estimation.")

    premium_shares = np.asarray(premiums, dtype=float) / np.asarray(prices, dtype=float)
    finite_shares = premium_shares[np.isfinite(premium_shares)]
    finite_premiums = np.asarray(premiums, dtype=float)[np.isfinite(premium_shares)]
    if not len(finite_shares):
        raise ValueError("No finite willingness-to-pay premiums are available.")

    positive_thresholds = np.sort(finite_shares[finite_shares > 0])
    if not len(positive_thresholds):
        raise ValueError("A retention curve cannot be estimated without positive premium thresholds.")

    zero_premium_share, weibull_shape, weibull_scale, censor_limit = _fit_hurdle_weibull(
        premium_shares
    )
    retention_model = RetentionModel(
        zero_premium_share, weibull_shape, weibull_scale, censor_limit
    )
    curve_rows = []
    for threshold in positive_thresholds:
        retained = int(np.count_nonzero(premium_shares >= threshold))
        share = retained / len(premium_shares)
        curve_rows.append(
            {
                "price_increase_share": float(threshold),
                "retained_respondents": retained,
                "eligible_respondents": len(premium_shares),
                "retention_share": share,
                "log_price_ratio": math.log1p(float(threshold)),
                "log_retention_share": math.log(share),
                "fitted_retention_share": float(
                    retention_model.retention_probability(float(threshold)).item()
                ),
            }
        )
    curve = pd.DataFrame(curve_rows)
    x = curve["log_price_ratio"].to_numpy()
    y = curve["log_retention_share"].to_numpy()
    discount_elasticity_proxy = float(-np.dot(x, y) / np.dot(x, x))
    if not math.isfinite(discount_elasticity_proxy) or discount_elasticity_proxy <= 0:
        raise ValueError("The discount-response power-law proxy was not finite and positive.")

    finite_premium_shares = finite_premiums / np.asarray(prices, dtype=float)[np.isfinite(premium_shares)]
    return SurveyElasticity(
        total_responses=len(responses),
        eligible_responses=len(prices),
        self_made_excluded=len(responses) - len(prices),
        censored_any_amount=int(np.isinf(premium_shares).sum()),
        finite_premium_responses=len(finite_premiums),
        mean_base_price=float(np.mean(prices)),
        mean_finite_premium=float(np.mean(finite_premiums)),
        mean_finite_premium_share=float(np.mean(finite_premium_shares)),
        discount_elasticity_proxy=discount_elasticity_proxy,
        beta=-discount_elasticity_proxy,
        zero_premium_share=zero_premium_share,
        weibull_shape=weibull_shape,
        weibull_scale=weibull_scale,
        censor_limit=censor_limit,
        retention_curve=curve,
    )


def estimate_from_csv(path: str | Path) -> SurveyElasticity:
    """Load only the two anonymous survey fields needed for estimation."""
    data = pd.read_csv(path, usecols=[PRICE_COLUMN, PREMIUM_COLUMN])
    return estimate_survey_elasticity(data)
