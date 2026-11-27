# Coffee pricing Monte Carlo simulation

This Python 3.10+ project compares a single flat coffee price with hour-specific peak/off-peak pricing. It estimates hourly demand from transaction or aggregated data, sweeps price elasticity scenarios, and writes tables, plots, and a plain-language report.

## Run

```bash
python -m pip install -r requirements.txt
python run.py
python run.py --n_runs 5000 --seed 7 --delta_peak 0.2
python run.py --config config.yaml --beta_values=-3,-2,-1.1,-0.5,-0.25
```

The default config now uses the imported Maven Roasters coffee-only hourly panel at `data/coffee_hourly_counts.csv`. To regenerate the panel from the pinned source workbook, run `python -m scripts.prepare_coffee_dataset`. If you clear `data_path`, the synthetic profile is used and results are illustrative only.

### Refresh from new form responses

Replace/update `data/Coffee Price Analysis (Responses) - Form Responses 1.csv` while keeping the expected form columns, then run `python run.py`. The pipeline reloads the latest rows, excludes self-made responses from paid-price and retention estimates, regenerates survey statistics/tables/plots and respondent-bootstrap intervals, updates the reference price, hurdle Kaplan-Meier surcharge-retention fit, and discount-response beta proxy, then reruns the GLM, profit and servings sweeps, delta sweep, decomposition, and reports. Nothing has to be manually copied into `config.yaml`. To hold the configured discount-response beta for a one-off run, use `python run.py --use_survey_elasticity false`; to specify an explicit scenario, use `python run.py --base_beta -1.1`.

## Configuration

`config.yaml` is the single source for the data path and column names, data format (`auto`, `raw`, or `aggregated`), opening hours, currency (`INR`), reference price `p0`, assumed variable cost per serving (`cost_per_serving`, default ₹50), source-to-cafe demand scale, peak/off-peak deltas and classes, weekday adjustment, dispersion selection, run count and seed, base elasticity and sweep, optional price-matched flat baseline, output directory, plot controls, optional delta sweep, and synthetic hourly profile and sample-day count. Every setting can be overridden with the matching `--setting value` CLI option. List options accept comma-separated values or YAML list syntax.

The included dataset is item-level sales for Maven Roasters, a fictional three-location NYC coffee shop. It is used only to estimate an hourly demand profile: the import keeps the `Coffee` product category, sums `transaction_qty` across coffee types, and fits the hourly model. Fitted source counts are then divided by three to approximate average servings per source outlet. The model does not use source prices or financial results. The result is a transferred hourly profile, not India-specific demand data; see [data/README.md](data/README.md) for source/licensing notes.

Each `python run.py` invocation automatically reloads `survey_path`, regenerates survey tables/reports/charts, and refreshes the stated-WTP model and discount-response beta proxy. The surcharge model uses a zero-premium hurdle followed by a nonparametric Kaplan-Meier step curve; “any amount” responses are right-censored at the largest finite threshold, and range answers use midpoints. Surcharges use this fitted curve. Discounts retain a separate power-law response using beta as a scenario proxy; the WTP answers do not identify markdown-driven purchase quantities. When `use_survey_base_price: true`, reference price `p0` is refreshed from the mean paid price. An explicit `--base_beta` or `--p0` overrides that value for the run; disable the corresponding `use_survey_*` option to use config values instead. Simulated prices and contribution-profit reports/plots are denominated in INR. Contribution profit is servings × (price − ₹50); this is not full net profit because fixed costs, labor, rent, tax, waste, and other costs are not included. `python -m scripts.analyze_price_survey` refreshes survey analyses without running the pricing model. See `outputs/survey_analysis.md` and `outputs/survey_elasticity.md` for method and caveats.

Raw transaction data needs a timestamp column. Aggregated data needs one row per date/hour with a count column; repeated rows are summed. Missing opening-hour counts are filled with zero for each observed date. For surcharges, expected count is baseline times the hurdle Kaplan-Meier WTP retention share; for discounts, it is `lambda0_h * (price / p0) ** beta`. The Poisson GLM estimates hourly baseline coffee servings; if enabled, weekday effects are averaged over observed weekday frequencies. In auto dispersion mode, the pooled count variance/mean ratio is compared with the configured threshold. Negative Binomial draws use a Gamma-Poisson mixture, retaining the requested mean and adding `alpha * mean**2` variance.

The Monte Carlo uses common random numbers: both pricing schemes share uniform quantiles and, for the Negative Binomial, the same hour/day Gamma multipliers. This improves precision of paired contribution-profit differences. The beta sweep uses shared latent draws across scenarios as well.

## Outputs

Files are written to `outputs/`: `fitted_params.csv` (source-chain means and scaled average-outlet means), `glm_summary.txt` (Statsmodels Poisson GLM fit diagnostics), `sweep_results.csv`, `serving_comparison.csv` (mean, standard deviation, 5th/95th percentiles, paired difference and confidence interval by discount-response beta), `delta_sweep_results.csv`, `best_delta_by_beta.csv`, `daily_profits.csv`, `profit_decomposition.csv`, and `summary.md`. `daily_profits.csv` contains the total simulated servings for each run under flat (`flat_servings`) and dynamic (`dynamic_servings`) pricing, alongside each scenario's contribution profit. These are serving counts, not necessarily unique customers. The generated plots include `daily_servings_distribution.png`, `mean_servings_by_beta.png`, and `servings_difference_by_beta.png`. Profit CSVs include a `currency=INR` field. Survey outputs include numeric summaries, categorical distributions, time cross-tabs, association diagnostics, respondent-bootstrap estimates, reports, and plots in `survey_figures/`. Discount-response proxy confidence-interval endpoints are included in each refreshed beta sweep. Simulation plots also include fitted hourly demand, INR contribution-profit distributions, an INR delta heatmap, and profit-driver decomposition. The default 2D sweep tests symmetric peak/off-peak deltas; set `run_delta_sweep: false` to disable it.

## Limitations

- Beta cannot be identified from the sales data with fixed prices; the configured base is a survey-derived stated-WTP proxy, and the elasticity is swept including bootstrap endpoints.
- Observed sales understate true peak demand if the cafe was capacity-limited.
- One shared beta is assumed across all hours; peak customers may be less price-sensitive.
- The objective is contribution profit after the assumed ₹50 per-serving cost, not full net profit; fixed costs, labor, rent, tax, waste, and other variable costs are omitted.

The generated volume/unit-contribution decomposition explains which modeled terms account for a simulated contribution-profit difference. It is an accounting explanation conditional on the assumptions, not an estimate of real-world causal effects. If the best tested delta is at the edge of the configured range, widen the range and validate the behavioral assumptions before treating it as an optimum.
