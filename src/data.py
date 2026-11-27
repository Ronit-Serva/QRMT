"""Dataset ingestion, aggregation, and synthetic fallback."""

from __future__ import annotations

import warnings
from pathlib import Path

import numpy as np
import pandas as pd

from src.config import Config


def _detect_format(data: pd.DataFrame, config: Config) -> str:
    if config.data_format != "auto":
        return config.data_format
    if config.timestamp_column in data.columns:
        return "raw"
    if {config.date_column, config.hour_column, config.count_column}.issubset(data.columns):
        return "aggregated"
    raise ValueError("Could not detect CSV format; configure data_format and its column names.")


def load_hourly_counts(config: Config) -> tuple[pd.DataFrame, bool]:
    """Load and zero-fill observed dates x opening hours; return counts and synthetic flag."""
    if not config.data_path:
        warnings.warn("No data_path configured; using the SYNTHETIC hourly profile. Results are illustrative only.", UserWarning)
        profile = config.synthetic_profile or {}
        missing = set(config.opening_hours or []) - {int(hour) for hour in profile}
        if missing:
            raise ValueError(f"synthetic_profile is missing opening hour(s): {sorted(missing)}.")
        rng = np.random.default_rng(config.seed)
        rows = [
            {
                "date": pd.Timestamp("2024-01-01") + pd.Timedelta(days=day),
                "hour": hour,
                "count": rng.poisson(float(profile.get(hour, profile.get(str(hour))))),
            }
            for day in range(config.synthetic_days)
            for hour in config.opening_hours or []
        ]
        counts = pd.DataFrame(rows)
        counts["weekday"] = counts["date"].dt.dayofweek
        return counts, True

    path = Path(config.data_path)
    if not path.is_file():
        raise FileNotFoundError(f"Configured data_path does not exist: {path}")
    raw = pd.read_csv(path)
    fmt = _detect_format(raw, config)
    if fmt == "raw":
        required = {config.timestamp_column}
        if not required.issubset(raw.columns):
            raise ValueError(f"Raw transaction CSV is missing column {config.timestamp_column!r}.")
        timestamp = pd.to_datetime(raw[config.timestamp_column], errors="coerce")
        if timestamp.isna().any():
            raise ValueError("Raw transaction CSV contains invalid timestamps.")
        frame = pd.DataFrame({"date": timestamp.dt.normalize(), "hour": timestamp.dt.hour})
        observed = frame.groupby(["date", "hour"]).size().rename("count").reset_index()
    else:
        required = {config.date_column, config.hour_column, config.count_column}
        missing = required - set(raw.columns)
        if missing:
            raise ValueError(f"Aggregated CSV is missing column(s): {', '.join(sorted(missing))}.")
        observed = raw[[config.date_column, config.hour_column, config.count_column]].copy()
        observed.columns = ["date", "hour", "count"]
        observed["date"] = pd.to_datetime(observed["date"], errors="coerce").dt.normalize()
        observed["hour"] = pd.to_numeric(observed["hour"], errors="coerce")
        observed["count"] = pd.to_numeric(observed["count"], errors="coerce")
        if observed.isna().any().any():
            raise ValueError("Aggregated CSV contains invalid date, hour, or count values.")
        if (observed["count"] < 0).any() or (observed["count"] % 1 != 0).any():
            raise ValueError("Aggregated counts must be non-negative integers.")
        observed["hour"] = observed["hour"].astype(int)
        observed = observed.groupby(["date", "hour"], as_index=False)["count"].sum()
    observed["hour"] = observed["hour"].astype(int)
    observed = observed[observed["hour"].isin(config.opening_hours or [])]
    dates = pd.Index(sorted(observed["date"].dropna().unique()), name="date")
    if dates.empty:
        raise ValueError("No observations fall within configured opening_hours.")
    grid = pd.MultiIndex.from_product([dates, config.opening_hours or []], names=["date", "hour"])
    filled = observed.set_index(["date", "hour"])["count"].reindex(grid, fill_value=0).rename("count").reset_index()
    filled["weekday"] = filled["date"].dt.dayofweek
    return filled, False
