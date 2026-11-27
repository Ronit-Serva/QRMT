"""Fit the survey stated-WTP retention curve and discount-response proxy."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from src.survey import estimate_survey_elasticity
from src.survey_analysis import REQUIRED_COLUMNS, analyze_survey


def main() -> None:
    source = Path("data/Coffee Price Analysis (Responses) - Form Responses 1.csv")
    responses = pd.read_csv(source, usecols=REQUIRED_COLUMNS)
    result = estimate_survey_elasticity(responses)
    stats = analyze_survey(responses, result, Path("outputs"), bootstrap_samples=1000)
    print(f"Eligible respondents: {result.eligible_responses}/{result.total_responses}")
    print(f"Mean stated base price: Rs {result.mean_base_price:.2f}")
    print(
        f"Zero-premium hurdle: {result.zero_premium_share:.1%}; "
        f"Weibull shape={result.weibull_shape:.4f}, scale={result.weibull_scale:.5f}"
    )
    print(
        f"Discount-response power-law proxy: {result.discount_elasticity_proxy:.4f}; "
        f"simulation beta: {result.beta:.4f}"
    )
    print(
        "Fitted retention at 3% increase: "
        f"{result.retention_curve.iloc[0]['fitted_retention_share']:.1%}"
    )
    print(
        "Bootstrap discount-response proxy 95% interval: "
        f"{stats['elasticity_ci'][0]:.4f} to {stats['elasticity_ci'][1]:.4f}"
    )
    print("Wrote survey tables, report, and charts to outputs/.")


if __name__ == "__main__":
    main()
