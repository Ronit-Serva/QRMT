"""Prepare coffee-only hourly serving counts from the Maven sales workbook."""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd


def aggregate_coffee_transactions(
    transactions: pd.DataFrame,
    opening_hours: list[int] | None = None,
) -> pd.DataFrame:
    """Filter beverage coffee lines and sum servings onto a complete date/hour grid."""
    required = {"transaction_date", "transaction_time", "transaction_qty", "product_category"}
    missing = required - set(transactions.columns)
    if missing:
        raise ValueError(f"Dataset is missing required column(s): {', '.join(sorted(missing))}.")

    coffee = transactions.loc[
        transactions["product_category"].astype(str).str.strip().str.casefold().eq("coffee")
    ].copy()
    if coffee.empty:
        raise ValueError("No rows have product_category='Coffee'.")

    all_dates = pd.to_datetime(transactions["transaction_date"], errors="coerce")
    dates = pd.to_datetime(coffee["transaction_date"], errors="coerce")
    times = pd.to_datetime(coffee["transaction_time"].astype(str), format="%H:%M:%S", errors="coerce")
    quantities = pd.to_numeric(coffee["transaction_qty"], errors="coerce")
    if all_dates.isna().any() or dates.isna().any() or times.isna().any() or quantities.isna().any():
        raise ValueError("Dataset contains invalid transaction dates, coffee times, or quantities.")
    if (quantities <= 0).any() or (quantities % 1 != 0).any():
        raise ValueError("Coffee transaction quantities must be positive integers.")

    coffee["date"] = dates.dt.normalize()
    coffee["hour"] = times.dt.hour
    coffee["count"] = quantities.astype(int)
    if opening_hours is None:
        hours = list(range(int(coffee["hour"].min()), int(coffee["hour"].max()) + 1))
    else:
        hours = sorted(set(opening_hours))
        if not hours or any(hour < 0 or hour > 23 for hour in hours):
            raise ValueError("opening_hours must contain values from 0 to 23.")
        coffee = coffee[coffee["hour"].isin(hours)]
        if coffee.empty:
            raise ValueError("No coffee transactions fall within the requested opening_hours.")

    daily = coffee.groupby(["date", "hour"], as_index=False)["count"].sum()
    date_range = pd.date_range(all_dates.min().normalize(), all_dates.max().normalize(), freq="D", name="date")
    grid = pd.MultiIndex.from_product([date_range, hours], names=["date", "hour"])
    result = daily.set_index(["date", "hour"])["count"].reindex(grid, fill_value=0).rename("count").reset_index()
    return result.sort_values(["date", "hour"]).reset_index(drop=True)


def prepare_dataset(source_path: Path, output_path: Path, opening_hours: list[int] | None = None) -> pd.DataFrame:
    """Read the source workbook and write the zero-filled hourly coffee panel."""
    if not source_path.is_file():
        raise FileNotFoundError(f"Source workbook does not exist: {source_path}")
    transactions = pd.read_excel(source_path)
    panel = aggregate_coffee_transactions(transactions, opening_hours)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    panel.to_csv(output_path, index=False)
    return panel


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=Path("data/raw/maven_coffee_sales.xlsx"))
    parser.add_argument("--output", type=Path, default=Path("data/coffee_hourly_counts.csv"))
    parser.add_argument("--opening-hours", type=str, default=None, help="Comma-separated hour integers; defaults to the observed range.")
    args = parser.parse_args()
    opening_hours = [int(value) for value in args.opening_hours.split(",")] if args.opening_hours else None
    panel = prepare_dataset(args.source, args.output, opening_hours)
    print(
        f"Wrote {len(panel):,} date-hour rows from {panel['date'].nunique():,} calendar days "
        f"and {panel['hour'].nunique()} hours to {args.output}."
    )
    print(f"Coffee servings: {int(panel['count'].sum()):,}; observed hours: {sorted(panel.loc[panel['count'] > 0, 'hour'].unique().tolist())}")


if __name__ == "__main__":
    main()
