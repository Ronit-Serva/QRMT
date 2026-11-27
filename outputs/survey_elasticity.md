# Survey-implied price elasticity

The current survey refresh gives **epsilon = 7.2758** and simulation **beta = -7.2758**.

- Eligible paid-price responses: 36/37; self-made responses excluded: 1.
- Mean paid base price: Rs 91.81 (respondent-bootstrap 95% CI for mean: Rs 71.70–115.84).
- Respondent-bootstrap 95% interval for elasticity: 4.6783–11.5015.
- “Any amount” premium answers are right-censored; numeric price and premium ranges use their midpoint.

Each respondent's premium midpoint is divided by their base price. The survival share at each distinct positive observed proportional premium is fit through the origin:

`ln(retention share) = -epsilon * ln(1 + proportional price increase)`

This is a stated-willingness-to-pay retention proxy, not an elasticity estimated from actual quantities or randomized prices. The sample is self-selected and small. Survey prices are in rupees while the Maven sales data is from a fictional NYC chain, so the transfer is an unvalidated scenario assumption.

See [survey_analysis.md](survey_analysis.md), [survey_retention_curve.csv](survey_retention_curve.csv), and [survey_bootstrap_estimates.csv](survey_bootstrap_estimates.csv) for supporting statistics.
