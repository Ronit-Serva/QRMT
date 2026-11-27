"""Publication-ready plots for model and simulation results."""

from __future__ import annotations

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


def create_plots(
    output_dir: Path,
    fitted: pd.DataFrame,
    sweep: pd.DataFrame,
    daily: pd.DataFrame,
    base_beta: float,
    break_even: float | list[float] | None,
    delta_sweep: pd.DataFrame | None = None,
    profit_decomposition: pd.DataFrame | None = None,
) -> None:
    """Write all configured profit and demand figures as 200-dpi PNG files."""
    output_dir.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({"font.size": 11, "axes.titlesize": 13, "figure.figsize": (8, 5)})

    fig, ax = plt.subplots()
    ax.plot(fitted["hour"], fitted["lambda0"], marker="o", label="Fitted expected count")
    ax.scatter(fitted["hour"], fitted["observed_mean"], label="Observed mean count", color="tab:orange")
    ax.set(xlabel="Hour", ylabel="Coffee servings per hour (average source outlet)", title="Fitted hourly demand profile")
    ax.legend()
    fig.tight_layout()
    fig.savefig(output_dir / "hourly_demand.png", dpi=200)
    plt.close(fig)

    fig, ax = plt.subplots()
    ax.hist(daily["flat_profit"], bins=30, alpha=0.6, label="Flat", density=True)
    ax.hist(daily["dynamic_profit"], bins=30, alpha=0.6, label="Dynamic", density=True)
    ax.set(xlabel="Daily contribution profit (INR, ₹)", ylabel="Density", title=f"Daily profit distribution (beta={base_beta:g})")
    ax.legend()
    fig.tight_layout()
    fig.savefig(output_dir / "daily_profit_distribution.png", dpi=200)
    plt.close(fig)

    fig, ax = plt.subplots()
    ax.hist(daily["flat_servings"], bins=30, alpha=0.6, label="Flat", density=True)
    ax.hist(daily["dynamic_servings"], bins=30, alpha=0.6, label="Dynamic", density=True)
    ax.set(
        xlabel="Servings sold per simulated day",
        ylabel="Density",
        title=f"Daily servings distribution (beta={base_beta:g})",
    )
    ax.legend()
    fig.tight_layout()
    fig.savefig(output_dir / "daily_servings_distribution.png", dpi=200)
    plt.close(fig)

    fig, ax = plt.subplots()
    ax.plot(sweep["beta"], sweep["mean_difference"], marker="o", color="tab:blue")
    ax.fill_between(sweep["beta"], sweep["ci_lower"], sweep["ci_upper"], alpha=0.2, color="tab:blue", label="95% CI")
    ax.axhline(0, color="black", linewidth=1)
    if break_even is not None:
        crossings = break_even if isinstance(break_even, list) else [break_even]
        for index, value in enumerate(crossings):
            ax.axvline(value, color="tab:red", linestyle="--", label=f"Break-even beta={value:.3f}" if index == 0 else None)
            ax.annotate(f"{value:.3f}", (value, 0), xytext=(6, 8 + 12 * index), textcoords="offset points")
    ax.set(xlabel="Discount-response beta", ylabel="Mean profit difference (INR, ₹/day)", title="Profit difference across discount-response scenarios")
    ax.legend()
    fig.tight_layout()
    fig.savefig(output_dir / "profit_difference_by_beta.png", dpi=200)
    plt.close(fig)

    fig, ax = plt.subplots()
    ax.plot(sweep["beta"], sweep["flat_profit_mean"], marker="o", label="Flat")
    ax.plot(sweep["beta"], sweep["dynamic_profit_mean"], marker="o", label="Dynamic")
    ax.set(xlabel="Discount-response beta", ylabel="Mean daily contribution profit (INR, ₹/day)", title="Mean daily profit by discount response")
    ax.legend()
    fig.tight_layout()
    fig.savefig(output_dir / "mean_profit_by_beta.png", dpi=200)
    plt.close(fig)

    fig, ax = plt.subplots()
    for scheme, color in (("flat", "tab:blue"), ("dynamic", "tab:orange")):
        mean = sweep[f"{scheme}_servings_mean"]
        standard_error = sweep[f"{scheme}_servings_std"] / np.sqrt(len(daily))
        ax.plot(sweep["beta"], mean, marker="o", label=scheme.capitalize(), color=color)
        ax.fill_between(
            sweep["beta"],
            mean - 1.96 * standard_error,
            mean + 1.96 * standard_error,
            alpha=0.16,
            color=color,
        )
    ax.set(
        xlabel="Discount-response beta",
        ylabel="Mean servings sold per day",
        title="Mean daily servings by elasticity (95% Monte Carlo CI)",
    )
    ax.legend()
    fig.tight_layout()
    fig.savefig(output_dir / "mean_servings_by_beta.png", dpi=200)
    plt.close(fig)

    fig, ax = plt.subplots()
    ax.plot(sweep["beta"], sweep["servings_mean_difference"], marker="o", color="tab:green")
    ax.fill_between(
        sweep["beta"],
        sweep["servings_ci_lower"],
        sweep["servings_ci_upper"],
        alpha=0.2,
        color="tab:green",
        label="95% CI",
    )
    ax.axhline(0, color="black", linewidth=1)
    ax.set(
        xlabel="Discount-response beta",
        ylabel="Dynamic − flat mean servings per day",
        title="Daily servings difference by elasticity",
    )
    ax.legend()
    fig.tight_layout()
    fig.savefig(output_dir / "servings_difference_by_beta.png", dpi=200)
    plt.close(fig)

    if profit_decomposition is not None and not profit_decomposition.empty:
        fig, ax = plt.subplots(figsize=(10, 5))
        positions = np.arange(len(profit_decomposition))
        width = 0.38
        ax.bar(
            positions - width / 2,
            profit_decomposition["volume_effect_at_flat_contribution"],
            width,
            label="Volume effect at flat contribution per serving",
        )
        ax.bar(
            positions + width / 2,
            profit_decomposition["unit_contribution_effect_at_dynamic_quantity"],
            width,
            label="Unit contribution effect at dynamic volume",
        )
        ax.axhline(0, color="black", linewidth=0.8)
        ax.set(
            xticks=positions,
            xticklabels=profit_decomposition["hour"].astype(str),
            xlabel="Hour",
            ylabel="Expected contribution-profit change vs flat (INR, ₹/day)",
            title=f"Expected profit drivers by hour (beta={base_beta:.3f})",
        )
        ax.legend()
        fig.tight_layout()
        fig.savefig(output_dir / "profit_driver_decomposition.png", dpi=200)
        plt.close(fig)

        quantity_total = profit_decomposition["volume_effect_at_flat_contribution"].sum()
        price_total = profit_decomposition["unit_contribution_effect_at_dynamic_quantity"].sum()
        labels = ["Flat baseline", "Demand / volume effect", "Unit contribution effect", "Dynamic expected profit"]
        values = [
            profit_decomposition["flat_expected_profit"].sum(),
            quantity_total,
            price_total,
            profit_decomposition["dynamic_expected_profit"].sum(),
        ]
        starts = [0, values[0], values[0] + values[1], 0]
        heights = [values[0], values[1], values[2], values[3]]
        colors = ["tab:blue", "tab:red" if quantity_total < 0 else "tab:green", "tab:green" if price_total >= 0 else "tab:red", "tab:purple"]
        fig, ax = plt.subplots(figsize=(9, 5))
        for index, (start, height, color) in enumerate(zip(starts, heights, colors)):
            ax.bar(index, height, bottom=start if index in (1, 2) else 0, color=color)
        ax.set(xticks=np.arange(len(labels)), xticklabels=labels, ylabel="Expected daily contribution profit (INR, ₹/day)", title="Flat-to-dynamic profit decomposition")
        ax.tick_params(axis="x", rotation=15)
        fig.tight_layout()
        fig.savefig(output_dir / "profit_driver_waterfall.png", dpi=200)
        plt.close(fig)

    if delta_sweep is not None and not delta_sweep.empty:
        pivot = delta_sweep.pivot(index="delta", columns="beta", values="mean_difference")
        fig, ax = plt.subplots()
        image = ax.imshow(pivot, aspect="auto", origin="lower", cmap="coolwarm")
        ax.set_xticks(np.arange(len(pivot.columns)), labels=[f"{value:g}" for value in pivot.columns])
        ax.set_yticks(np.arange(len(pivot.index)), labels=[f"{value:g}" for value in pivot.index])
        ax.set(xlabel="Discount-response beta", ylabel="Peak/off-peak delta", title="Dynamic minus flat mean contribution profit")
        fig.colorbar(image, ax=ax, label="Mean profit difference (INR/day)")
        fig.tight_layout()
        fig.savefig(output_dir / "beta_delta_profit_heatmap.png", dpi=200)
        plt.close(fig)
