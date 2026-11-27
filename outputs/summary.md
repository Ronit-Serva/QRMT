# Coffee pricing simulation summary

Data source: **observed dataset `data/coffee_hourly_counts.csv`**.

The fitted panel contains 181 calendar days, 2,715 date-hour observations, and 89,250 source coffee servings pooled across three locations. Demand means were scaled by 0.3333 to an average source outlet. The sales source supplies an hourly shape only; it is not India-specific demand data.

Maven Roasters is a fictional New York business; these are transaction-like records, not an Indian cafe. Servings are used as a proxy for demand.

The simulation uses INR throughout, with a reference coffee price P0 of ₹91.81. The model subtracts a variable cost of **₹50.00 per serving** from each sale. At the base-case elasticity beta = -7.27577, flat pricing sold an average of 164.2 servings/day and produced mean daily contribution profit of ₹6865.18; dynamic pricing sold 165.2 servings/day and produced ₹6331.76. The paired mean profit difference (dynamic minus flat) was ₹-533.42 (95% CI ₹-569.87 to ₹-496.97); dynamic pricing won on 16.5% of simulated days. Per-run simulated totals are in `daily_profits.csv` under `flat_servings` and `dynamic_servings`.



Estimated contribution-profit break-even beta crossing(s): **-9.110, -1.838**. The mean difference crosses zero more than once, so the win/loss relationship is non-monotonic; do not summarize this sweep with a single 'wins below/above' elasticity cutoff. The pooled variance-to-mean ratio was 10.810; simulation used **negbin** sampling (NB2 alpha = 0.34851).

## Contribution-profit drivers at the base elasticity

The model's expected dynamic-minus-flat contribution-profit change decomposes into **₹27.88** from the quantity/serving response (valued at the flat contribution per serving) and **₹-566.67** from the unit-contribution change (valued at dynamic expected quantity). The sum is **₹-538.79** per day. At these settings, the modeled quantity/serving response adds ₹27.88 per day, but the unit contribution change contributes ₹-566.67; the latter is the larger effect, so dynamic pricing lowers expected contribution profit at the configured deltas. This accounting decomposition explains the model result conditional on its demand assumptions; it is not causal evidence from an experiment.

The survey-derived elasticity is 7.276 (respondent-bootstrap 95% interval 4.678–11.501); it is stated willingness-to-pay retention, not revealed demand elasticity. Monte Carlo confidence intervals are conditional on beta and do not include this parameter uncertainty. This interval spans at least one estimated break-even crossing, so the survey's elasticity uncertainty can change the pricing conclusion.

The best tested symmetric peak/off-peak delta at base beta was 30.0% (simulated mean dynamic-minus-flat contribution profit ₹822.73/day). This is at the edge of the tested delta range, so it is not evidence of a true optimum. The result is highly conditional on the stated-WTP elasticity and demand-response functional form.

## Limitations

- Beta cannot be identified from the sales dataset; the configured base case uses the stated-WTP survey retention estimate documented in outputs/survey_elasticity.md.
- Observed sales understate true peak demand if the cafe was capacity-limited.
- One shared beta is assumed across all hours; peak customers may be less price-sensitive.
- Profit includes only the assumed per-serving coffee cost; fixed costs, labor, rent, tax, waste, and other variable costs are not modeled.
