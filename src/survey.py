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
    """Aggregate survey price and constant-elasticity retention estimates."""

    total_responses: int
    eligible_responses: int
    self_made_excluded: int
    censored_any_amount: int
    finite_premium_responses: int
    mean_base_price: float
    mean_finite_premium: float
    mean_finite_premium_share: float
    elasticity: float
    beta: float
    retention_curve: pd.DataFrame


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
    """Fit ln(retention share) = -epsilon * ln(1 + premium/base price).

    Ranged answers use their midpoint. "Any amount" is right-censored and remains
    in the retention share at all finite observed price increases.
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
            }
        )
    curve = pd.DataFrame(curve_rows)
    x = curve["log_price_ratio"].to_numpy()
    y = curve["log_retention_share"].to_numpy()
    elasticity = float(-np.dot(x, y) / np.dot(x, x))
    if not math.isfinite(elasticity) or elasticity <= 0:
        raise ValueError("The estimated survey elasticity was not finite and positive.")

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
        elasticity=elasticity,
        beta=-elasticity,
        retention_curve=curve,
    )


def estimate_from_csv(path: str | Path) -> SurveyElasticity:
    """Load only the two anonymous survey fields needed for estimation."""
    data = pd.read_csv(path, usecols=[PRICE_COLUMN, PREMIUM_COLUMN])
    return estimate_survey_elasticity(data)
