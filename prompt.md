# Coffee Pricing Simulation — Team Brief

## What question does it answer?

The simulation compares a cafe’s expected daily coffee contribution profit under one flat price versus prices that are higher in busy hours and lower in quiet hours. It asks how the result changes when customers are more or less sensitive to price. Contribution profit is modeled as servings × (price − ₹50 assumed per-serving coffee cost); it is not full net profit.

## Data and demand model

- **Hourly demand data:** Maven Roasters coffee-category sales from January–June 2023. The source represents a fictional chain of three New York locations. It is used only to estimate the hour-of-day demand shape: coffee product types are combined, and transaction quantities are summed into servings per hour. The fitted chain mean is divided by three to estimate an average source-outlet volume. The panel covers 181 calendar days and hours 06:00–20:00, with missing date-hour counts filled as zero. The data is not India-specific and is not used for prices or profit.
- **Baseline demand:** A Statsmodels Poisson GLM with a log link estimates hourly mean servings. The formula is `count ~ C(hour) + C(weekday)`. Predictions are averaged across weekdays, weighted by their frequency, to produce each hour’s reference demand, `lambda0_h`.
- **Price response and currency:** For hour `h`, expected demand at price `P_h` is `lambda_h = lambda0_h * (P_h / P0)^beta`. All prices and contribution-profit calculations are in INR. `P0` is automatically refreshed from the mean paid price in the form survey; the assumed variable cost is ₹50 per serving, and `beta` is negative. The hourly price elasticity is constant across hours in any one scenario.
- **Count variation:** Observed counts are overdispersed (pooled variance-to-mean ratio ≈ 10.81), so the simulation uses a Negative Binomial NB2 model with estimated dispersion `alpha ≈ 0.3485`. It is sampled as a Gamma–Poisson mixture, preserving the requested mean and giving variance `lambda + alpha * lambda^2`.

## Where does the elasticity come from?

The sales data has no price variation suitable for estimating elasticity. The current base case instead uses a **survey-implied stated-willingness-to-pay retention elasticity** from respondents who reported paying for coffee; “I make it myself” responses are excluded. Price and premium ranges use their midpoints, “not willing to pay extra” is zero, and “any amount” is treated as right-censored.

For each respondent, the stated extra amount is divided by their usual price to get a proportional price-increase threshold. The share of respondents willing to pay at least each observed threshold forms a retention curve. A constant-elasticity slope is fitted through the origin:

`ln(retention share) = -epsilon * ln(1 + proportional price increase)`

The latest survey refresh gives `epsilon ≈ 7.170`, configured as `beta ≈ -7.170` (40 total responses, 39 paid-price respondents, one self-made response excluded). This is a **modeling proxy**, not elasticity measured from actual purchases or an arithmetic average of individual elasticities. It assumes willingness to pay indicates continued purchase. The value refreshes automatically when the form responses change.

## Pricing scenarios and simulation flow

1. Prepare the coffee-only date/hour panel and fit the hourly Poisson GLM.
2. Derive busy and quiet hours from the top and bottom quartiles of fitted hourly demand (`derive_hours: true`); other hours are normal.
3. Set the flat price to the survey's mean paid price `P0` in INR. The dynamic scheme charges 15% more in peak hours, 15% less in off-peak hours, and `P0` otherwise. At beta = 0, the run prints demand-weighted average prices for context. The optional price-matched flat baseline is off by default.
4. For each beta, calculate hourly expected demand, generate daily counts and contribution profits (servings × (price − ₹50)), and compare the two schemes using paired differences.
5. Repeat for **1,000 simulated days per beta**, with random seed 42. A common-random-numbers method reuses the same uniform draws and Negative Binomial Gamma multipliers for each day/hour across pricing schemes, reducing noise in their paired comparison.
6. On every `python run.py`, reload the latest form CSV, regenerate privacy-safe statistics/figures and a 1,000-resample respondent-bootstrap interval, and use the fresh survey elasticity as the base case. The bootstrap interval's elasticity endpoints are also included in the sweep.
7. Sweep beta from -3.00 to -0.25 in 0.25 steps, plus the current base beta and survey uncertainty endpoints. Report mean daily servings for each pricing scheme, mean daily contribution profit, paired mean difference, a 95% simulation confidence interval, and the fraction of simulated days dynamic pricing wins. Detect and report **all** linearly interpolated zero crossings because the relationship can be non-monotonic.
8. Run the configured 2D sweep over symmetric peak/off-peak deltas, save the best tested delta per beta, and decompose base-case expected contribution-profit change into volume and unit-contribution effects by hour.

## Important interpretation and caveats

