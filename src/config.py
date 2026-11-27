"""Configuration loading and validation."""

from __future__ import annotations

import argparse
from dataclasses import dataclass, fields
from pathlib import Path
from typing import Any

import yaml


@dataclass
class Config:
    """All tunable inputs for the pricing simulation."""

    data_path: str | None = None
    data_format: str = "auto"
    survey_path: str | None = None
    use_survey_elasticity: bool = True
    use_survey_base_price: bool = True
    survey_bootstrap_samples: int = 1000
    timestamp_column: str = "timestamp"
    date_column: str = "date"
    hour_column: str = "hour"
    count_column: str = "count"
    opening_hours: list[int] | None = None
    p0: float = 4.5
    currency: str = "INR"
    cost_per_serving: float = 50.0
    demand_scale: float = 1.0
    delta_peak: float = 0.15
    delta_off: float = 0.15
    peak_hours: list[int] | None = None
    off_peak_hours: list[int] | None = None
    derive_hours: bool = False
    peak_quantile: float = 0.75
    off_peak_quantile: float = 0.25
    use_weekday: bool = False
    dispersion_mode: str = "auto"
    dispersion_threshold: float = 1.5
    n_runs: int = 1000
    seed: int = 42
    base_beta: float = -1.1
    beta_values: list[float] | None = None
    beta_min: float = -3.0
    beta_max: float = -0.25
    beta_step: float = 0.25
    price_matched_flat_baseline: bool = False
    output_dir: str = "outputs"
    plot: bool = True
    run_delta_sweep: bool = False
    delta_values: list[float] | None = None
    synthetic_profile: dict[int, float] | None = None
    synthetic_days: int = 28

    def validate(self) -> None:
        """Raise ValueError with an actionable message for invalid inputs."""
        self.opening_hours = sorted(set(self.opening_hours or []))
        if not self.opening_hours:
            raise ValueError("opening_hours must contain at least one hour.")
        if any(hour < 0 or hour > 23 for hour in self.opening_hours):
            raise ValueError("opening_hours must contain values from 0 to 23.")
        if self.p0 <= 0:
            raise ValueError("p0 must be greater than zero.")
        if self.currency != "INR":
            raise ValueError("This project currently supports INR as its pricing currency.")
        if self.demand_scale <= 0:
            raise ValueError("demand_scale must be greater than zero.")
        if self.cost_per_serving < 0:
            raise ValueError("cost_per_serving must be non-negative.")
        for name, value in (("delta_peak", self.delta_peak), ("delta_off", self.delta_off)):
            if not 0 <= value < 1:
                raise ValueError(f"{name} must be in [0, 1).")
        for name, value in (("peak_quantile", self.peak_quantile), ("off_peak_quantile", self.off_peak_quantile)):
            if not 0 <= value <= 1:
                raise ValueError(f"{name} must be in [0, 1].")
        for name, hours in (("peak_hours", self.peak_hours or []), ("off_peak_hours", self.off_peak_hours or [])):
            if not set(hours).issubset(self.opening_hours):
                raise ValueError(f"{name} must be a subset of opening_hours.")
        if self.data_format not in {"auto", "raw", "aggregated"}:
            raise ValueError("data_format must be one of: auto, raw, aggregated.")
        if self.dispersion_mode not in {"auto", "poisson", "negbin"}:
            raise ValueError("dispersion_mode must be one of: auto, poisson, negbin.")
        if self.dispersion_threshold <= 0:
            raise ValueError("dispersion_threshold must be greater than zero.")
        if self.n_runs < 1:
            raise ValueError("n_runs must be at least 1.")
        if self.survey_bootstrap_samples < 100:
            raise ValueError("survey_bootstrap_samples must be at least 100.")
        if self.synthetic_days < 1:
            raise ValueError("synthetic_days must be at least 1.")
        if self.base_beta > 0 or self.beta_min > 0 or self.beta_max > 0:
            raise ValueError("base_beta, beta_min, and beta_max must be <= 0.")
        if self.beta_step <= 0:
            raise ValueError("beta_step must be greater than zero.")
        if self.beta_values is not None and any(beta > 0 for beta in self.beta_values):
            raise ValueError("Every beta_values entry must be <= 0.")
        if self.beta_values is None and self.beta_min > self.beta_max:
            raise ValueError("beta_min must be <= beta_max for the beta sweep.")
        if self.delta_values is not None and any(not 0 <= delta < 1 for delta in self.delta_values):
            raise ValueError("Every delta_values entry must be in [0, 1).")
        if self.derive_hours and self.peak_quantile < self.off_peak_quantile:
            raise ValueError("peak_quantile must be >= off_peak_quantile.")
        if self.synthetic_profile is not None:
            if any(float(value) <= 0 for value in self.synthetic_profile.values()):
                raise ValueError("synthetic_profile means must be greater than zero.")

    def get_beta_values(self) -> list[float]:
        """Return the configured elasticity sweep in ascending numeric order."""
        if self.beta_values is not None:
            values = sorted(set(round(float(value), 8) for value in self.beta_values))
        else:
            count = round((self.beta_max - self.beta_min) / self.beta_step)
            values = [round(self.beta_min + i * self.beta_step, 8) for i in range(count + 1)]
            if values[-1] < self.beta_max - 1e-9:
                values.append(round(self.beta_max, 8))
        base_beta = round(self.base_beta, 8)
        if base_beta not in values:
            values.append(base_beta)
            values.sort()
        return values


