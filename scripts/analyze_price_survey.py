"""Calculate and report the survey-implied constant price elasticity."""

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
    print(f"Survey-implied elasticity: {result.elasticity:.4f}; simulation beta: {result.beta:.4f}")
    print(f"Bootstrap elasticity 95% interval: {stats['elasticity_ci'][0]:.4f} to {stats['elasticity_ci'][1]:.4f}")
    print("Wrote survey tables, report, and charts to outputs/.")


if __name__ == "__main__":
    main()