- **Demand-profile transfer:** all simulated price and contribution-profit calculations are in INR, using the survey mean paid price (₹95.05 on the latest refresh) as `P0` and a ₹50 per-serving variable cost. The sales data only provides the demand shape and is scaled to one average source outlet. It remains a fictional NYC coffee sales profile, not India-specific operating data; the model's India demand level is therefore an explicit proxy.
- The survey is small and self-selected. Its willingness-to-pay answers do not measure purchase quantities at controlled prices. Treat the latest `beta = -7.170` as a scenario estimate, not a precise population parameter.
- Dividing the source mean by three assumes equal average outlet volumes. The resulting servings/hour is only a scale proxy for one Indian cafe; the form does not provide daily purchase volumes.
- Observed sales can understate unconstrained demand if a shop was capacity-limited. Hour and weekday patterns are historical averages; seasonality, location-level differences, and uncertainty in fitted demand are not fully modeled.
- One shared beta is applied to every hour. The simulation’s confidence intervals describe Monte Carlo variation **conditional on the fitted means and chosen beta**; they do not capture uncertainty in the survey elasticity or GLM estimates.
- The default delta sweep tests 0%–30%; a best value at 30% is a range boundary, not a proven optimum. Large elasticity values can make the power-law model imply explosive volume increases after discounts.
- The comparison is not price-matched by default: the demand-weighted average dynamic price can differ from the flat price.
- Profit is contribution profit only. Fixed costs, labor, rent, tax, waste, and any costs beyond ₹50 per serving are excluded, so results should not be interpreted as cafe net profit.

## Latest run snapshot

The pipeline was rerun on **27 November 2026** using 40 survey responses (39 paid-price respondents; one self-made response excluded). The refreshed reference price was **₹95.05**; the survey-implied elasticity was **7.170** (respondent-bootstrap 95% interval 4.646–11.395), so the simulation base beta was **−7.170**.

Across 1,000 simulated days at that base beta, flat pricing averaged **164.2 servings/day** and **₹7,398.19/day contribution profit**. Dynamic pricing averaged **164.4 servings/day** and **₹6,833.78/day contribution profit**. Dynamic minus flat contribution profit was **−₹564.41/day** (95% simulation CI **−₹603.63 to −₹525.19**); dynamic pricing won in **17.6%** of simulated days. The profit-difference sweep had two interpolated break-even crossings, at beta approximately **−8.970** and **−1.788**. These estimates are conditional on the assumptions above; see `outputs/summary.md` and `outputs/sweep_results.csv` for details.

## Outputs and reproducibility

Run `python run.py` from the project directory after replacing/updating the form-response CSV to refresh all survey analysis and the simulation from the latest responses. Key outputs include `outputs/fitted_params.csv`, `outputs/glm_summary.txt`, `outputs/sweep_results.csv`, `outputs/serving_comparison.csv` (serving summary statistics by beta), `outputs/delta_sweep_results.csv`, `outputs/profit_decomposition.csv`, `outputs/daily_profits.csv` (per-run `flat_servings` and `dynamic_servings`), `outputs/summary.md` (base-case servings comparison table), and the serving charts `outputs/daily_servings_distribution.png`, `outputs/mean_servings_by_beta.png`, and `outputs/servings_difference_by_beta.png`. These are servings sold, not necessarily unique customers. Configuration (including run count, seed, prices, cost, hours, bootstrap count, and beta range) is in `config.yaml`. Survey methodology and the retention curve are in `outputs/survey_elasticity.md` and `outputs/survey_retention_curve.csv`.

## Current project structure

```text
QRMT/
├── config.yaml                 # Simulation, survey, cost, pricing, and output settings
├── run.py                      # End-to-end survey refresh, demand fit, simulations, reports, and plots
├── data/
│   ├── coffee_hourly_counts.csv # Prepared coffee-only date/hour demand panel
│   ├── Coffee Price Analysis (Responses) - Form Responses 1.csv
│   ├── raw/maven_coffee_sales.xlsx
│   └── README.md               # Demand-data source, preparation, and caveats
├── scripts/
│   ├── analyze_price_survey.py # Refresh survey summaries without running the simulation
│   └── prepare_coffee_dataset.py # Rebuild the hourly panel from the source workbook
├── src/
│   ├── config.py               # Configuration loading and validation
│   ├── data.py                 # Demand data loading and zero-filled hourly panel
│   ├── fit.py                  # Hourly GLM and dispersion selection
│   ├── simulate.py             # Pricing, paired count simulation, and contribution profit
│   ├── sweep.py                # Elasticity and price-delta sweeps
│   ├── plots.py                # Simulation figures
│   ├── survey.py               # Survey price and stated-WTP elasticity estimation
│   └── survey_analysis.py      # Survey statistics, tables, and figures
├── tests/
│   └── test_simulate.py        # Simulation, data, configuration, and survey tests
└── outputs/                    # Generated CSVs, reports, and PNG figures
```

`outputs/` is regenerated by the pipeline; the main simulation files are `daily_profits.csv` (one row per run, including flat/dynamic servings and profits), `sweep_results.csv` (average servings and profit by elasticity), `delta_sweep_results.csv`, `profit_decomposition.csv`, and `summary.md`. Supporting documents at the project root are `README.md` (setup and usage), `objective.md` (original project specification), and this `prompt.md` (model and interpretation brief).

## What would strengthen the analysis?

The biggest improvement would be demand data from the same target cafe/customer population with quantities observed at multiple actual prices (ideally a randomized price test). That would allow estimating price elasticity instead of inferring it from stated willingness to pay, align the currency and reference price, and quantify uncertainty in the elasticity. Store-specific data and capacity/stockout records would also improve the hourly demand estimates.