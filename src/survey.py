"""Estimate a stated-willingness-to-pay retention elasticity from survey responses."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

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
    censor_limit: float
    retention_model: RetentionModel
    retention_curve: pd.DataFrame


@dataclass(frozen=True)
class RetentionModel:
    """Nonparametric Kaplan-Meier retention curve with a zero-premium hurdle."""

    zero_premium_share: float
    thresholds: np.ndarray
    retention_after_threshold: np.ndarray
    censor_limit: float

    def __post_init__(self) -> None:
        if not 0 <= self.zero_premium_share < 1:
            raise ValueError("zero_premium_share must be in [0, 1).")
        if self.censor_limit <= 0:
            raise ValueError("censor_limit must be greater than zero.")
        if self.thresholds.ndim != 1 or self.retention_after_threshold.ndim != 1:
            raise ValueError("Retention curve thresholds and values must be one-dimensional.")
        if len(self.thresholds) != len(self.retention_after_threshold) or not len(self.thresholds):
            raise ValueError("Retention curve thresholds and values must have the same non-zero length.")
        if np.any(np.diff(self.thresholds) <= 0):
            raise ValueError("Retention curve thresholds must be strictly increasing.")
        if np.any(np.diff(self.retention_after_threshold) > 1e-12):
            raise ValueError("Retention curve values must be non-increasing.")

    def retention_probability(self, price_increase_share: np.ndarray | float) -> np.ndarray:
        """Return stated retention at a proportional price increase."""
        increase = np.asarray(price_increase_share, dtype=float)
        if np.any(increase < 0):
            raise ValueError("price_increase_share must be non-negative.")
        flat = increase.reshape(-1)
        comparison_values = flat - 1e-12 * np.maximum(1.0, np.abs(flat))
        indexes = np.searchsorted(self.thresholds, comparison_values, side="left") - 1
        retained = np.full(len(flat), 1 - self.zero_premium_share, dtype=float)
        has_event = indexes >= 0
        retained[has_event] = self.retention_after_threshold[indexes[has_event]]
        retained[flat == 0] = 1.0
        return retained.reshape(increase.shape)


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
    """Fit a Kaplan-Meier retention curve and a power-law discount proxy.

    Ranged answers use their midpoint. "Any amount" is right-censored and remains
    in the retention share through the largest finite observed threshold.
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

    censored = np.isinf(premium_shares)
    zero_premium_share = float(np.count_nonzero(premium_shares == 0) / len(premium_shares))
    censor_limit = float(np.max(positive_thresholds))
    unique_thresholds = np.unique(positive_thresholds)
    positive_finite = premium_shares[np.isfinite(premium_shares) & (premium_shares > 0)]
    retention = 1 - zero_premium_share
    thresholds: list[float] = []
    retention_after: list[float] = []
    curve_rows = []
    for threshold in unique_thresholds:
        retained = int(np.count_nonzero(premium_shares >= threshold))
        share = retained / len(premium_shares)
        at_risk = int(np.count_nonzero(positive_finite >= threshold) + censored.sum())
        events = int(np.count_nonzero(positive_finite == threshold))
        retention_after_threshold = retention * (1 - events / at_risk)
        thresholds.append(float(threshold))
        retention_after.append(float(retention_after_threshold))
        curve_rows.append(
            {
                "price_increase_share": float(threshold),
                "retained_respondents": retained,
                "eligible_respondents": len(premium_shares),
                "retention_share": share,
                "log_price_ratio": math.log1p(float(threshold)),
                "log_retention_share": math.log(share),
                "fitted_retention_share": float(share),
            }
        )
        retention = retention_after_threshold
    retention_model = RetentionModel(
        zero_premium_share,
        np.asarray(thresholds, dtype=float),
        np.asarray(retention_after, dtype=float),
        censor_limit,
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
        censor_limit=censor_limit,
        retention_model=retention_model,
        retention_curve=curve,
    )


def estimate_from_csv(path: str | Path) -> SurveyElasticity:
    """Load only the two anonymous survey fields needed for estimation."""
    data = pd.read_csv(path, usecols=[PRICE_COLUMN, PREMIUM_COLUMN])
    return estimate_survey_elasticity(data)
