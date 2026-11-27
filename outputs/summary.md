# Coffee pricing simulation summary

Data source: **observed dataset `data/coffee_hourly_counts.csv`**.

The fitted panel contains 181 calendar days, 2,715 date-hour observations, and 89,250 source coffee servings pooled across three locations. Demand means were scaled by 0.3333 to an average source outlet. The sales source supplies an hourly shape only; it is not India-specific demand data.

Maven Roasters is a fictional New York business; these are transaction-like records, not an Indian cafe. Servings are used as a proxy for demand.

The simulation uses INR throughout, with a reference coffee price P0 of ₹95.05. Surcharge response uses the fitted hurdle Kaplan-Meier stated-WTP curve; discount response uses a power law with beta = -7.0814. The model subtracts a variable cost of **₹50.00 per serving** from each sale. Flat pricing sold an average of 164.2 servings/day and produced mean daily contribution profit of ₹7398.19; dynamic pricing sold 159.2 servings/day and produced ₹6553.52. The paired mean profit difference (dynamic minus flat) was ₹-844.67 (95% CI ₹-887.35 to ₹-801.98); dynamic pricing won on 10.6% of simulated days. Per-run simulated totals are in `daily_profits.csv` under `flat_servings` and `dynamic_servings`.

## Servings comparison at the base discount-response beta

The table summarizes total servings sold per simulated day across 1,000 runs. Counts represent servings, not necessarily unique customers.

| Summary statistic | Flat pricing (servings/day) | Dynamic pricing (servings/day) | Dynamic − flat |
|---|---:|---:|---:|
| Mean | 164.2 | 159.2 | -5.0 |
| Standard deviation | 30.6 | 31.5 | — |
| 5th percentile | 119.0 | 111.0 | — |
| 95th percentile | 217.0 | 217.0 | — |
| Mean difference 95% CI | — | — | -6.3 to -3.6 |

See `serving_comparison.csv` for statistics across the full beta sweep, `daily_profits.csv` for each simulated run, and `daily_servings_distribution.png` / `mean_servings_by_beta.png` for visual comparisons.



Estimated contribution-profit break-even discount-response beta crossing(s): **-8.862**. Within the sweep range, dynamic pricing wins for discount-response beta values less than -8.862 (more responsive discount-side demand). The pooled variance-to-mean ratio was 10.810; simulation used **negbin** sampling (NB2 alpha = 0.34851).

## Contribution-profit drivers at the base discount-response beta

The model's expected dynamic-minus-flat contribution-profit change decomposes into **₹-239.16** from the quantity/serving response (valued at the flat contribution per serving) and **₹-612.33** from the unit-contribution change (valued at dynamic expected quantity). The sum is **₹-851.49** per day. Read the two components as model-based accounting drivers, not isolated causal effects. This accounting decomposition explains the model result conditional on its demand assumptions; it is not causal evidence from an experiment.

The discount-side power-law beta proxy is 7.081 (respondent-bootstrap 95% interval 4.845–11.387); it is not a revealed-demand elasticity. Surcharge response uses the fitted hurdle Kaplan-Meier stated-WTP curve; its respondent-bootstrap parameter uncertainty is reported in the survey analysis but not propagated through the simulation. This interval spans at least one estimated break-even crossing, so uncertainty in the discount-side proxy can change the pricing conclusion.

The best tested symmetric peak/off-peak delta at base beta was 30.0% (simulated mean dynamic-minus-flat contribution profit ₹1057.05/day). This is at the edge of the tested delta range, so it is not evidence of a true optimum. The result is highly conditional on the stated-WTP surcharge curve and assumed discount-response form.

## Limitations

- Surcharge response uses the fitted stated-WTP survival curve; discount response uses a power-law proxy. Neither is revealed-demand elasticity, and neither is estimated from randomized purchases.
- Observed sales understate true peak demand if the cafe was capacity-limited.
- One shared beta is assumed across all hours; peak customers may be less price-sensitive.
- Profit includes only the assumed per-serving coffee cost; fixed costs, labor, rent, tax, waste, and other variable costs are not modeled.
