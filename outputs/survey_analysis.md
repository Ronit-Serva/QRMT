# Survey analysis report

## Snapshot

- Responses: **40**; paid-price respondents: **39**; self-made responses excluded from price/elasticity estimates: **1**.
- Mean usual paid price: **Rs 95.05** (median Rs 74.00; respondent-bootstrap 95% CI for mean Rs 74.07–120.68).
- Mean finite stated extra willingness: **Rs 4.85** among 33 numeric answers; mean discount requested off usual hours: **Rs 5.81**.
- Most commonly selected time period: **Morning (before noon)** (45.0%).
- Zero-premium hurdle: **43.6%** (respondent-bootstrap 95% interval 28.9%–59.0%).
- At the first observed 3% threshold, retention is **56.4% observed** and **56.4% fitted**; bootstrap 95% interval for fitted retention at 3% is 41.0%–71.1%.
- Discount-side power-law proxy: **7.081** (respondent-bootstrap 95% interval 4.845–11.387); this proxy is used only for modeled demand response to price discounts, not for the fitted surcharge-retention curve.
- Right-censored “any amount” answers: **6**; they are censored at the maximum finite observed threshold.

## Tables and charts

Numeric summaries, categorical distributions, time-period/hour summaries, time-period cross-tabs, association diagnostics, respondent-bootstrap estimates, and the empirical retention curve are saved as CSV tables beside this report. PNG charts are in `survey_figures/`: price distribution, willingness/discount/time pie charts, time-by-hour, willingness by time, premium-share scatter, empirical versus fitted retention, and bootstrap elasticity uncertainty.

## What these responses can and cannot explain

The responses describe stated prices, usual coffee times, price premiums respondents say they would tolerate, and discounts they report needing at unusual times. They can suggest which customer segments or time periods merit testing. They do **not** show actual purchase decisions at randomized prices, so they cannot establish causal price effects or identify revealed-demand elasticity. Cross-tabs and rank correlations are descriptive; small-sample tests are exploratory, not proof of relationships or causes.

The retention curve uses a two-part Kaplan-Meier survival estimate: a point mass for respondents unwilling to pay any premium, followed by a nonparametric step curve for positive premium thresholds. “Any amount” answers are right-censored at the largest finite observed threshold. Range answers use midpoints, so this is not a full interval-censored likelihood. The separate power-law proxy for the discount side is retained for simulation compatibility; the survey does not identify additional purchase quantities when prices fall. All outputs omit personal identifiers. The survey is self-selected and has only 40 responses.
