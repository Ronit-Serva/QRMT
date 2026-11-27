# Task: Build a Monte Carlo simulation comparing flat vs dynamic coffee pricing

## Context
University project (quantitative reasoning). Research question: "Would charging
more for coffee at busy hours and less at quiet hours earn a cafe more daily
contribution profit than a single flat price?" Build a clean, configurable Python simulation
that answers it. Prioritise correctness, readability and reproducibility over
cleverness. Python 3.10+, numpy, pandas, statsmodels, matplotlib, pyyaml, pytest.

## Demand model (current implementation)
For each hour h of each simulated day d:

    N(h, d) ~ Poisson(lambda)            [or Negative Binomial, see below]
    if P_h > P0: lambda = lambda0_h * S((P_h / P0) - 1)
    if P_h = P0: lambda = lambda0_h
    if P_h < P0: lambda = lambda0_h * (P_h / P0) ** beta

- alpha_h: hour-specific baseline (log scale), estimated from data. lambda0_h is
  the expected customers in hour h at the reference price P0.
- S: two-part hurdle Kaplan-Meier survival fit to stated willingness-to-pay
  premium thresholds. The zero-premium share is a mass at zero; positive
  thresholds form a nonparametric step curve with “any amount” answers
  right-censored at the largest finite threshold. Ranges use midpoints.
- beta: negative power-law parameter used only for the response to price
  discounts. It is a scenario proxy, not revealed-demand elasticity; survey
  premium answers do not identify how much additional quantity markdowns sell.
  One beta is shared across discounted hours in a scenario.
- P_h: the price charged in hour h under the pricing scheme being simulated.
- Contribution profit for the day = sum over hours of N(h, d) * (P_h - cost_per_serving).
  The assumed variable coffee cost is ₹50 per serving by default. This is not
  full net profit: fixed costs, labor, rent, tax, waste, and other costs are omitted.
- Price and hour effects multiply on the demand scale. Surcharges use the
  stated-WTP survival fit instead of the power law.

## Step 1: Estimating alpha_h and dispersion from data
Input: a CSV path from config. Support two formats, auto-detected or set in
config: (a) raw transactions with a timestamp column, (b) pre-aggregated rows of
(date, hour, count). Column names configurable.
1. Aggregate to counts per (date, hour). IMPORTANT: include hours with zero
   sales (reindex over the full date x hour grid within opening hours),
   otherwise demand is overestimated.
2. Fit a Poisson GLM with statsmodels: count ~ C(hour). Optionally add
   C(weekday) if config flag use_weekday is true; if so, average the fitted
   lambda over weekdays (weighted by observed frequency) to get lambda0_h.
3. Get lambda0_h from model.predict on each hour (do NOT hand-decode the dummy
   coefficients). Save the fitted table to outputs/fitted_params.csv.
4. Dispersion check: per hour, compute variance/mean of counts. Report the
   table. If config dispersion_mode == "auto" and the pooled ratio exceeds a
   configurable threshold (default 1.5), use Negative Binomial for simulation;
   "poisson" and "negbin" force the choice. Estimate the NB dispersion
   parameter with statsmodels (NegativeBinomial GLM or discrete NB) and save it.
5. NB sampling: use the Gamma-Poisson mixture so the mean stays lambda exactly
   (mean = lambda, variance = lambda + alpha_disp * lambda^2). Do not change
   the mean when switching distributions.
6. If no dataset path is provided, fall back to a clearly-labelled SYNTHETIC
   hourly profile defined in config (morning and lunch peaks) and print a
   warning that results are illustrative only.

## Step 2: Pricing schemes (all in config)
- Flat: every hour charged P0.
- Dynamic: each hour is assigned a class: peak, off_peak, or normal. Peak hours
  are charged P0 * (1 + delta_peak), off-peak P0 * (1 - delta_off), normal P0.
  Defaults: delta_peak = 0.15, delta_off = 0.15. Peak/off-peak hour lists are
  set in config; option to derive them automatically from lambda0_h (top / bottom
  quantile, quantiles configurable).
- Print the demand-weighted average price of each scheme at beta = 0 so the
  reader can see whether the comparison is "fair" (similar average price).
  Provide an optional config flag price_matched_flat_baseline that sets the flat
  price equal to the demand-weighted average dynamic price, as a second
  comparison baseline.

## Step 3: Monte Carlo
- n_runs (number of simulated cafe days) is a config parameter; default 1000.
- Seeded RNG (numpy Generator, seed in config).
- Vectorise: simulate an (n_runs x n_hours) matrix per scheme, no Python loops
  over days.
