# Survey retention fit and discount-response proxy

The current survey refresh gives a **43.6% zero-premium hurdle**, followed by a nonparametric Kaplan-Meier survival step curve. The simulation uses this fitted curve for price increases. Its separate discount-side power-law proxy is **7.0814**, with **beta = -7.0814**.

- Eligible paid-price responses: 39/40; self-made responses excluded: 1.
- Mean paid base price: Rs 95.05 (respondent-bootstrap 95% CI for mean: Rs 74.07–120.68).
- Respondent-bootstrap 95% interval for the discount-side proxy: 4.8446–11.3868.
- At a 3% increase, observed retention is 56.4%; fitted retention is 56.4% (respondent-bootstrap 95% interval 41.0%–71.1%).
- “Any amount” premium answers are right-censored at the maximum finite observed threshold; numeric price and premium ranges use their midpoint.

Each respondent's premium midpoint is divided by their base price. The observed retention curve uses the Kaplan-Meier product-limit estimator, with the observed zero-premium share as an immediate hurdle at any positive increase. “Any amount” answers are right-censored at the largest finite threshold. The simulation applies this nonparametric step curve to surcharges. It retains a separate power-law response for discounts, using the old through-origin curve slope as a scenario proxy; the WTP answers do not identify that discount response or actual purchase quantities.

This is stated willingness-to-pay, not an elasticity estimated from actual quantities or randomized prices. The sample is self-selected and small. Survey prices are in rupees while the Maven sales data is from a fictional NYC chain, so the transfer is an unvalidated scenario assumption.

See [survey_analysis.md](survey_analysis.md), [survey_retention_curve.csv](survey_retention_curve.csv), and [survey_bootstrap_estimates.csv](survey_bootstrap_estimates.csv) for supporting statistics.