def _parse_cli_value(value: str, current: Any, field_name: str) -> Any:
    if isinstance(current, bool):
        lowered = value.lower()
        if lowered not in {"true", "false"}:
            raise argparse.ArgumentTypeError("expected true or false")
        return lowered == "true"
    list_fields = {"opening_hours", "peak_hours", "off_peak_hours", "beta_values", "delta_values"}
    if isinstance(current, list) or field_name in list_fields:
        if value.lstrip().startswith("["):
            parsed = yaml.safe_load(value)
            if not isinstance(parsed, list):
                raise argparse.ArgumentTypeError("expected a YAML list")
            return parsed
        item_type = type(current[0]) if isinstance(current, list) and current else (float if field_name in {"beta_values", "delta_values"} else int if field_name in list_fields else str)
        return [item_type(item.strip()) for item in value.split(",") if item.strip()]
    if isinstance(current, dict) or field_name == "synthetic_profile":
        parsed = yaml.safe_load(value)
        if not isinstance(parsed, dict):
            raise argparse.ArgumentTypeError("expected a YAML mapping")
        return parsed
    if isinstance(current, int) and not isinstance(current, bool):
        return int(value)
    if isinstance(current, float):
        return float(value)
    if current is None:
        return None if value.lower() in {"none", "null"} else value
    return value


def load_config(config_path: str | Path, cli_args: list[str] | None = None) -> Config:
    """Load YAML, apply command-line overrides, and validate the resulting config."""
    parser = argparse.ArgumentParser(description="Simulate flat and dynamic coffee pricing.")
    parser.add_argument("--config", default=str(config_path))
    for field in fields(Config):
        parser.add_argument(f"--{field.name}", dest=field.name, default=None)
    namespace, extra = parser.parse_known_args(cli_args)
    if extra:
        parser.error(f"unrecognized arguments: {' '.join(extra)}")
    path = Path(namespace.config)
    with path.open(encoding="utf-8") as file:
        values = yaml.safe_load(file) or {}
    if not isinstance(values, dict):
        raise ValueError(f"Configuration in {path} must be a YAML mapping.")

    known = {field.name for field in fields(Config)}
    unknown = set(values) - known
    if unknown:
        raise ValueError(f"Unknown configuration option(s): {', '.join(sorted(unknown))}.")
    config = Config(**values)
    for field in fields(Config):
        raw = getattr(namespace, field.name)
        if raw is not None:
            current = getattr(config, field.name)
            parsed = _parse_cli_value(raw, current, field.name)
            if field.name in {"opening_hours", "peak_hours", "off_peak_hours"} and isinstance(parsed, list):
                parsed = [int(value) for value in parsed]
            elif field.name in {"beta_values", "delta_values"} and isinstance(parsed, list):
                parsed = [float(value) for value in parsed]
            elif field.name == "synthetic_profile" and isinstance(parsed, dict):
                parsed = {int(key): float(value) for key, value in parsed.items()}
            setattr(config, field.name, parsed)
    config.validate()
    return config