- Use COMMON RANDOM NUMBERS: flat and dynamic must use the same underlying
  random draws per (day, hour) so the paired difference has low variance. For
  Poisson/NB, one clean way is to draw uniform U(0,1) once and convert via the
  inverse CDF (scipy ppf) for each scheme's lambda. For the NB Gamma-mixture, share the
  Gamma multipliers across schemes. Document the method you choose in a comment.
- Per-day paired difference: diff_d = profit_dynamic_d - profit_flat_d.
- Report for each scheme: mean daily contribution profit, std, 5th/95th percentiles. For
  the difference: mean, std error, 95% CI, and the fraction of days where
  dynamic beats flat.

## Step 4: Discount-response sensitivity sweep (core of the result)
- beta_values is a config list/range for the discount-side power-law parameter.
  Default: from -0.25 to -3.0 in steps of 0.25. Also include the survey-based
  discount-response proxy and its bootstrap endpoints. The fitted surcharge
  retention curve is held fixed across this sweep.
- For every beta, run the full Monte Carlo (same seed, same n_runs) and record
  mean contribution profit for both schemes, mean paired difference, 95% CI, and win rate.
- Find the BREAK-EVEN discount-response beta where the mean difference crosses zero (linear
  interpolation between sweep points; report "no crossing in range" if none).
  Do not describe this as an elasticity cutoff or a causal finding.
- Optional (config flag, default off): 2D sweep over beta x delta producing a
  heatmap of mean contribution-profit difference.

## Step 5: Validation (implement as pytest tests and also print in the run log)
- Analytic check: expected daily contribution profit uses the modeled demand
  mean for each price (hurdle Kaplan-Meier for surcharges, power law for discounts)
  multiplied by (P_h - cost_per_serving). Simulated mean must match this within
  Monte Carlo error (use a tolerance based on the standard error).
- beta = 0 check: discount-side demand is unaffected by markdowns, while
  surcharge demand still follows the fitted WTP retention curve.
- Reproducibility: same seed gives identical output.
- Poisson vs NB: simulated mean unchanged, variance larger under NB.
- Zero-sales hours are included in the aggregation step.

## Configuration (no hardcoded parameters anywhere)
Single config.yaml, loaded into a dataclass, with every parameter below
overridable from the CLI (e.g. --n_runs 5000 --seed 7):
data path and column names, opening hours, P0, delta_peak, delta_off,
peak/off-peak hour definitions, use_weekday, dispersion_mode and threshold,
n_runs, seed, base_beta, beta_values (or min/max/step), cost_per_serving,
price_matched_flat_baseline,
output directory, plot flags. Validate config on load (e.g. beta must be <= 0,
n_runs >= 1, deltas in [0, 1)) with clear error messages.

## Outputs (to outputs/)
CSV: fitted_params.csv, sweep_results.csv (one row per beta), daily_profits
for the base-case beta.
Plots (matplotlib, labelled axes, titles, readable fonts, saved as PNG at 200 dpi):
1. Fitted hourly demand profile (lambda0_h) over the observed mean counts per hour.
2. Distribution (histogram or violin) of simulated daily contribution profit, flat vs
   dynamic, at the base beta.
3. HEADLINE PLOT: mean contribution-profit difference (dynamic minus flat) vs beta, with
   95% CI band, a horizontal zero line, and the break-even beta marked and annotated.
4. Mean contribution profit of both schemes vs beta (two lines).
5. Optional: beta x delta heatmap.
Also write outputs/summary.md: a short plain-language results summary with the
key numbers (base-case contribution profits, difference with CI, win rate, break-even beta,
dispersion finding, and which distribution was used).

## Code structure
    config.yaml
    src/config.py      (dataclass + validation)
    src/data.py        (loading, aggregation, zero-filling)
    src/fit.py         (GLM, dispersion check)
    src/simulate.py    (demand sampling, pricing schemes, paired runs)
    src/sweep.py       (beta sweep, break-even)
    src/plots.py
    run.py             (CLI entry point, runs everything end to end)
    tests/
    README.md          (how to run, config reference, model assumptions)
Type hints and docstrings on public functions. Pure functions where possible so
simulate.py can be tested without data files.

## Limitations to state in README and summary.md (do not silently ignore)
- beta cannot be identified from the dataset, so it is swept, not estimated.
- Observed sales understate true peak demand if the cafe was capacity-limited.
- One shared discount-response beta for markdown hours; the WTP retention fit
  for surcharges may not reflect real price response. Peak customers may also
  be less price-sensitive.
- Contribution profit only, assuming ₹50 per serving; no fixed costs, labor,
  rent, tax, waste, or other costs are modeled.

## Definition of done
`python run.py` runs end to end on the real dataset, and on the synthetic
fallback, producing all outputs; all tests pass; changing n_runs, seed, deltas
or the beta range via config or CLI changes the results with no code edits.
Before finishing, run the pipeline once and show me the sweep table and the
break-even beta.